"""The one write of a model run on the draft of a flowing text (``Articles.store_model_result``, ADR-082), ended
hard (SIGKILL) before and after its commit while a second process writes to the same database (K4 §5.3).

The child ends itself at a named place (``flow_model_children``), so nothing depends on timing: **before** (the run
and its proposals are written, the proof is not marked, nothing is committed), **marked** (the proof is marked as
used, the commit has not come) and **after** (right after the commit). Either the run and all its proposals exist,
or neither; a proof that was marked stays used and stores nothing later; the second process loses no comment it
reported; the database is whole and the next run works. Every child has a time limit. Synthetic stores only."""

import json
import os
from pathlib import Path
import signal
import subprocess
import sys

import pytest

from open_intelligence.knowledge import flowroles

from flow_model_helpers import Net, answer, local, register, rows
from flow_model_children import HINTS
from test_flowtext import ACTOR, flow, s  # noqa: F401

LIMIT = 120         # seconds a child may take
CHILDREN = str(Path(__file__).with_name("flow_model_children.py"))
SOURCE = str(Path(__file__).resolve().parents[1] / "src")
TEXT = "# Kostendeckel\n\nEin eigener Satz der Autorin.\n\nEin zweiter Satz ohne Beleg.\n"


def environment() -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([SOURCE, str(Path(__file__).parent), env.get("PYTHONPATH", "")])
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("OI_TRUSTED_MODEL_ENDPOINTS", None)
    return env


def reported(writer) -> int:
    """The next commit the second process reports (it blocks until one comes; the writer ends by itself)."""
    line = writer.stdout.readline().split()
    assert line and line[0] == "W", f"the second process ended early: {line}"
    return int(line[1])


def flow_runs(s) -> list[dict]:
    found = rows(s["k"].path, "SELECT * FROM model_runs ORDER BY id")
    return [{**row, "configuration": json.loads(row["configuration"])} for row in found]


def proof_names(s) -> list[str]:
    folder = Path(s["ctx"].directory) / "modell-laeufe"
    return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []


@pytest.mark.parametrize("when", ["before", "marked", "after", "never"])
def test_a_run_ended_at_its_commit_leaves_the_run_with_all_its_proposals_or_nothing(s, tmp_path, monkeypatch, when):
    articles = flow(s, text=TEXT)
    register(s["root"])
    root, stop = str(s["root"]), tmp_path / "halt"
    writer = subprocess.Popen([sys.executable, CHILDREN, "writer", root, str(stop)], stdout=subprocess.PIPE,
                              text=True, env=environment())
    try:
        reported(writer)                                    # the second process is writing
        child = subprocess.run([sys.executable, CHILDREN, "checker", root, when], capture_output=True, text=True,
                               timeout=LIMIT, env=environment())
        last = reported(writer)
        for _ in range(3):                                  # and goes on writing after the child ended
            last = reported(writer)
    finally:
        stop.write_text("halt")
        try:
            rest, _ = writer.communicate(timeout=LIMIT)
        except subprocess.TimeoutExpired:
            writer.kill()
            raise
    assert writer.returncode == 0, rest
    total = int(rest.split()[-1])
    assert rest.split()[-2] == "END" and total >= last
    if when == "never":
        assert child.returncode == 0 and child.stdout.split()[:1] == ["DONE"], child.stderr
    else:
        assert child.returncode == -signal.SIGKILL, (child.returncode, child.stderr)
        assert "DONE" not in child.stdout
    # the database is whole, and no comment the second process reported is lost
    assert rows(s["k"].path, "PRAGMA integrity_check") == [{"integrity_check": "ok"}]
    assert rows(s["k"].path, "PRAGMA foreign_key_check") == []
    comments = [row["text"] for row in rows(s["k"].path, "SELECT text FROM comments ORDER BY id")]
    assert comments == [f"Notiz {n}" for n in range(1, total + 1)]
    # either the run and all its proposals, or neither
    runs, proposals = flow_runs(s), rows(s["k"].path, "SELECT * FROM text_proposals ORDER BY id")
    proofs = [name for name in proof_names(s) if name.endswith(".json") and not name.endswith(".texte.json")]
    marks = [name for name in proof_names(s) if name.endswith(".verwendet")]
    assert len(proofs) == 1                                 # the request was written and proved in every case
    if when in ("after", "never"):
        run, = runs
        assert run["outcome"] == "ok" and run["configuration"]["flow"]["proposals"] == 2
        assert [(p["model_run"], p["position"], p["origin"]) for p in proposals] == [(run["id"], 2, "model"),
                                                                                    (run["id"], 3, "model")]
        assert marks == [proofs[0].replace(".json", ".verwendet")]
        assert [h["kind"] for h in articles.hints("text")] == ["kritik", "ohne_beleg"]
    else:
        assert runs == [] and proposals == [] and articles.hints("text") == []
        assert len(marks) == (1 if when == "marked" else 0)     # marked and not stored: the proof stays used
    # the next run of a checker works on the same store, and stores its own run with its proposals
    monkeypatch.delenv("OI_TRUSTED_MODEL_ENDPOINTS", raising=False)
    Net([answer(HINTS)]).install(monkeypatch.setattr)
    made = flowroles.check_draft(articles, "text", local(), actor=ACTOR, env={})
    assert len(made["proposals"]) == 2 and len(flow_runs(s)) == len(runs) + 1
    assert len(rows(s["k"].path, "SELECT id FROM text_proposals")) == len(proposals) + 2
    assert articles.version("text")["number"] == 1 and articles.version("text")["body"] == TEXT
