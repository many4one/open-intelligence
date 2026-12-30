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
    """What the scripts get. No OI_ variable is inherited: other tests of the same run leave some behind (OI_AUDIT_PLAIN)."""
    inherited = {name: value for name, value in os.environ.items() if not name.startswith("OI_")}
    return {**inherited, "OI_STARTER_PYTHON": os.environ.get("OI_STARTER_PYTHON_FOR_TEST", sys.executable),
            "PYTHONDONTWRITEBYTECODE": "1", "OI_MODEL_SETTINGS": "/gibt/es/nicht",
            "OI_STARTER_SECURITY": "/usr/bin/false", **more}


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


# -- the flowing text of the practice store, its commands and the key (scripts/fliesstext.sh, --------------------
# -- scripts/claude-schluessel.sh). No test here has the consent, a limit and a key together: nothing can be sent.
# -- The real program runs with an address that does not exist (``SETTINGS``) and so gets no key at all; the
# -- settings with the address of the Anthropic API (``CLAUDE``) are read only by a stand-in for the interpreter.

MARKER = "sk-ant-ERFUNDEN-nur-fuer-den-test-4711"
WRITE = ("schreiben", "musterrente-bericht", "--anweisung-datei",
         str(SCRIPTS.parent / "examples" / "uebung" / "anweisung-schreiber.txt"),
         "--zitat", "1", "--zitat", "2", "--zitat", "3", "--zitat", "4")
SETTINGS = ("OI_MODEL_PROVIDER=anthropic\nOI_MODEL_BASE_URL=https://modell.invalid/v1\nOI_MODEL=uebungsmodell\n"
            "OI_MODEL_PRICE_INPUT_PER_MTOK=3\nOI_MODEL_PRICE_OUTPUT_PER_MTOK=15\n")
ADDRESS = "https://api.anthropic.com/v1"
CLAUDE = SETTINGS.replace("https://modell.invalid/v1", ADDRESS)


def keychain(folder, *, stored: bool = True):
    """A program in the place of /usr/bin/security: it notes every call, gives the invented key when asked for
    it, and has an entry or none. Returns ``(program, calls)``; ``calls()`` are the argument lists so far."""
    folder.mkdir(parents=True, exist_ok=True)
    log, have, tool = folder / "aufrufe", folder / "vorhanden", folder / "security"
    if stored:
        have.write_text("")
    tool.write_text(f'''#!/bin/bash
{{ printf '%s\\037' "$@"; printf '\\n'; }} >>"{log}"
case "$1" in
    find-generic-password)
        [ -f "{have}" ] || exit 44
        for a in "$@"; do [ "$a" != "-w" ] || echo "{MARKER}"; done ;;
    add-generic-password)
        [ ! -f "{folder}/scheitert" ] || exit 1
        : >"{have}" ;;
esac
''')
    tool.chmod(0o755)

    def calls():
        return [line.split("\x1f")[:-1] for line in log.read_text().splitlines()] if log.exists() else []
    return tool, calls


def fliesstext(store, *argv, settings=None, security=None, **more):
    env = environment(**more)
    env.pop("OI_MODEL_SETTINGS", None)
    if settings is not None:
        env["OI_MODEL_SETTINGS"] = str(settings)
    if security is not None:
        env["OI_STARTER_SECURITY"] = str(security)
    return subprocess.run(["bash", str(SCRIPTS / "fliesstext.sh"), str(store), "uebung", *argv],
                          capture_output=True, text=True, timeout=300, env=env)


def model_runs(store) -> int:
    import sqlite3
    database, = store.rglob("wissen.sqlite3")
    with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as db:
        return db.execute("SELECT count(*) FROM model_runs").fetchone()[0]


@pytest.fixture
def setup(tmp_path):
    settings = tmp_path / "einstellungen" / "modell.conf"
    settings.parent.mkdir()
    settings.write_text(SETTINGS, encoding="utf-8")
    tool, calls = keychain(tmp_path / "schluesselbund")
    return {"settings": settings, "security": tool, "calls": calls}


