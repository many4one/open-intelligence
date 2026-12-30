"""The command line of a flowing text (``redaktion/fliesstext_cli.py``): the stub, the verbatim claims, the
writer and the checker with their estimate and their limit, and the decision on each proposal. Run in this
process, with the network replaced below the guard (``flow_model_helpers``): nothing reaches a network, the key
is an invented one, and no test measures time."""

import json
import os
from pathlib import Path

import pytest

from open_intelligence import cli
from open_intelligence.redaktion import fliesstext_cli

from flow_model_helpers import HOSTED, KEY, Net, answer, hints, rows

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "uebung"
COMMON = ("--workspace", "ueb", "--actor", "Jutta")
Q1 = "Die geplante Kostengrenze lehnen wir ab."
Q2 = "Ein staatlich verwalteter Vorsorgefonds ist abzulehnen."
Q3 = "Der Wechsel zu einem anderen Anbieter ist nach fünf Jahren kostenfrei."
MODEL_ENV = {"OI_MODEL_PROVIDER": "anthropic", "OI_MODEL_BASE_URL": HOSTED, "OI_MODEL": "m",
             "OI_MODEL_PRICE_INPUT_PER_MTOK": "3", "OI_MODEL_PRICE_OUTPUT_PER_MTOK": "15", "OI_MODEL_API_KEY": KEY}
OTHER = ("OI_TRUSTED_MODEL_ENDPOINTS", "OI_MODEL_PRICES", "OI_MODEL_MAX_OUTPUT_TOKENS", "OI_MODEL_TIMEOUT")
ORDER = ("--extern-erlauben", "--hoechstens-usd", "1")


class Shell:
    """One store and the commands on it, as a person types them."""

    def __init__(self, root, monkeypatch, capsys, net):
        self.root, self.monkeypatch, self.capsys, self.net = root, monkeypatch, capsys, net
        self.said = []                         # everything any command printed

    def oi(self, *argv) -> str:
        assert cli._dispatch(argv[0], [*argv[1:], "--store", str(self.root), "--actor", "Jutta"]) == 0
        return self.capsys.readouterr().out

    def fl(self, *argv, env=None) -> tuple[int, str, str]:
        for name in OTHER:
            self.monkeypatch.delenv(name, raising=False)
        for name, value in {**MODEL_ENV, **(env or {})}.items():
            if value is None:
                self.monkeypatch.delenv(name, raising=False)
            else:
                self.monkeypatch.setenv(name, value)
        code = fliesstext_cli.main([*argv, "--store", str(self.root), *COMMON])
        done = self.capsys.readouterr()
        self.said += [done.out, done.err]
        return code, done.out, done.err

    def table(self, name: str) -> list[dict]:
        return rows(self.root / "workspaces" / self.workspace_id / "wissen" / "wissen.sqlite3",
                    f"SELECT * FROM {name} ORDER BY id")

    @property
    def workspace_id(self) -> str:
        return next(p.name for p in (self.root / "workspaces").iterdir() if p.is_dir())

    def key_nowhere(self) -> None:
        for text in self.said:
            assert KEY not in text
        for path in self.root.rglob("*"):
            if path.is_file():
                assert KEY.encode() not in path.read_bytes(), path


@pytest.fixture
def shell(tmp_path, monkeypatch, capsys):
    """A workspace with a case of two invented documents that permit external processing, and the endpoint at an
    address outside this machine."""
    root = tmp_path / "bestand"
    net = Net([answer("Text.")], addresses=("203.0.113.5",)).install(monkeypatch.setattr)
    sh = Shell(root, monkeypatch, capsys, net)
    sh.oi("workspace", "create", "ueb", "--protection", "standard")
    sh.oi("case", "create", "rente", "--workspace", "ueb", "--title", "Rente")
    for file, role, label in (("02-stellungnahme-versichererverband.md", "source", "Verband"),
                              ("01-referentenentwurf-musterrente.md", "target", "Entwurf")):
        sha = json.loads(sh.oi("originals", "import", str(EXAMPLES / file), "--workspace", "ueb", "--title", label,
                               "--author", "Erfunden", "--date", "2031-01-12", "--allow-external-processing",
                               "--json"))["sha256"]
        sh.oi("case", "add", "rente", sha, "--workspace", "ueb", "--role", role, "--label", label)
        sh.oi("knowledge", "text", "prepare", sha, "--workspace", "ueb")
    return sh


@pytest.fixture
def ready(shell):
    """The stub ``bericht`` and the claims A1 (S1), A2 (S1), A3 (T1)."""
    assert shell.fl("anlegen", "bericht", "--title", "Was die Verbände fordern", "--form", "bericht")[0] == 0
    for doc, quote in (("S1", Q1), ("S1", Q2), ("T1", Q3)):
        assert shell.fl("zitat-anlegen", "--case", "rente", "--doc", doc, "--quote", quote)[0] == 0
    return shell


