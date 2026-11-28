"""C2.2 acceptance (ADR-077): one real document, two separate workspaces, through the command line only.

``verfahren`` holds a real court decision (BGH, NeuRIS fixture, unchanged bytes) and a claim quoting it; it shares
that claim with ``bibliothek``. The library writes a passage on the share and a claim of its own on its basis (with
its own evidence from a real register excerpt it holds), approves the article and releases an export. Then the
share is revoked. Everything that rested on it is affected, and nothing of the other workspace's wording was ever
stored in, or is given out from, the library. No network, no model.
"""

import hashlib
import json
import sqlite3
from pathlib import Path

from open_intelligence.cli import _dispatch

FIX = Path(__file__).resolve().parent.parent / "fixtures" / "sources"
DECISION = FIX / "neuris" / "KORE600092017.xml"
REGISTER = FIX / "rii" / "rii-toc-excerpt.xml"
QUOTE = "Konkrete Anhaltspunkte für die Untersuchungsrelevanz hat der Antragsteller nicht hinreichend dargetan."
CLAIM = "Der BGH sieht die Untersuchungsrelevanz der Kanzleiunterlagen nicht als hinreichend dargetan an."
OWN_PASSAGE = "Nach unserer Lesart verlangt das Gericht greifbare Hinweise, bevor Unterlagen herauszugeben sind"
OWN_CLAIM = "Eigene Einordnung: Neben dem Beschluss führt das Bundesverzeichnis das Verfahren 9 B 3/09."
ON_OWN = "Unsere Einordnung dazu stützt sich auch auf das Verzeichnis der Bundesrechtsprechung"
PURPOSE = "Weitergabe an die Redaktion"
FOREIGN = (QUOTE, CLAIM, "Untersuchungsrelevanz", "BGH KORE600092017")