def test_the_practice_store_holds_the_stub_and_four_verbatim_claims_that_can_be_offered(practice):
    done = fliesstext(practice, "zitate", "--case", "musterrente")
    lines = done.stdout.splitlines()
    assert done.returncode == 0 and [line.split(":")[0] for line in lines] == ["A1", "A2", "A3", "A4"], done.stderr
    assert "nicht anbietbar" not in done.stdout
    assert "Die geplante Kostengrenze lehnen wir ab." in lines[0] and "nach fünf Jahren kostenfrei" in lines[3]
    shown = fliesstext(practice, "zeigen", "musterrente-bericht").stdout.splitlines()
    assert shown == ["musterrente-bericht, Version 1 (Entwurf)", "[1] Übung: Was die Verbände zur Musterrente fordern"]
    article = json.loads(oi(practice, "knowledge", "article", "show", "musterrente-bericht", "--workspace", "uebung",
                            "--json"))
    assert article["number"] == 1


def test_an_estimate_in_the_practice_store_reads_no_key_and_sends_nothing(practice, setup):
    done = fliesstext(practice, *WRITE, "--extern-erlauben", "--schaetzen", settings=setup["settings"],
                      security=setup["security"])
    assert done.returncode == 0, done.stderr
    assert setup["calls"]() == []                                       # the Keychain was not asked at all
    assert "Gesendet wurde nichts." in done.stdout and "Inhalt: 4 Zitate, " in done.stdout
    assert "Empfänger: anthropic, Modell uebungsmodell, modell.invalid (außerhalb dieses Rechners)." in done.stdout
    assert "Zum Senden nennst du eine Obergrenze, die mindestens so hoch ist wie " in done.stdout
    assert "würde nicht gesendet" not in done.stdout
    assert model_runs(practice) == 0 and MARKER not in done.stdout + done.stderr


def test_an_order_to_another_address_gets_no_key_and_without_the_consent_nothing_is_sent(practice, setup):
    done = fliesstext(practice, *WRITE, settings=setup["settings"], security=setup["security"])
    assert done.returncode == 2
    assert setup["calls"]() == []                # the settings name another address: the Keychain is not asked
    assert f"Der Schlüssel wird nur an {ADDRESS} gegeben." in done.stderr
    assert "Nichts wurde an das Modell gesendet" in done.stderr and "--extern-erlauben" in done.stderr
    assert model_runs(practice) == 0 and MARKER not in done.stdout + done.stderr
    for path in practice.rglob("*"):                                    # and the key is in no file of the store
        if path.is_file():
            assert MARKER.encode() not in path.read_bytes(), path


def interpreter(folder):
    """A program in the place of the interpreter: it notes its arguments and what it sees of the model."""
    seen = folder / "gesehen"
    fake = folder / "python"
    fake.write_text(f'''#!/bin/bash
{{ printf 'ARG=%s\\n' "$@"
  if [ "${{OI_MODEL_API_KEY:-}}" = "{MARKER}" ]; then echo KEY=the-marker
  elif [ -n "${{OI_MODEL_API_KEY+x}}" ]; then echo KEY=another; else echo KEY=unset; fi
  env | grep '^OI_' | grep -v '^OI_MODEL_API_KEY=' | grep -v '^OI_STARTER_' | grep -v '^OI_MODEL_SETTINGS=' | LC_ALL=C sort
}} >"{seen}"
''')
    fake.chmod(0o755)
    return fake, lambda: seen.read_text().splitlines()