def wissen(shell) -> Path:
    return next(shell.root.rglob("wissen.sqlite3"))


def model_runs(shell) -> list[dict]:
    return rows(wissen(shell), "SELECT * FROM model_runs ORDER BY id")


def stored_proposals(shell) -> list[dict]:
    return rows(wissen(shell), "SELECT * FROM text_proposals ORDER BY id")


WRITE = ("schreiben", "bericht", "--anweisung", "Schreibe kurz.", "--zitat", "1", "--zitat", "2", "--zitat", "3")


# -- the whole path ------------------------------------------------------------------------------------------------

def test_the_whole_path_from_the_stub_to_the_decided_hints(shell, tmp_path):
    code, out, err = shell.fl("anlegen", "bericht", "--title", "Was die Verbände fordern", "--form", "bericht")
    assert code == 0 and "Fließtext bericht angelegt (Form bericht)" in out
    code, out, err = shell.fl("zitat-anlegen", "--case", "rente", "--doc", "S1", "--quote", Q1)
    assert code == 0 and "Wörtliche Aussage A1 angelegt" in out
    # a changed word is no quote
    code, out, err = shell.fl("zitat-anlegen", "--case", "rente", "--doc", "S1",
                              "--quote", Q1.replace("lehnen", "weisen"))
    assert code == 2 and err.startswith("Fehler: ") and out == ""
    assert shell.fl("zitat-anlegen", "--case", "rente", "--doc", "S1", "--quote", Q2)[0] == 0
    assert shell.fl("zitat-anlegen", "--case", "rente", "--doc", "T1", "--quote", Q3)[0] == 0
    code, out, err = shell.fl("zitat-anlegen", "--case", "rente", "--doc", "S9", "--quote", Q1)
    assert code == 2 and "S9" in err

    code, out, err = shell.fl("zitate", "--case", "rente")
    listed = out.splitlines()
    assert code == 0 and len(listed) == 3
    assert listed[0].startswith("A1: ") and Q1 in listed[0] and Q2 in listed[1] and Q3 in listed[2]
    assert "nicht anbietbar" not in out

    instruction = tmp_path / "anweisung.txt"
    instruction.write_text("Schreibe einen kurzen Bericht über die Forderungen.\n", encoding="utf-8")
    order = ("schreiben", "bericht", "--anweisung-datei", str(instruction), "--zitat", "1", "--zitat", "2",
             "--zitat", "3", "--extern-erlauben")
    code, out, err = shell.fl(*order, "--schaetzen")
    assert code == 0 and "Gesendet wurde nichts." in out and shell.net.posted == []
    assert model_runs(shell) == [] and stored_proposals(shell) == []

    shell.net.replies = [answer("Der Verband lehnt die Grenze ab [[A1]].\n\n> [[A2]]\n\nEin eigener Schluss.")]
    code, out, err = shell.fl(*order, "--hoechstens-usd", "1")
    assert code == 0, err
    assert out.splitlines()[0] == f"Bestand: {shell.root.resolve()}, Arbeitsbereich: ueb"
    assert "Lauf 1: 1 Vorschlag gespeichert (Nummer 1). Am Text wurde nichts geändert." in out
    assert "Verbrauch: 9 Eingabe-Token, 4 Ausgabe-Token; Kosten 0,0001 US-Dollar (geschätzt waren höchstens " in out
    sent = shell.net.sent()
    assert sent["user"]["instruction"] == "Schreibe einen kurzen Bericht über die Forderungen."
    assert sorted(sent["user"]["quotes"]) == ["A1", "A2", "A3"] and len(shell.net.posted) == 1
    run, = model_runs(shell)
    assert run["external"] == 1 and run["outcome"] == "ok"

    code, out, err = shell.fl("vorschlaege", "bericht")
    assert code == 0 and out.startswith("Vorschlag 1 (Version 1, Passage 1, offen):")
    assert "  | Der Verband lehnt die Grenze ab [[A1]]." in out
    code, out, err = shell.fl("zeigen", "bericht")
    assert out.splitlines() == ["bericht, Version 1 (Entwurf)", "[1] Was die Verbände fordern"]
    code, out, err = shell.fl("uebernehmen", "1")
    assert code == 0 and out == "Vorschlag 1: übernommen. Der Text hat eine neue Version.\n"
    code, out, err = shell.fl("zeigen", "bericht")
    shown = out.splitlines()
    assert shown[0] == "bericht, Version 2 (Entwurf)" and shown[1] == "[1] Was die Verbände fordern"
    assert any(line.startswith("[2] Der Verband lehnt die Grenze ab") for line in shown)
    assert "übernommen" in shell.fl("vorschlaege", "bericht")[1]

    code, out, err = shell.fl("pruefen", "bericht", "--extern-erlauben", "--schaetzen")
    assert code == 0 and "Schätzung (Prüfer, Version 2)" in out and len(shell.net.posted) == 1
    assert "Zum Senden nennst du eine Obergrenze, die mindestens so hoch ist wie " in out
    assert "würde nicht gesendet" not in out
    shell.net.replies = [answer(hints(
        {"position": 2, "kind": "abweichung", "explanation": "Der Satz sagt mehr als das Zitat.",
         "replacement": "Der Verband lehnt die geplante Grenze ab [[A1]]."},
        {"position": 4, "kind": "ohne_beleg", "explanation": "Der Schluss hat keinen Beleg."}))]
    code, out, err = shell.fl("pruefen", "bericht", *ORDER)
    assert code == 0, err
    assert "Lauf 2: 2 Vorschläge gespeichert (Nummern 2, 3). Am Text wurde nichts geändert." in out
    code, out, err = shell.fl("vorschlaege", "bericht")
    assert "Hinweis 2 (Version 2, Passage 2, offen): Abweichung vom Zitat: Der Satz sagt mehr als das Zitat." in out
    assert "  | Der Verband lehnt die geplante Grenze ab [[A1]]." in out
    assert "Hinweis 3 (Version 2, Passage 4, offen): ohne Beleg: Der Schluss hat keinen Beleg." in out
    assert "Ohne neuen Wortlaut: lässt sich nur ablehnen" in out
    # a hint without a new wording can only be left as it is
    code, out, err = shell.fl("uebernehmen", "3")
    assert code == 2 and err.startswith("Fehler: Hinweis 3 schlägt keinen neuen Wortlaut vor")
    code, out, err = shell.fl("ablehnen", "3")
    assert code == 0 and out == "Vorschlag 3: abgelehnt. Der Text bleibt, wie er ist.\n"
    code, out, err = shell.fl("uebernehmen", "2", "--basis-version", "1")       # the text is at version 2
    assert code == 2 and err.startswith("Fehler: ")
    code, out, err = shell.fl("uebernehmen", "2", "--basis-version", "2")
    assert code == 0 and "Vorschlag 2: übernommen. Der Text hat eine neue Version." in out
    assert "Der Verband lehnt die geplante Grenze ab" in shell.fl("zeigen", "bericht")[1]
    final = shell.fl("vorschlaege", "bericht")[1]
    assert "Passage 2, übernommen" in final and "Passage 4, abgelehnt" in final and "offen" not in final
    shell.key_nowhere()