def test_a_share_is_used_then_revoked_and_everything_that_rests_on_it_is_affected(tmp_path, capsys):
    store = tmp_path / "store"

    def run(command, *arguments, workspace, expect=0, actor="jutta"):
        capsys.readouterr()
        code = _dispatch(command, [*arguments, "--workspace", workspace, "--actor", actor, "--store", str(store)])
        out = capsys.readouterr()
        assert code in expect if isinstance(expect, tuple) else code == expect, (command, arguments, code, out.out,
                                                                                 out.err)
        return out.out + out.err

    def holds_nothing_foreign(directory: Path):
        for path in sorted(p for p in directory.rglob("*") if p.is_file()):
            if path.suffix == ".sqlite3":
                with sqlite3.connect(path) as db:
                    text = "\n".join(db.iterdump())
            else:
                text = path.read_bytes().decode("utf-8", "replace")
            for wording in FOREIGN:
                assert wording not in text, (path.name, wording)

    for name in ("verfahren", "bibliothek"):
        assert _dispatch("workspace", ["create", name, "--protection", "standard", "--actor", "jutta",
                                       "--store", str(store)]) == 0
    sha = hashlib.sha256(DECISION.read_bytes()).hexdigest()
    run("originals", "import", str(DECISION), "--title", "BGH KORE600092017", workspace="verfahren")
    run("originals", "import", str(REGISTER), "--title", "RII Inhaltsverzeichnis (Auszug)", "--public-url",
        "https://www.rechtsprechung-im-internet.de/rii-toc.xml", workspace="bibliothek")
    assert QUOTE.encode() not in REGISTER.read_bytes()

    # verfahren: a claim on the real decision, quote verified against the stored original, confirmed by a person
    run("knowledge", "claim", "add", "--text", CLAIM, "--kind", "quellenaussage", "--rendering", "sinngemaess",
        workspace="verfahren")
    assert "verifiziert" in run("knowledge", "evidence", "add", "1", "--sha256", sha, "--quote", QUOTE,
                                workspace="verfahren")
    run("knowledge", "assess", "1", "--decision", "confirmed", "--note", "am Original geprüft", "--state", "2",
        workspace="verfahren")
    shared = json.loads(run("knowledge", "share", "add", "1", "--to", "bibliothek", "--purpose", "Rechtsprechung",
                            "--json", workspace="verfahren"))
    uid = shared[0]["uid"]

    # bibliothek: sees it live, writes about it in its own words, and names it as the basis of an own claim
    seen = run("knowledge", "shared", workspace="bibliothek")
    assert CLAIM in seen and QUOTE in seen and f"[[G:{uid}]]" in seen
    register = hashlib.sha256(REGISTER.read_bytes()).hexdigest()
    run("knowledge", "claim", "add", "--text", OWN_CLAIM, "--kind", "einordnung", "--rendering", "sinngemaess",
        workspace="bibliothek")
    run("knowledge", "evidence", "add", "1", "--sha256", register, "--quote", "9 B 3/09", workspace="bibliothek")
    run("knowledge", "assess", "1", "--decision", "confirmed", "--note", "am Verzeichnis geprüft", "--state", "2",
        workspace="bibliothek")
    run("knowledge", "basis", "add", "1", uid, workspace="bibliothek")
    assert "Grundlage: geteilte Aussage, gültig" in run("knowledge", "show", "1", workspace="bibliothek")

    copied = tmp_path / "kopie.md"
    copied.write_text(f"# Herausgabe\n\n{QUOTE} [[G:{uid}]] {{: .quellenaussage}}\n")
    text = tmp_path / "text.md"
    text.write_text(f"# Herausgabe\n\n{OWN_PASSAGE} [[G:{uid}]]. {{: .quellenaussage}}\n\n"
                    f"{ON_OWN} [[A1]]. {{: .einordnung}}\n")
    run("knowledge", "article", "create", "herausgabe", "--title", "Herausgabe", workspace="bibliothek")
    assert "repeats the wording" in run("knowledge", "article", "save", "herausgabe", str(copied),
                                        workspace="bibliothek", expect=2)  # not stored, also when typed in
    run("knowledge", "article", "save", "herausgabe", str(text), workspace="bibliothek")
    run("knowledge", "article", "review", "herausgabe", "1", "--basis", "keine_tatsache", "--result", "ok",
        workspace="bibliothek", actor="anna")
    run("knowledge", "article", "review", "herausgabe", "2", "--asserts-fact", "--basis", "belegt", "--result", "ok",
        workspace="bibliothek", actor="anna")
    run("knowledge", "article", "review", "herausgabe", "3", "--basis", "keine_tatsache", "--result", "ok",
        workspace="bibliothek", actor="anna")
    run("knowledge", "article", "status", "herausgabe", "in_review", workspace="bibliothek")
    run("knowledge", "article", "status", "herausgabe", "approved", "--purpose", PURPOSE, workspace="bibliothek",
        actor="anna")
    out = tmp_path / "export"
    run("knowledge", "article", "release", "herausgabe", "--purpose", PURPOSE, "--out", str(out),
        workspace="bibliothek")
    page = (out / "index.html").read_text()
    assert OWN_PASSAGE in page and ON_OWN in page and uid in page
    library = next(p.parent for p in (store / "workspaces").glob("*/workspace.json")
                   if json.loads(p.read_text())["label"] == "bibliothek")
    holds_nothing_foreign(out)       # the export carries the reference, not the shared claim or its quote
    holds_nothing_foreign(library)   # and the library never stored them
    exports = json.loads(run("knowledge", "article", "exports", "herausgabe", "--json", workspace="bibliothek"))
    assert [e["holds"] for e in exports] == [True]

    # the share is revoked in the workspace that gave it
    run("knowledge", "share", "revoke", uid, "--reason", "Zweck erfüllt", workspace="verfahren")

    seen = run("knowledge", "shared", workspace="bibliothek")
    assert "widerrufen" in seen and CLAIM not in seen and QUOTE not in seen          # the share: no content
    shown = run("knowledge", "show", "1", workspace="bibliothek")
    assert "nicht verwendbar" in shown and "Grundlage nicht mehr verwendbar" in shown  # the own claim
    assert "Zitat verifiziert" in shown and "Stützung bestätigt" in shown             # its own checks unchanged
    assert "Teilung widerrufen" in run("knowledge", "basis", "list", "1", workspace="bibliothek")
    problems = json.loads(run("knowledge", "article", "problems", "herausgabe", "--json", workspace="bibliothek",
                              expect=(0, 1, 4)))
    codes = {(p["position"], p["code"]) for p in problems}
    assert (2, "share_unusable") in codes and (3, "claim_unusable") in codes          # both passages
    approval = json.loads(run("knowledge", "article", "approval", "herausgabe", "--json", workspace="bibliothek",
                              expect=(0, 1, 4)))
    assert approval["holds"] is False                                                # the article
    exports = json.loads(run("knowledge", "article", "exports", "herausgabe", "--json", workspace="bibliothek",
                             expect=(0, 1, 4)))
    assert [e["holds"] for e in exports] == [False] and exports[0]["affected"]       # the export already released
    assert {p["position"] for p in exports[0]["passages"]} == {2, 3}
    # nothing is given out again
    run("knowledge", "article", "release", "herausgabe", "--purpose", PURPOSE, "--out", str(tmp_path / "zweiter"),
        workspace="bibliothek", expect=(2, 4))
    assert not (tmp_path / "zweiter").exists()
    refused = run("knowledge", "article", "preflight", "herausgabe", "--purpose", PURPOSE, workspace="bibliothek",
                  expect=3)
    assert "Hindernis" in refused and uid in refused
    run("knowledge", "share", "add", "1", "--to", "verfahren", "--purpose", "zurück", workspace="bibliothek",
        expect=2)                                                                    # no basis for anything onward
    # ending the basis does not bring the claim back by itself; the earlier dependency stays on record
    run("knowledge", "basis", "end", "1", "--reason", "Teilung widerrufen", workspace="bibliothek")
    shown = run("knowledge", "show", "1", workspace="bibliothek")
    assert "nicht verwendbar" in shown and "Entscheidung einer Person offen" in shown
    assert uid in run("knowledge", "basis", "list", "1", workspace="bibliothek")
    holds_nothing_foreign(library)
    # the person's own wording stays as a version; sharing again gives another share and binds nothing to it
    assert OWN_PASSAGE in run("knowledge", "article", "show", "herausgabe", workspace="bibliothek")
    again = json.loads(run("knowledge", "share", "add", "1", "--to", "bibliothek", "--purpose", "erneut",
                           "--json", workspace="verfahren"))[0]["uid"]
    assert again != uid
    problems = json.loads(run("knowledge", "article", "problems", "herausgabe", "--json", workspace="bibliothek",
                              expect=(0, 1, 4)))
    assert {(p["position"], p["code"]) for p in problems} >= {(2, "share_unusable"), (3, "claim_unusable")}