def test_the_key_goes_to_the_one_process_in_its_environment_and_never_as_an_argument(tmp_path, setup):
    (tmp_path / "bestand").mkdir()
    fake, seen = interpreter(tmp_path)
    setup["settings"].write_text(CLAUDE, encoding="utf-8")
    hostile = {"OI_MODEL_API_KEY": "ein-anderer", "OI_TRUSTED_MODEL_ENDPOINTS": "https://modell.invalid/v1",
               "OI_MODEL_PRICES": "x=1/2", "OI_MODEL": "fremd", "OI_MODEL_BASE_URL": "https://fremd.invalid/v1",
               "OI_MODEL_TIMEOUT": "1", "OI_MODEL_MAX_OUTPUT_TOKENS": "5"}
    from_file = ["OI_MODEL=uebungsmodell", f"OI_MODEL_BASE_URL={ADDRESS}",
                 "OI_MODEL_PRICE_INPUT_PER_MTOK=3", "OI_MODEL_PRICE_OUTPUT_PER_MTOK=15", "OI_MODEL_PROVIDER=anthropic"]

    def run(*argv):
        done = fliesstext(tmp_path / "bestand", *argv, settings=setup["settings"], security=setup["security"],
                          OI_STARTER_PYTHON=str(fake), **hostile)
        assert done.returncode == 0 and MARKER not in done.stdout + done.stderr, done.stderr
        lines = seen()
        return ([line[4:] for line in lines if line.startswith("ARG=")],
                next(line for line in lines if line.startswith("KEY=")),
                [line for line in lines if line.startswith("OI_")])
    for command in (("schreiben", "x", "--anweisung", "a", "--extern-erlauben", "--hoechstens-usd", "1"),
                    ("pruefen", "x")):
        arguments, key, model = run(*command)
        assert arguments == ["-m", "open_intelligence.redaktion.fliesstext_cli", *command, "--store",
                             str(tmp_path / "bestand"), "--workspace", "uebung", "--actor", "Jutta"]
        assert key == "KEY=the-marker" and model == from_file           # only the settings file counts
    asked = len(setup["calls"]())
    assert asked == 2
    assert setup["calls"]()[0] == ["find-generic-password", "-s", "open-intelligence-claude", "-a",
                                   os.environ.get("USER") or subprocess.run(["id", "-un"], capture_output=True,
                                                                            text=True).stdout.strip(), "-w"]
    # an estimate gets no key, and the Keychain is not asked; nor does anything that begins like --schaetzen
    # (the program takes no shortened option, and the key is not read for a command it will refuse)
    for command in (("schreiben", "x", "--anweisung", "a", "--schaetzen"), ("pruefen", "x", "--schaetzen"),
                    ("pruefen", "x", "--extern-erlauben", "--schaetz", "--hoechstens-usd", "1"),
                    ("pruefen", "x", "--sch")):
        arguments, key, model = run(*command)
        assert key == "KEY=unset" and model == from_file and command[-1] in arguments
    # the other commands get neither a key nor a model
    for command in (("zitate", "--case", "musterrente"), ("vorschlaege", "x"), ("uebernehmen", "1"),
                    ("anlegen", "x", "--title", "t", "--form", "bericht")):
        arguments, key, model = run(*command)
        assert key == "KEY=unset" and model == []
    assert len(setup["calls"]()) == asked


@pytest.mark.parametrize("changed", [
    CLAUDE.replace("OI_MODEL_PROVIDER=anthropic", "OI_MODEL_PROVIDER=openai"),
    CLAUDE.replace(ADDRESS, "https://example.invalid/v1"),
    CLAUDE.replace(ADDRESS, ADDRESS + "/"),
    CLAUDE.replace(ADDRESS, "http://api.anthropic.com/v1"),
    CLAUDE.replace(ADDRESS, ADDRESS + ".example.invalid/v1"),
    CLAUDE.replace("OI_MODEL_PROVIDER=anthropic\n", ""),
    CLAUDE.replace(f"OI_MODEL_BASE_URL={ADDRESS}\n", ""),
])
def test_the_key_goes_to_the_anthropic_api_at_its_one_address_only(tmp_path, setup, changed):
    """Settings that name another provider or another address get no key, whatever the order says."""
    (tmp_path / "bestand").mkdir()
    fake, seen = interpreter(tmp_path)
    setup["settings"].write_text(changed, encoding="utf-8")
    done = fliesstext(tmp_path / "bestand", "pruefen", "x", "--extern-erlauben", "--hoechstens-usd", "1",
                      settings=setup["settings"], security=setup["security"], OI_STARTER_PYTHON=str(fake))
    assert done.returncode == 0 and "KEY=unset" in seen() and setup["calls"]() == []
    assert f"Der Schlüssel wird nur an {ADDRESS} gegeben." in done.stderr and MARKER not in done.stdout + done.stderr