def test_a_local_runtime_is_not_needed_and_the_json_form_carries_the_result(ready):
    code, out, err = ready.fl(*WRITE, "--extern-erlauben", "--schaetzen", "--json")
    result = json.loads(out)
    assert code == 0 and result["endpoint"] == "external" and result["quotes"] == 3 and result["refusal"]
    assert err.startswith("Bestand: ")
    ready.net.replies = [answer("Ein Satz [[A1]].")]
    code, out, err = ready.fl(*WRITE, *ORDER, "--json")
    result = json.loads(out)
    assert code == 0 and result["tokens"] == {"input": 9, "output": 4} and result["proposals"] == [1]
    assert json.loads(ready.fl("zitate", "--case", "rente", "--json")[1])[0] == {
        "claim": 1, "text": json.loads(ready.fl("zitate", "--case", "rente", "--json")[1])[0]["text"],
        "problem": None, "external": None}
    assert json.loads(ready.fl("vorschlaege", "bericht", "--json")[1])["proposals"][0]["id"] == 1
    ready.key_nowhere()


# -- what is refused before anything is sent -----------------------------------------------------------------------

def test_without_the_consent_for_this_order_nothing_is_sent(ready):
    for more in ((), ("--hoechstens-usd", "1"), ("--schaetzen",)):
        code, out, err = ready.fl(*WRITE, *more)
        assert code == 2 and err == ("Fehler: Nichts wurde an das Modell gesendet: Deine Erlaubnis für diesen einen "
                                     "Auftrag fehlt: Das Modell läuft außerhalb dieses Rechners (im Kommando: "
                                     "--extern-erlauben).\n")
    code, out, err = ready.fl("pruefen", "bericht", "--hoechstens-usd", "1")
    assert code == 2 and "--extern-erlauben" in err
    assert ready.net.posted == [] and model_runs(ready) == [] and stored_proposals(ready) == []


