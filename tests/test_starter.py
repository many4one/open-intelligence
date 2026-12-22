"""The practice store and the start dialog of the Redaktion (scripts/uebungsbestand-anlegen.sh,
scripts/redaktion-starten.sh): the answers come from a file instead of the macOS dialogs."""

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
PUBLIC, NEW = "Öffentlicher Bereich", "Neuer Arbeitsbereich …"


def environment(**more):
    return {**os.environ, "OI_STARTER_PYTHON": os.environ.get("OI_STARTER_PYTHON_FOR_TEST", sys.executable),
            "PYTHONDONTWRITEBYTECODE": "1", **more}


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
    """Runs the start dialog with these answers and gives its exit code, what it said and what it offered. A
    Redaktion it starts is ended as soon as it says its address, and is shown to be gone."""
    file = tmp_path / "antworten"
    file.write_text("".join(f"{a}\n" for a in answers), encoding="utf-8")
    process = subprocess.Popen(["bash", str(SCRIPTS / "redaktion-starten.sh"), str(store)], stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, start_new_session=True,
                               env=environment(OI_STARTER_ANSWERS=str(file), OI_STARTER_REDAKTION_ARGS="--no-browser"))

    def end():                                # the launcher and whatever it started
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    guard = threading.Timer(300, end)         # a launcher that says nothing more must not hold the suite
    guard.start()
    said, address = [], None
    try:
        for line in process.stdout:           # ends with the process, or at the line of a running Redaktion
            said.append(line)
            if "http://127.0.0.1:" in line:
                address = line.split("http://127.0.0.1:")[1].split("/")[0]
            if line.startswith("Nur auf diesem Rechner erreichbar"):
                break
        if address:
            process.terminate()               # as closing its window does
        code = process.wait(timeout=120)
        if address:                           # the Redaktion ended with its launcher: nothing listens any more
            with socket.socket() as probe:
                assert probe.connect_ex(("127.0.0.1", int(address))) != 0, "the Redaktion is still running"
    finally:
        guard.cancel()
        end()
        process.wait()
    said = "".join(said)
    offered = next((line[len("Auswahl: "):].split("|") for line in said.splitlines() if line.startswith("Auswahl: ")),
                   None)
    return code, said, offered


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


def test_a_step_that_fails_leaves_no_half_made_practice_store(tmp_path):
    failing = tmp_path / "python"             # the package's interpreter, but ``documents process`` fails
    failing.write_text(f'#!/bin/bash\ncase " $* " in *" documents process "*) exit 7;; esac\nexec "{sys.executable}" "$@"\n')
    failing.chmod(0o755)
    done = subprocess.run(["bash", str(SCRIPTS / "uebungsbestand-anlegen.sh"), str(tmp_path / "neu")],
                          capture_output=True, text=True, timeout=600, env=environment(OI_STARTER_PYTHON=str(failing)))
    assert done.returncode == 7 and "wieder entfernt" in done.stderr
    assert not (tmp_path / "neu").exists()


def test_a_chosen_workspace_is_the_one_the_redaktion_opens(practice, tmp_path):
    code, said, offered = start(practice, tmp_path, "Arbeitsbereich: uebung")
    assert offered == [PUBLIC, "Arbeitsbereich: uebung", NEW]
    assert "Redaktion für uebung als Jutta: http://127.0.0.1:" in said, said


def test_the_public_area_is_opened_without_a_workspace(practice, tmp_path):
    code, said, offered = start(practice, tmp_path, PUBLIC)
    assert "Redaktion für den öffentlichen Bereich als Jutta: http://127.0.0.1:" in said, said


@pytest.mark.parametrize("answer", ["", "false"])          # no answer; what a cancelled macOS list returns
def test_a_cancelled_choice_starts_nothing(practice, tmp_path, answer):
    code, said, offered = start(practice, tmp_path, answer)
    assert code == 0 and "nicht gestartet" in said and "http://" not in said


def test_a_store_without_any_workspace_offers_the_public_area_and_a_first_workspace(tmp_path):
    store = tmp_path / "bestand"
    oi(store, "case", "create", "probe", "--title", "Probe")           # a store with a public area only
    code, said, offered = start(store, tmp_path, PUBLIC)
    assert offered == [PUBLIC, NEW]
    assert "Redaktion für den öffentlichen Bereich als Jutta" in said, said
    code, said, offered = start(store, tmp_path, NEW, "erster", "Standard")
    assert "Redaktion für erster als Jutta" in said, said
    assert workspaces(store) == {"erster": "standard"}


@pytest.mark.parametrize("level, stored", [("Standard", "standard"), ("Keine externe KI", "keine_externe_ki")])
def test_a_new_workspace_gets_the_chosen_protection_level_and_is_opened(tmp_path, level, stored):
    store = tmp_path / "bestand"
    oi(store, "workspace", "create", "alt", "--protection", "keine_externe_ki")
    code, said, offered = start(store, tmp_path, NEW, "neu-1", level)
    assert workspaces(store) == {"alt": "keine_externe_ki", "neu-1": stored}
    assert "Redaktion für neu-1 als Jutta" in said, said
    code, said, offered = start(store, tmp_path, PUBLIC)
    strict = "Arbeitsbereich: alt  (keine externe KI)"
    assert offered == [PUBLIC, strict, "Arbeitsbereich: neu-1" + ("" if stored == "standard"
                                                                  else "  (keine externe KI)"), NEW]
    code, said, offered = start(store, tmp_path, strict)               # the entry as the list names it
    assert "Redaktion für alt als Jutta" in said, said


@pytest.mark.parametrize("answers", [(NEW, ""), (NEW, "neu", ""), (NEW, "neu", "etwas anderes")])
def test_a_new_workspace_that_is_cancelled_is_not_made(tmp_path, answers):
    store = tmp_path / "bestand"
    oi(store, "workspace", "create", "alt", "--protection", "standard")
    code, said, offered = start(store, tmp_path, *answers)
    assert code == 0 and "nichts angelegt" in said and "http://" not in said
    assert workspaces(store) == {"alt": "standard"}


@pytest.mark.parametrize("name", ["Geheim X", "alt", "--help", "-x"])   # refused, taken already, read as an option
def test_a_name_the_store_refuses_makes_nothing_and_starts_nothing(tmp_path, name):
    store = tmp_path / "bestand"
    oi(store, "workspace", "create", "alt", "--protection", "standard")
    code, said, offered = start(store, tmp_path, NEW, name, "Keine externe KI")
    assert code == 2 and "nicht angelegt" in said and "http://" not in said, said
    assert workspaces(store) == {"alt": "standard"}


def test_a_store_that_does_not_exist_is_not_made_by_starting(tmp_path):
    code, said, offered = start(tmp_path / "fehlt", tmp_path, PUBLIC)
    assert code == 2 and "gibt es nicht" in said
    assert not (tmp_path / "fehlt").exists()


def test_a_program_that_cannot_list_the_workspaces_opens_nothing(practice, tmp_path):
    failing = tmp_path / "python"             # the package's interpreter, but ``workspace list`` fails
    failing.write_text(f'#!/bin/bash\ncase " $* " in *" workspace list "*) echo kaputt >&2; exit 3;; esac\n'
                       f'exec "{sys.executable}" "$@"\n')
    failing.chmod(0o755)
    os.environ["OI_STARTER_PYTHON_FOR_TEST"] = str(failing)
    try:
        code, said, offered = start(practice, tmp_path, PUBLIC)
    finally:
        del os.environ["OI_STARTER_PYTHON_FOR_TEST"]
    assert code == 2 and offered is None and "lässt sich nicht lesen" in said and "http://" not in said, said