def test_what_the_settings_file_leaves_out_is_not_taken_from_the_calling_shell(tmp_path, setup):
    """Prices and a provider left in the calling shell decide nothing: a settings file without those lines gives
    the program none (it then refuses the order: its cost cannot be bounded)."""
    (tmp_path / "bestand").mkdir()
    fake, seen = interpreter(tmp_path)
    setup["settings"].write_text(f"OI_MODEL_BASE_URL={ADDRESS}\nOI_MODEL=uebungsmodell\n", encoding="utf-8")
    done = fliesstext(tmp_path / "bestand", "pruefen", "x", "--extern-erlauben", "--hoechstens-usd", "1",
                      settings=setup["settings"], security=setup["security"], OI_STARTER_PYTHON=str(fake),
                      OI_MODEL_PRICE_INPUT_PER_MTOK="0.000001", OI_MODEL_PRICE_OUTPUT_PER_MTOK="0.000001",
                      OI_MODEL_PROVIDER="anthropic", OI_MODEL_API_KEY="ein-anderer")
    assert done.returncode == 0, done.stderr
    assert [line for line in seen() if line.startswith("OI_")] == ["OI_MODEL=uebungsmodell",
                                                                   f"OI_MODEL_BASE_URL={ADDRESS}"]
    assert "KEY=unset" in seen() and setup["calls"]() == []      # no provider in the file: no key either


def test_a_key_in_the_place_of_the_model_name_stops_the_order_and_is_not_repeated(tmp_path, setup):
    (tmp_path / "bestand").mkdir()
    fake, seen = interpreter(tmp_path)
    setup["settings"].write_text(CLAUDE.replace("OI_MODEL=uebungsmodell", f"OI_MODEL={MARKER}"), encoding="utf-8")
    for more in ((), ("--schaetzen",)):
        done = fliesstext(tmp_path / "bestand", "pruefen", "x", *more, settings=setup["settings"],
                          security=setup["security"], OI_STARTER_PYTHON=str(fake))
        assert done.returncode == 2 and "wie ein Schlüssel aussieht" in done.stderr
        assert MARKER not in done.stdout + done.stderr
    assert not (tmp_path / "gesehen").exists() and setup["calls"]() == []


def test_a_call_without_a_command_is_answered_in_german(tmp_path):
    for argv in ((), ("uebung",)):
        done = subprocess.run(["bash", str(SCRIPTS / "fliesstext.sh"), *([str(tmp_path)] if argv else []), *argv],
                              capture_output=True, text=True, timeout=120, env=environment())
        assert done.returncode == 2 and done.stderr.startswith("So wird es aufgerufen: scripts/fliesstext.sh ")
        assert "usage" not in done.stderr and "line " not in done.stderr


def test_without_an_entry_in_the_keychain_the_order_runs_without_a_key(tmp_path, setup):
    (tmp_path / "bestand").mkdir()
    fake, seen = interpreter(tmp_path)
    setup["settings"].write_text(CLAUDE, encoding="utf-8")
    empty, calls = keychain(tmp_path / "leer", stored=False)
    done = fliesstext(tmp_path / "bestand", "pruefen", "x", settings=setup["settings"], security=empty,
                      OI_STARTER_PYTHON=str(fake), OI_MODEL_API_KEY="ein-anderer")
    assert done.returncode == 0 and "KEY=unset" in seen() and len(calls()) == 1