@pytest.mark.parametrize("more, env, said", [
    ((), {}, "braucht eine Obergrenze für seine Kosten (im Kommando: --hoechstens-usd BETRAG, zum Beispiel "
             "--hoechstens-usd 0,50)."),
    (("--hoechstens-usd", "0"), {}, "Die Obergrenze für die Kosten eines Auftrags ist ein Betrag über null"),
    (("--hoechstens-usd", "0,0"), {}, "Die Obergrenze für die Kosten eines Auftrags ist ein Betrag über null"),
    (("--hoechstens-usd", "0,0001"), {}, "deine Obergrenze ist 0,0001 US-Dollar."),
    (("--hoechstens-usd", "0.0001"), {}, "deine Obergrenze ist 0,0001 US-Dollar."),
    (("--hoechstens-usd", "1"), {"OI_MODEL_PRICE_INPUT_PER_MTOK": None, "OI_MODEL_PRICE_OUTPUT_PER_MTOK": None},
     "kein Preis je Million Token eingerichtet"),
    (("--hoechstens-usd", "1"), {"OI_MODEL_PRICE_OUTPUT_PER_MTOK": None}, "kein Preis je Million Token eingerichtet"),
    (("--hoechstens-usd", "1"), {"OI_MODEL_API_KEY": None}, "Für das Modell ist kein Schlüssel hinterlegt."),
])
def test_an_order_whose_cost_is_not_bounded_is_not_sent(ready, more, env, said):
    for command in (WRITE, ("pruefen", "bericht")):
        code, out, err = ready.fl(*command, "--extern-erlauben", *more, env=env)
        assert code == 2 and err.startswith("Fehler: Nichts wurde an das Modell gesendet: ") and said in err, err
        assert out.startswith("Bestand: ") and len(out.splitlines()) == 1
    assert ready.net.posted == [] and model_runs(ready) == [] and stored_proposals(ready) == []
    ready.key_nowhere()


def test_a_model_that_is_not_set_up_is_said_so(ready):
    for env in ({"OI_MODEL_BASE_URL": None}, {"OI_MODEL": None}, {"OI_MODEL_PROVIDER": "anders"},
                {"OI_MODEL_PRICE_INPUT_PER_MTOK": "drei"}, {"OI_MODEL_API_KEY": KEY + "\x07"}):
        code, out, err = ready.fl(*WRITE, *ORDER, env=env)
        assert code == 2 and err.startswith("Das Modell ist nicht eingerichtet: "), err
        assert KEY not in err and "OI_MODEL_API_KEY" not in os.environ
    assert ready.net.posted == []


# -- the estimate --------------------------------------------------------------------------------------------------

def test_an_estimate_says_what_would_go_to_whom_and_sends_nothing(ready):
    code, out, err = ready.fl(*WRITE, "--extern-erlauben", "--schaetzen", "--hoechstens-usd", "1")
    lines = out.splitlines()
    assert code == 0 and err == ""
    assert lines[0] == f"Bestand: {ready.root.resolve()}, Arbeitsbereich: ueb"
    assert lines[1] == "Schätzung (Schreiber, Version 1). Gesendet wurde nichts."
    assert lines[2] == "Empfänger: anthropic, Modell m, api.anthropic.com (außerhalb dieses Rechners)."
    assert lines[3].startswith("Inhalt: 3 Zitate, ") and " Zeichen " in lines[3]
    assert lines[4].startswith("Eine Anfrage: höchstens ") and "Eingabe- und 8000 Ausgabe-Token" in lines[4]
    assert lines[5].startswith("Der ganze Auftrag: höchstens 3 Anfragen") and lines[5].endswith("US-Dollar.")
    assert lines[6] == "Deine Obergrenze: 1,0000 US-Dollar. Der Auftrag würde gesendet."
    # an estimate that reports a refusal of the cost rule ends well all the same, and needs no key
    code, out, err = ready.fl(*WRITE, "--extern-erlauben", "--schaetzen", "--hoechstens-usd", "0.0001",
                              env={"OI_MODEL_API_KEY": None})
    assert code == 0 and "Der Auftrag würde nicht gesendet: Der Auftrag könnte bis zu " in out
    assert ready.net.posted == [] and model_runs(ready) == [] and stored_proposals(ready) == []
    assert not list(ready.root.rglob("modell-laeufe/*"))
    ready.key_nowhere()


# -- the key -------------------------------------------------------------------------------------------------------

def test_the_key_leaves_the_environment_and_appears_nowhere(ready):
    ready.net.replies = [answer("Ein Satz [[A1]].")]
    code, out, err = ready.fl(*WRITE, *ORDER)
    assert code == 0 and "OI_MODEL_API_KEY" not in os.environ
    assert ready.net.posted and KEY.encode() not in ready.net.posted[0]          # the body never carries it
    for command in (("pruefen", "bericht", "--extern-erlauben", "--schaetzen"), (*WRITE, "--schaetzen"),
                    ("pruefen", "bericht")):
        ready.fl(*command)
        assert "OI_MODEL_API_KEY" not in os.environ, command
    ready.key_nowhere()


