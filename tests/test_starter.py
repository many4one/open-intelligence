"""The practice store and the start dialog of the Redaktion (scripts/uebungsbestand-anlegen.sh,
scripts/redaktion-starten.sh): the answers come from a file instead of the macOS dialogs."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
PUBLIC, NEW = "Öffentlicher Bereich", "Neuer Arbeitsbereich …"


def environment(**more):
    return {**os.environ, "OI_STARTER_PYTHON": sys.executable, **more}


def oi(store, *argv):
    done = subprocess.run([sys.executable, "-m", "open_intelligence", *argv, "--store", str(store), "--actor", "T"],
                          capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr
    return done.stdout


def workspaces(store):
    return {w["label"]: w["protection"] for w in json.loads(oi(store, "workspace", "list", "--json"))["workspaces"]}


@pytest.fixture(scope="module")
def practice(tmp_path_factory):
    store = tmp_path_factory.mktemp("uebung") / "bestand"
    done = subprocess.run(["bash", str(SCRIPTS / "uebungsbestand-anlegen.sh"), str(store)], capture_output=True,
                          text=True, timeout=600, env=environment())
    assert done.returncode == 0, done.stderr
    return store


def start(store, tmp_path, *answers):
    """Runs the start dialog with these answers; the Redaktion itself is ended as soon as it says its address."""
    file = tmp_path / "antworten"
    file.write_text("".join(f"{a}\n" for a in answers), encoding="utf-8")
    process = subprocess.Popen(["bash", str(SCRIPTS / "redaktion-starten.sh"), str(store)], stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True,
                               env=environment(OI_STARTER_ANSWERS=str(file), OI_STARTER_REDAKTION_ARGS="--no-browser"))
    said = []
    try:
        for line in process.stdout:          # ends with the process, or at the line of a running Redaktion
            said.append(line)
            if line.startswith("Nur auf diesem Rechner erreichbar"):
                break
    finally:
        if process.poll() is None:
            process.terminate()
        code = process.wait(timeout=60)
    return code, "".join(said)


def test_the_practice_store_holds_the_workspace_the_case_and_the_three_processed_documents(practice):
    assert workspaces(practice) == {"uebung": "standard"}
    shown = oi(practice, "case", "show", "musterrente", "--workspace", "uebung")
    assert shown.count(" source ") == 2 and shown.count(" target ") == 1
    assert "3 document(s)" in oi(practice, "documents", "status", "--workspace", "uebung")
    assert "Garantie" in oi(practice, "documents", "search", "Beitragsgarantie", "--workspace", "uebung")
    shas = [o["sha256"] for o in json.loads(oi(practice, "originals", "list", "--workspace", "uebung", "--json"))]
    assert len(shas) == 3
    for sha in shas:                                  # each has the text version a quote is checked against
        versions = json.loads(oi(practice, "knowledge", "text", "list", sha, "--workspace", "uebung", "--json"))
        assert [v["superseded"] for v in versions] == [False] and versions[0]["chars"] > 500

def test_the_practice_store_is_never_made_in_a_folder_that_exists(tmp_path):
    (tmp_path / "da").mkdir()
    (tmp_path / "da" / "meins").write_text("x")
    done = subprocess.run(["bash", str(SCRIPTS / "uebungsbestand-anlegen.sh"), str(tmp_path / "da")],
                          capture_output=True, text=True, timeout=120, env=environment())
    assert done.returncode == 2 and "gibt es schon" in done.stderr
    assert [p.name for p in (tmp_path / "da").iterdir()] == ["meins"]


def test_a_chosen_workspace_is_the_one_the_redaktion_opens(practice, tmp_path):
    code, said = start(practice, tmp_path, "Arbeitsbereich: uebung")
    assert "Redaktion für uebung als Jutta: http://127.0.0.1:" in said, said


def test_the_public_area_is_opened_without_a_workspace(practice, tmp_path):
    code, said = start(practice, tmp_path, PUBLIC)
    assert "Redaktion für den öffentlichen Bereich als Jutta: http://127.0.0.1:" in said, said


def test_a_cancelled_choice_starts_nothing(practice, tmp_path):
    code, said = start(practice, tmp_path, "")
    assert code == 0 and "nicht gestartet" in said and "http://" not in said


@pytest.mark.parametrize("level, stored", [("Standard", "standard"), ("Keine externe KI", "keine_externe_ki")])
def test_a_new_workspace_gets_the_chosen_protection_level_and_is_opened(tmp_path, level, stored):
    store = tmp_path / "bestand"
    oi(store, "workspace", "create", "alt", "--protection", "keine_externe_ki")
    code, said = start(store, tmp_path, NEW, "neu-1", level)
    assert workspaces(store) == {"alt": "keine_externe_ki", "neu-1": stored}
    assert "Redaktion für neu-1 als Jutta" in said, said
    code, said = start(store, tmp_path, "Arbeitsbereich: alt  (keine externe KI)")      # as the list names it
    assert "Redaktion für alt als Jutta" in said, said


@pytest.mark.parametrize("answers", [(NEW, ""), (NEW, "neu", ""), (NEW, "neu", "etwas anderes")])
def test_a_new_workspace_that_is_cancelled_is_not_made(tmp_path, answers):
    store = tmp_path / "bestand"
    oi(store, "workspace", "create", "alt", "--protection", "standard")
    code, said = start(store, tmp_path, *answers)
    assert code == 0 and "nichts angelegt" in said and "http://" not in said
    assert workspaces(store) == {"alt": "standard"}


def test_a_name_the_store_refuses_makes_nothing_and_starts_nothing(tmp_path):
    store = tmp_path / "bestand"
    oi(store, "workspace", "create", "alt", "--protection", "standard")
    code, said = start(store, tmp_path, NEW, "Geheim X", "Standard")
    assert code == 2 and "nicht angelegt" in said and "http://" not in said
    assert workspaces(store) == {"alt": "standard"}


def test_a_store_that_does_not_exist_is_not_made_by_starting(tmp_path):
    code, said = start(tmp_path / "fehlt", tmp_path, PUBLIC)
    assert code == 2 and "gibt es nicht" in said
    assert not (tmp_path / "fehlt").exists()