@pytest.mark.parametrize("line, said", [
    (f"OI_MODEL_API_KEY={MARKER}", "Die Zeile OI_MODEL_API_KEY gehört nicht in diese Datei"),
    (f"OI_TRUSTED_MODEL_ENDPOINTS={MARKER}", "Die Zeile OI_TRUSTED_MODEL_ENDPOINTS gehört nicht in diese Datei"),
    (f"PATH={MARKER}", "Die Zeile PATH gehört nicht in diese Datei"),
    (MARKER, "Zeile 6 der Datei"),
    (f"export OI_MODEL={MARKER}", "Zeile 6 der Datei"),
    (f"$(echo {MARKER} >&2)", "Zeile 6 der Datei"),
])
def test_a_settings_file_with_any_other_line_stops_the_order_and_its_value_is_not_repeated(tmp_path, setup, line,
                                                                                         said):
    (tmp_path / "bestand").mkdir()
    fake, seen = interpreter(tmp_path)
    setup["settings"].write_text(SETTINGS + line + "\n", encoding="utf-8")
    done = fliesstext(tmp_path / "bestand", "pruefen", "x", settings=setup["settings"], security=setup["security"],
                      OI_STARTER_PYTHON=str(fake))
    assert done.returncode == 2 and said in done.stderr, done.stderr
    assert MARKER not in done.stdout + done.stderr
    assert not (tmp_path / "gesehen").exists() and setup["calls"]() == []      # nothing was started or asked


def test_comments_and_empty_lines_of_the_settings_file_are_skipped(tmp_path, setup):
    (tmp_path / "bestand").mkdir()
    fake, seen = interpreter(tmp_path)
    setup["settings"].write_text("# Modell\n\n" + SETTINGS + "OI_MODEL_TIMEOUT=300", encoding="utf-8")   # no last newline
    done = fliesstext(tmp_path / "bestand", "pruefen", "x", "--schaetzen", settings=setup["settings"],
                      security=setup["security"], OI_STARTER_PYTHON=str(fake))
    assert done.returncode == 0 and "OI_MODEL_TIMEOUT=300" in seen() and "OI_MODEL=uebungsmodell" in seen()


def test_without_settings_or_without_a_store_no_order_is_started(tmp_path, setup):
    (tmp_path / "bestand").mkdir()
    fake, seen = interpreter(tmp_path)
    done = fliesstext(tmp_path / "bestand", "pruefen", "x", settings=tmp_path / "fehlt.conf",
                      security=setup["security"], OI_STARTER_PYTHON=str(fake))
    assert done.returncode == 2 and "Rufe zuerst scripts/claude-schluessel.sh auf" in done.stderr
    done = fliesstext(tmp_path / "keiner", "pruefen", "x", settings=setup["settings"], security=setup["security"],
                      OI_STARTER_PYTHON=str(fake))
    assert done.returncode == 2 and "gibt es nicht" in done.stderr and not (tmp_path / "keiner").exists()
    assert not (tmp_path / "gesehen").exists() and setup["calls"]() == []


def enter_key(tmp_path, answers: str, *, tool, settings):
    return subprocess.run(["bash", str(SCRIPTS / "claude-schluessel.sh")], input=answers, capture_output=True,
                          text=True, timeout=120,
                          env=environment(OI_STARTER_SECURITY=str(tool), OI_MODEL_SETTINGS=str(settings),
                                          HOME=str(tmp_path / "zuhause")))