def test_a_failed_run_says_what_is_known_of_its_cost_and_never_the_key(ready):
    ready.net.replies = [(401, json.dumps({"error": {"message": f"invalid x-api-key {KEY}"}}).encode())]
    code, out, err = ready.fl(*WRITE, *ORDER)
    assert code == 4 and "Der Anbieter hat den Schlüssel nicht angenommen (auth). Trage ihn mit " in err
    assert ("Kosten unbekannt: Zu diesem Lauf wurde kein Verbrauch gemeldet. Die Anfrage kann trotzdem berechnet "
            "worden sein.") in err
    ready.net.replies = [answer("Ein Satz [[A99]].")]                    # a claim that was not offered
    code, out, err = ready.fl(*WRITE, *ORDER, "--json")
    assert code == 4 and ("Die Antwort des Modells wurde verworfen: Sie nennt ein Zitat, das dem Modell nicht "
                          "angeboten war (Regel W3).") in err
    assert "Verbrauch: 9 Eingabe-Token, 4 Ausgabe-Token; Kosten 0,0001 US-Dollar." in err
    ready.net.replies = [answer("", stop="refusal")]                     # the model declines
    code, out, err = ready.fl(*WRITE, *ORDER)
    assert code == 4 and "Das Modell hat den Auftrag abgelehnt (refused)." in err
    assert "Verbrauch: 9 Eingabe-Token, 4 Ausgabe-Token; Kosten 0,0001 US-Dollar." in err    # answered, so billed
    assert [r["outcome"] for r in model_runs(ready)] == ["failed"] * 3 and stored_proposals(ready) == []
    ready.key_nowhere()


# -- its shape -----------------------------------------------------------------------------------------------------

def test_the_commands_and_the_options_of_an_order():
    parser = fliesstext_cli.build_parser()
    commands = next(a for a in parser._actions if a.dest == "command").choices
    assert sorted(commands) == ["ablehnen", "anlegen", "pruefen", "schreiben", "uebernehmen", "vorschlaege",
                                "zeigen", "zitat-anlegen", "zitate"]
    options = {o for a in commands["schreiben"]._actions for o in a.option_strings}
    assert options == {"-h", "--help", "--anweisung", "--anweisung-datei", "--zitat", "--passage",
                       "--hoechstens-usd", "--extern-erlauben", "--schaetzen", "--actor", "--store", "--workspace",
                       "--json"}
    assert {o for a in commands["pruefen"]._actions for o in a.option_strings} == {
        "-h", "--help", "--hoechstens-usd", "--extern-erlauben", "--schaetzen", "--actor", "--store", "--workspace",
        "--json"}
    # no limit and no consent unless the person types them
    given = parser.parse_args(["pruefen", "x", "--actor", "a"])
    assert given.hoechstens_usd is None and given.extern_erlauben is False and given.schaetzen is False
    with pytest.raises(SystemExit):
        parser.parse_args(["schreiben", "x", "--actor", "a"])               # an instruction is required
    with pytest.raises(SystemExit):
        parser.parse_args(["schreiben", "x", "--anweisung", "a", "--anweisung-datei", "b", "--actor", "a"])


def test_the_adapter_is_no_command_of_the_program_and_writes_nothing_itself():
    assert not any("fliesstext" in name for name, _, _ in cli.COMMANDS)
    text = Path(fliesstext_cli.__file__).read_text(encoding="utf-8")
    for word in ("subprocess", "sqlite3", "urllib", "socket", "http.client", "tempfile", "importlib", "open(",
                 "write_text", "write_bytes", "print(config", "repr("):
        assert word not in text, word


# -- added after the review ---------------------------------------------------------------------------------------

def test_a_request_that_used_up_its_output_limit_before_any_text_says_what_it_cost(ready):
    """The costliest outcome of one request: answered, billed for the whole output limit, and no text."""
    ready.net.replies = [json.dumps({"type": "message", "model": "m", "stop_reason": "max_tokens",
                                     "content": [{"type": "thinking", "thinking": "…"}],
                                     "usage": {"input_tokens": 900, "output_tokens": 8000}}).encode()]
    code, out, err = ready.fl(*WRITE, *ORDER)
    assert code == 4 and len(ready.net.posted) == 1
    assert "Das Modell hat die erlaubte Länge seiner Antwort verbraucht, bevor es Text schrieb (truncated)." in err
    assert "Verbrauch: 900 Eingabe-Token, 8000 Ausgabe-Token; Kosten 0,1227 US-Dollar." in err
    assert "Kosten unbekannt" not in err and stored_proposals(ready) == []
    run, = model_runs(ready)
    assert json.loads(run["configuration"])["flow"]["tokens"] == {"input": 900, "output": 8000}


@pytest.mark.parametrize("reply, said", [
    (answer("Abgeschnitten", stop="max_tokens"), "Sie bricht mitten im Text ab, weil die erlaubte Länge der Antwort "
                                                 "erreicht war (Regel W2)."),
    (answer("# Eins\n\n# Zwei\n\nText."), "die Regeln eines Fließtexts verletzen"),
])
def test_a_discarded_answer_of_the_writer_says_why_in_words(ready, reply, said):
    ready.net.replies = [reply]
    code, out, err = ready.fl(*WRITE, *ORDER)
    assert code == 4 and "Die Antwort des Modells wurde verworfen: " in err and said in err, err
    assert "Verbrauch: 9 Eingabe-Token, 4 Ausgabe-Token" in err


@pytest.mark.parametrize("reply, said", [
    ("kein json", "nicht die verlangte Form einer Liste von Hinweisen (Regel C1)."),
    (hints({"position": 9, "kind": "kritik", "explanation": "Das stimmt nicht."}),
     "Ein Hinweis nennt eine Passage, die es nicht gibt, eine unbekannte Art oder hat keine brauchbare Erklärung "
     "(Regel C3)."),
    (hints({"position": 1, "kind": "kritik", "explanation": "x", "mehr": 1}), "(Regel C2)."),
    (hints({"position": 1, "kind": "kritik", "explanation": "x", "replacement": 7}), "(Regel C4)."),
])
def test_a_discarded_answer_of_the_checker_says_why_in_words(ready, reply, said):
    ready.net.replies = [answer(reply)]
    code, out, err = ready.fl("pruefen", "bericht", *ORDER)
    assert code == 4 and "Die Antwort des Modells wurde verworfen: " in err and said in err, err
    assert "kein Vorschlag wurde gespeichert" in err and stored_proposals(ready) == []


@pytest.mark.parametrize("amount", ["0,5", "0.5", "1", "0,50"])
def test_an_amount_is_written_with_a_comma_or_a_point(ready, amount):
    """Every amount the program shows has a comma; one typed that way is taken."""
    ready.net.replies = [answer("Ein Satz [[A1]].")]
    code, out, err = ready.fl(*WRITE, "--extern-erlauben", "--hoechstens-usd", amount)
    assert code == 0 and "Lauf 1: 1 Vorschlag gespeichert" in out, err
    assert fliesstext_cli.build_parser().parse_args(
        ["pruefen", "x", "--actor", "a", "--hoechstens-usd", amount]).hoechstens_usd == float(amount.replace(",", "."))


@pytest.mark.parametrize("amount", ["viel", "1,5,0", "1e3", "-1", "0,5 USD", "", "inf", "nan", "٣"])
def test_what_is_no_amount_is_said_in_german_and_nothing_is_sent(ready, amount, capsys):
    with pytest.raises(SystemExit) as stopped:
        ready.fl(*WRITE, "--extern-erlauben", f"--hoechstens-usd={amount}")
    err = capsys.readouterr().err
    assert stopped.value.code == 2 and ready.net.posted == []
    assert err.startswith("Fehler: --hoechstens-usd ist ein Betrag in US-Dollar, zum Beispiel 0,50.")
    assert "usage:" not in err and "invalid" not in err


@pytest.mark.parametrize("argv", [
    (*WRITE, "--e", "--ho", "1"),                           # not the consent, not the limit
    (*WRITE, "--extern", "--hoechstens-usd", "1"),
    (*WRITE, "--extern-erlauben", "--hoechstens", "1"),
    (*WRITE, "--extern-erlauben", "--schaetz"),             # not the estimate either
    ("pruefen", "bericht", "--ext", "--hoechstens-usd", "1"),
    ("pruefen", "bericht", "--extern-erlauben", "--sch"),
    ("schreiben", "bericht", "--anw", "x", "--extern-erlauben", "--hoechstens-usd", "1"),
    ("uebernehmen", "1", "--basis", "1"),
])
def test_no_shortened_option_is_taken(ready, argv, capsys):
    """Neither the consent for an order outside this machine nor its limit is given by a few letters."""
    with pytest.raises(SystemExit) as stopped:
        ready.fl(*argv)
    err = capsys.readouterr().err
    assert stopped.value.code == 2 and err.startswith("Fehler: "), err
    assert ready.net.posted == [] and model_runs(ready) == [] and stored_proposals(ready) == []