def test_the_key_is_asked_for_by_the_system_tool_and_the_settings_hold_nothing_secret(tmp_path):
    tool, calls = keychain(tmp_path / "schluesselbund", stored=False)
    settings = tmp_path / "neu" / "ordner" / "modell.conf"
    done = enter_key(tmp_path, "mein-modell-1\n2.5\n12\n", tool=tool, settings=settings)
    assert done.returncode == 0, done.stderr
    find, add = calls()
    assert find[0] == "find-generic-password" and "-w" not in find and "-g" not in find    # reads no secret
    assert add[0] == "add-generic-password" and add[-1] == "-w"         # no value after -w: the tool asks, hidden
    assert add[1:-1] == ["-U", "-s", "open-intelligence-claude", "-a", find[find.index("-a") + 1], "-l",
                         "Open Intelligence: Claude"]
    assert "Du siehst dabei nichts" in done.stdout and "Fertig." in done.stdout
    assert settings.read_text(encoding="utf-8").splitlines() == [
        "OI_MODEL_PROVIDER=anthropic", "OI_MODEL_BASE_URL=https://api.anthropic.com/v1", "OI_MODEL=mein-modell-1",
        "OI_MODEL_PRICE_INPUT_PER_MTOK=2.5", "OI_MODEL_PRICE_OUTPUT_PER_MTOK=12"]
    assert settings.stat().st_mode & 0o777 == 0o600 and settings.parent.stat().st_mode & 0o777 == 0o700
    assert [p.name for p in settings.parent.iterdir()] == ["modell.conf"]              # no intermediate file is left
    # again: the entry exists; "no" keeps the key, Enter keeps each setting, another answer replaces it
    done = enter_key(tmp_path, "n\n\n\n15\n", tool=tool, settings=settings)
    assert done.returncode == 0 and "Es ist schon ein Schlüssel hinterlegt. Ersetzen? (j/N)" in done.stdout
    assert [c[0] for c in calls()] == ["find-generic-password", "add-generic-password", "find-generic-password"]
    assert settings.read_text(encoding="utf-8").splitlines()[2:] == [
        "OI_MODEL=mein-modell-1", "OI_MODEL_PRICE_INPUT_PER_MTOK=2.5", "OI_MODEL_PRICE_OUTPUT_PER_MTOK=15"]
    done = enter_key(tmp_path, "j\n\n\n\n", tool=tool, settings=settings)
    assert done.returncode == 0 and calls()[-1][0] == "add-generic-password" and calls()[-1][-1] == "-w"
    # what the scripts hand to each other: the file this one wrote is one the other reads
    (tmp_path / "bestand").mkdir()
    fake, seen = interpreter(tmp_path)
    assert fliesstext(tmp_path / "bestand", "pruefen", "x", "--schaetzen", settings=settings, security=tool,
                      OI_STARTER_PYTHON=str(fake)).returncode == 0
    assert "OI_MODEL=mein-modell-1" in seen() and "OI_MODEL_PRICE_OUTPUT_PER_MTOK=15" in seen()


def test_a_key_that_was_not_stored_and_answers_that_do_not_fit_write_no_settings(tmp_path):
    tool, calls = keychain(tmp_path / "schluesselbund", stored=False)
    settings = tmp_path / "neu" / "modell.conf"
    (tmp_path / "schluesselbund" / "scheitert").write_text("")
    done = enter_key(tmp_path, "modell\n1\n2\n", tool=tool, settings=settings)
    assert done.returncode == 1 and "Der Schlüssel wurde nicht hinterlegt." in done.stderr and not settings.exists()
    (tmp_path / "schluesselbund" / "scheitert").unlink()
    # a name with a blank, a price with a comma, a price of zero: asked again; the answers end before a valid one
    done = enter_key(tmp_path, "mein modell\nmodell\n2,5\n0\n0.0\n", tool=tool, settings=settings)
    assert done.returncode == 1 and done.stderr.count("Das passt nicht.") == 4
    assert "Die Einstellungen wurden nicht geändert." in done.stderr and not settings.exists()
    done = enter_key(tmp_path, "n\nmein modell\nmodell\n2,5\n2.5\n$(id)\n7\n", tool=tool, settings=settings)
    assert done.returncode == 0 and settings.read_text(encoding="utf-8").splitlines()[2:] == [
        "OI_MODEL=modell", "OI_MODEL_PRICE_INPUT_PER_MTOK=2.5", "OI_MODEL_PRICE_OUTPUT_PER_MTOK=7"]