def test_every_parser_of_the_command_line_refuses_shortened_options():
    parser = fliesstext_cli.build_parser()
    commands = next(a for a in parser._actions if a.dest == "command").choices
    assert parser.allow_abbrev is False and all(p.allow_abbrev is False for p in commands.values())


@pytest.mark.parametrize("argv, said", [
    (("uebernehmen", "NUMMER"), "Fehler: NUMMER ist eine Zahl, nicht „NUMMER“."),
    (("schreiben", "bericht"), "Fehler: Im Kommando fehlt eine dieser Angaben: --anweisung --anweisung-datei."),
    (("zeigen",), "Fehler: Im Kommando fehlt: KURZNAME."),
    (("schreiben", "bericht", "--anweisung", "x", "--zitat"), "Fehler: Nach --zitat fehlt die Angabe."),
    (("pruefen", "bericht", "--nochwas"), "Fehler: Das gehört nicht in dieses Kommando: --nochwas."),
])
def test_a_command_that_cannot_be_read_is_answered_in_german(ready, argv, said, capsys):
    with pytest.raises(SystemExit) as stopped:
        ready.fl(*argv)
    err = capsys.readouterr().err
    assert stopped.value.code == 2 and err.startswith(said), err
    assert "usage:" not in err and "error:" not in err and "--help" in err


def test_the_slips_on_the_path_of_the_guide_are_answered_in_german(ready, tmp_path):
    ready.net.replies = [answer("Ein Satz [[A1]].")]
    assert ready.fl(*WRITE, *ORDER)[0] == 0
    assert ready.fl("uebernehmen", "1")[0] == 0
    for argv, said in (
            (("uebernehmen", "1"), "Fehler: Vorschlag 1 ist schon entschieden.\n"),
            (("ablehnen", "7"), "Fehler: Es gibt keinen Vorschlag und keinen Hinweis mit der Nummer 7.\n"),
            (("schreiben", "bericht", "--anweisung", "x", "--passage", "2", "--zitat", "9", "--extern-erlauben",
              "--schaetzen"),
             "Fehler: Nichts wurde an das Modell gesendet: Es gibt keine Aussage A9 in diesem Bereich.\n"),
            (("schreiben", "bericht", "--anweisung-datei", str(tmp_path / "nichtda.txt"), "--passage", "2",
              "--extern-erlauben", "--schaetzen"), f"Fehler: Die Datei {tmp_path / 'nichtda.txt'} gibt es nicht.\n"),
            (("zitat-anlegen", "--case", "rente", "--doc", "S1", "--quote", Q1.replace("lehnen", "weisen")),
             "Fehler: Das Zitat steht so nicht im gespeicherten Text. Eine wörtliche Aussage braucht ein Zitat, "
             "das Wort für Wort stimmt.\n"),
            (("zitat-anlegen", "--case", "rente", "--doc", "S9", "--quote", Q1),
             "Fehler: Der Fall rente hat kein bestätigtes Dokument S9.\n"),
            (("zitate", "--case", "gibtsnicht"), "Fehler: Es gibt keinen Fall gibtsnicht in diesem Bereich.\n"),
            (("zeigen", "gibtsnicht"), "Fehler: Es gibt keinen Artikel gibtsnicht in diesem Bereich.\n")):
        code, out, err = ready.fl(*argv)
        assert (code, err) == (2, said), (argv, err)
    code, out, err = ready.fl("pruefen", "bericht", *ORDER, env={"OI_MODEL": None})
    assert (code, err) == (2, "Das Modell ist nicht eingerichtet: Der Name des Modells fehlt. Rufe "
                              "scripts/claude-schluessel.sh auf.\n")
    assert fliesstext_cli.main(["zeigen", "bericht", "--store", str(ready.root), "--workspace", "falsch",
                                "--actor", "Jutta"]) == 2
    assert ready.capsys.readouterr().err == "Fehler: Diesen Arbeitsbereich gibt es nicht.\n"
    assert len(ready.net.posted) == 1


def test_a_case_that_does_not_exist_is_not_shown_as_a_case_without_claims(ready):
    """A mistyped name is said so; an existing case without verbatim claims still gets its own sentence."""
    code, out, err = ready.fl("zitate", "--case", "rennte")
    assert code == 2 and out == "" and "keinen Fall rennte" in err
    ready.oi("case", "create", "leer", "--workspace", "ueb", "--title", "Leer")
    code, out, err = ready.fl("zitate", "--case", "leer")
    assert (code, out) == (0, "Der Fall leer hat keine wörtlichen Aussagen.\n")


def test_a_second_first_draft_is_not_ordered_while_the_first_one_waits(ready):
    """Both could be adopted one after the other, and the text would hold both; the second one costs money."""
    ready.net.replies = [answer("Erster Entwurf [[A1]].")]
    assert ready.fl(*WRITE, *ORDER)[0] == 0
    ready.net.replies = [answer("Zweiter Entwurf [[A2]].")]
    code, out, err = ready.fl(*WRITE, *ORDER)
    assert code == 2 and err == ("Fehler: Nichts wurde an das Modell gesendet: Für diesen Text liegt schon ein "
                                 "erster Entwurf als Vorschlag vor (Nummer 1). Übernimm ihn oder lehne ihn ab; erst "
                                 "danach kann ein neuer bestellt werden.\n")
    assert len(ready.net.posted) == 1 and len(model_runs(ready)) == 1
    assert ready.fl("ablehnen", "1")[0] == 0
    code, out, err = ready.fl(*WRITE, *ORDER)
    assert code == 0 and "Lauf 2: 1 Vorschlag gespeichert (Nummer 2)" in out
    assert ready.fl("uebernehmen", "2")[0] == 0
    assert ready.fl("uebernehmen", "1")[0] == 2
    shown = ready.fl("zeigen", "bericht")[1]
    assert "Zweiter Entwurf [[A2]]." in shown and "Erster Entwurf" not in shown


def test_a_claim_that_is_no_locked_quote_now_is_listed_as_not_offerable(ready):
    """What ``zitate`` says is what the order would be held to: a claim that rests on two quotes is none."""
    from open_intelligence import cli_common
    from open_intelligence.knowledge.articles import Articles
    from open_intelligence.knowledge.store import KnowledgeStore
    from flow_model_helpers import WITH_CONSENT
    ctx = cli_common.context(str(ready.root), "ueb")
    k = KnowledgeStore(ctx, WITH_CONSENT)
    sha = k.rests_on([1])[1]["originals"][0]
    k.add_quote(1, sha256=sha, quote=Q2, actor="Jutta")
    rows_ = Articles(k).offerable("rente")
    assert [r["claim"] for r in rows_] == [1, 2, 3] and rows_[0]["problem"] and rows_[1]["problem"] is None
    code, out, err = ready.fl("zitate", "--case", "rente")
    listed = out.splitlines()
    assert code == 0 and listed[0].startswith("A1: nicht anbietbar: ") and Q1 not in listed[0]
    assert listed[1].startswith("A2: ") and "nicht anbietbar" not in listed[1] and Q2 in listed[1]
    # and the order is held to the same: offered, it is refused before anything is sent
    code, out, err = ready.fl(*WRITE, *ORDER)
    assert code == 2 and "Nichts wurde an das Modell gesendet" in err and ready.net.posted == []


def test_a_claim_whose_source_forbids_external_ai_is_marked_and_the_refusal_names_it(ready, tmp_path):
    own = tmp_path / "eigen.md"
    own.write_text("# Eigenes\n\nDas ist ein eigener Satz ohne Erlaubnis.\n", encoding="utf-8")
    sha = json.loads(ready.oi("originals", "import", str(own), "--workspace", "ueb", "--title", "Eigenes",
                              "--author", "Erfunden", "--date", "2031-01-12", "--json"))["sha256"]
    ready.oi("case", "add", "rente", sha, "--workspace", "ueb", "--role", "source", "--label", "Eigenes")
    ready.oi("knowledge", "text", "prepare", sha, "--workspace", "ueb")
    code, out, err = ready.fl("zitat-anlegen", "--case", "rente", "--doc", "S2",
                              "--quote", "Das ist ein eigener Satz ohne Erlaubnis.")
    assert code == 0 and "Wörtliche Aussage A4 angelegt" in out, err
    code, out, err = ready.fl("zitate", "--case", "rente")
    listed = out.splitlines()
    assert code == 0 and len(listed) == 5 and listed[3].startswith("A4: ") and "eigener Satz" in listed[3]
    assert listed[4] == ("  Nur für ein Modell auf diesem Rechner, nicht für eines außerhalb: Die Quellregeln "
                         "dieses Originals erlauben keine Verarbeitung durch externe KI.")
    assert not any("Nur für ein Modell auf diesem Rechner" in line for line in listed[:3])
    rows_ = json.loads(ready.fl("zitate", "--case", "rente", "--json")[1])
    assert [bool(r["external"]) for r in rows_] == [False, False, False, True]
    # the estimate and the order say which quote it is, by its number
    for more in (("--schaetzen",), ("--hoechstens-usd", "1")):
        code, out, err = ready.fl(*WRITE, "--zitat", "4", "--extern-erlauben", *more)
        assert code == 2 and err.startswith("Fehler: Nichts wurde an das Modell gesendet: Zitat A4: Original "
                                            f"{sha[:12]} darf dafür nicht verwendet werden: "), err
    assert ready.net.posted == [] and model_runs(ready) == []