def test_a_key_pasted_as_the_model_name_or_as_a_price_is_not_taken_written_or_shown(tmp_path):
    """The key is pasted a third time, where the name of the model is asked: it is no answer."""
    tool, calls = keychain(tmp_path / "schluesselbund", stored=False)
    settings = tmp_path / "neu" / "modell.conf"
    done = enter_key(tmp_path, f"{MARKER}\n", tool=tool, settings=settings)
    assert done.returncode == 1 and "Das sieht wie ein Schlüssel aus." in done.stderr and not settings.exists()
    assert MARKER not in done.stdout + done.stderr
    done = enter_key(tmp_path, f"n\n{MARKER}\nSK-ant-GROSS\nmodell\n{MARKER}\n3\n15\n", tool=tool, settings=settings)
    assert done.returncode == 0 and done.stderr.count("Das sieht wie ein Schlüssel aus.") == 3
    assert MARKER not in settings.read_text(encoding="utf-8") + done.stdout + done.stderr
    assert settings.read_text(encoding="utf-8").splitlines()[2] == "OI_MODEL=modell"
    # a settings file that holds one from before: the name so far is not shown, and Enter does not keep it
    settings.write_text(CLAUDE.replace("OI_MODEL=uebungsmodell", f"OI_MODEL={MARKER}"), encoding="utf-8")
    done = enter_key(tmp_path, "n\n\nneues-modell\n\n\n", tool=tool, settings=settings)
    assert done.returncode == 0 and MARKER not in done.stdout + done.stderr
    assert "OI_MODEL=neues-modell" in settings.read_text(encoding="utf-8").splitlines()
    assert "trage den höheren ein" in done.stdout


@pytest.mark.parametrize("settings, entry", [(True, True), (False, True), (True, False)])
def test_the_starter_hands_the_key_to_the_redaktion_through_a_pipe_only(practice, tmp_path, settings, entry):
    key, conf = "sk-ant-erfunden-0815", tmp_path / "modell.conf"
    if settings:
        conf.write_text("OI_MODEL=m\n", encoding="utf-8")
    security, fake, answers = tmp_path / "security", tmp_path / "python", tmp_path / "antworten"
    security.write_text(f"""#!/bin/bash
{'' if entry else 'exit 44'}
[ "${{!#}}" = -w ] && echo {key}
exit 0
""", encoding="utf-8")
    fake.write_text(f"""#!/bin/bash
case " $* " in *" redaktion "*) ;; *) exec {sys.executable} "$@";; esac
echo "ARGS $*"; env | sed 's/^/ENV /'
if [ -n "${{OI_MODEL_KEY_FD:-}}" ]; then echo "KEY $(cat <&"$OI_MODEL_KEY_FD")"; else echo "NO KEY"; fi
""", encoding="utf-8")
    for program in (security, fake):
        program.chmod(0o755)
    answers.write_text(PUBLIC + "\n", encoding="utf-8")
    done = subprocess.run(["bash", "-x", str(SCRIPTS / "redaktion-starten.sh"), str(practice)], capture_output=True, text=True,
                          timeout=300, env=environment(OI_STARTER_ANSWERS=str(answers), OI_STARTER_PYTHON=str(fake),
                                                       OI_MODEL_SETTINGS=str(conf), OI_STARTER_SECURITY=str(security),
                                                       OI_MODEL_KEY_FD="77"))
    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    assert (f"KEY {key}" in lines) == (settings and entry) and ("NO KEY" in lines) == (not (settings and entry))
    assert key not in done.stderr and not any(key in line for line in lines if not line.startswith("KEY "))
