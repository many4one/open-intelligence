"""The dates and the bills a person plans her articles by (``knowledge.planning``). Everything here is invented; no network.

T1 a date is kept, changed, done and removed, in every workspace; T2 what is past or near stands on the overview; T3 a wrong day, an empty
or hidden text is refused, and covered where it was typed before; T4 a file nobody wrote here is counted, never shown, and a link is not
followed. G1 the list is fetched on a click with two parameters and the key in the header; G2 stages fall into groups, an unknown one
runs; G3 a choice survives a new list and says what changed; G4 a failed or empty answer leaves the list; G5 without a key nothing is asked; G6 after a choice the page stays
where it was."""

from datetime import date, timedelta
import json
import threading
import time
from urllib.parse import parse_qs, urlsplit

import pytest

from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge.articles import HIDDEN, Articles
from open_intelligence.knowledge.planning import Dates, Laws, bill, day, group
from open_intelligence.knowledge.store import KnowledgeError
from open_intelligence.redaktion import news, planning

from conftest import FakeResponse
from test_lesung import DRAFT, s  # noqa: F401
from test_lesung_redaktion import d, hide_quote  # noqa: F401
from test_redaktion import client, post

KEY = "nur-ein-test"
TODAY = date.today()


def procedure(number, title, stage="Überwiesen", last="2026-12-10", **more):
    return {"id": str(number), "typ": "Vorgang", "vorgangstyp": "Gesetzgebung", "wahlperiode": 21, "titel": title, "beratungsstand": stage,
            "datum": last, "aktualisiert": "2026-12-11T10:00:00+01:00", "initiative": ["Bundesregierung"], "sachgebiet": ["Wirtschaft"], **more}


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    for name in ("eins", "zwei"):
        WorkspaceRegistry(root).create(name, actor="tester", purpose="test", protection="standard")
    return root


@pytest.fixture
def c(root):
    return client(root, "eins")


class Bundestag:
    """The interface of DIP: pages of two bills, or an answer given instead."""

    def __init__(self, bills):
        self.bills, self.instead, self.asked = bills, None, []

    def __call__(self, url, headers, timeout):
        self.asked.append((url, headers))
        status, body = self.instead or (200, None)
        if body is None:
            at = int(parse_qs(urlsplit(url).query).get("cursor", ["0"])[0])
            body = json.dumps({"numFound": len(self.bills), "cursor": str(min(at + 2, len(self.bills))), "documents": self.bills[at:at + 2]}).encode()
        return FakeResponse(status, body, {"Content-Type": "application/json"})


@pytest.fixture
def dip(monkeypatch):
    server = Bundestag([procedure(1, "Gesetz zum Strommarkt", "Verkündet", inkrafttreten=[{"datum": (TODAY + timedelta(40)).isoformat()}]),
                        procedure(2, "Gesetz &uuml;ber <b>Kredite</b>", last="2026-12-20", abstract="Regelt Kredite<br>neu"),
                        procedure(3, "Gesetz zur Rente", "Abgelehnt")])
    monkeypatch.setattr(planning, "TRANSPORT", server)
    monkeypatch.setenv("DIP_API_KEY", KEY)
    return server


def fetch(c):
    assert post(c, "/gesetze/holen", c.get("/gesetze").text).status_code == 303
    deadline = time.monotonic() + 30
    while 'http-equiv="refresh"' in (page := c.get("/gesetze?stand=alle").text):
        assert time.monotonic() < deadline
        time.sleep(0.02)
    return page


def test_t1_a_date_is_kept_changed_done_and_removed_in_every_workspace(root, c):
    page = c.get("/termine").text
    assert "Es steht kein Termin an." in page
    assert post(c, "/termine", page, datum="1.2.2050", was="Antwort des <Ministeriums>", art="aktualisieren", notiz="Teil 3").status_code == 303
    page = client(root, "zwei").get("/termine").text
    assert "1.2.2050" in page and "Antwort des &lt;Ministeriums&gt;" in page and "Artikel aktualisieren" in page and "Teil 3" in page
    name = page.split('href="/termin/')[1].split('"')[0]
    form = c.get(f"/termin/{name}").text
    assert 'value="1.2.2050"' in form
    post(c, f"/termin/{name}", form, schritt="aendern", datum="2050-03-04", was="Anderes", art="schreiben")
    assert "4.3.2050" in (page := c.get("/termine").text) and "Anderes" in page and "Ministeriums" not in page
    post(c, f"/termin/{name}", form, schritt="erledigt")
    assert "Erledigt (1)" in c.get("/termine").text
    post(c, f"/termin/{name}", form, schritt="offen")
    assert "Erledigt (1)" not in c.get("/termine").text
    post(c, f"/termin/{name}", form, schritt="loeschen")
    assert "Es steht kein Termin an." in c.get("/termine").text and c.get(f"/termin/{name}").status_code == 400


def test_t2_what_is_past_or_near_stands_on_the_overview(c):
    page = c.get("/termine").text
    for days, what in ((-3, "Vorbei"), (0, "Heute dran"), (14, "Bald"), (15, "Spaeter")):
        post(c, "/termine", page, datum=(TODAY + timedelta(days)).isoformat(), was=what, art="termin")
    overview = c.get("/").text
    assert all(what in overview for what in ("Vorbei", "Heute dran", "Bald", "seit 3 Tagen überfällig")) and "Spaeter" not in overview
    assert c.get("/termine").text.index("Vorbei") < c.get("/termine").text.index("Spaeter")


@pytest.mark.parametrize("wrong", ["", "31.2.2027", "morgen", "1.2.1999", "2027-1-1"])
def test_t3_a_wrong_day_is_refused(c, wrong):
    assert post(c, "/termine", c.get("/termine").text, datum=wrong, was="x", art="termin").status_code == 400
    with pytest.raises(KnowledgeError):
        day(wrong)
    assert "Es steht kein Termin an." in c.get("/termine").text


def test_t3_an_empty_or_unknown_field_is_refused(c):
    page = c.get("/termine").text
    for fields in ({"was": " ", "art": "termin"}, {"was": "x", "art": "anderes"}, {"was": "x" * 201, "art": "termin"}, {"was": "a\u202eb", "art": "termin"}):
        assert post(c, "/termine", page, datum="1.2.2050", **fields).status_code == 400
    assert c.post("/termine", data={"csrf": "0" * 64, "datum": "1.2.2050", "was": "x", "art": "termin"}).status_code == 403


def test_t3_hidden_wording_is_refused_and_covered(d):  # noqa: F811
    quote = DRAFT.splitlines()[1]
    dates, laws = (kind(Articles(d["k"]), d["orders"].folder.parent.parent) for kind in (Dates, Laws))
    name = dates.add(datum="1.2.2050", was=quote[:200], art="termin", notiz="harmlos", actor="jutta")
    laws.keep(21, [procedure(1, quote)], 1)
    hide_quote(d, "draft", quote)
    assert dates.get(name)["was"] == HIDDEN and dates.all()[0][0]["was"] == HIDDEN and dates.all()[0][0]["notiz"] == "harmlos"
    assert laws.all()["gesetze"][0]["titel"] == HIDDEN
    for call in (lambda: dates.add(datum="1.2.2050", was="x", art="termin", notiz=quote, actor="jutta"),
                 lambda: laws.choose("1", "merken", quote, actor="jutta")):
        with pytest.raises(KnowledgeError, match="gesperrten Wortlaut"):
            call()
    page = d["c"].get("/termine").text + d["c"].get("/gesetze").text
    assert quote not in page


def test_t4_a_file_nobody_wrote_here_is_counted_and_a_link_not_followed(root, c, tmp_path):
    post(c, "/termine", c.get("/termine").text, datum="1.2.2050", was="Echt", art="termin")
    folder = next(root.parent.rglob("planung/termine"))
    (folder / f"{'a' * 32}.json").write_text(json.dumps({"datum": "2050-01-01", "was": "Fremd"}))
    (folder / f"{'b' * 32}.json").write_text("kein JSON")
    page = c.get("/termine").text
    assert "Echt" in page and "Fremd" not in page and "2 Termine ließen" in page
    folder.rename(tmp_path / "woanders")
    folder.symlink_to(tmp_path / "woanders")
    assert "Echt" not in c.get("/termine").text
    assert post(c, "/termine", page, datum="1.2.2050", was="Neu", art="termin").status_code == 400


def test_g1_the_list_is_fetched_on_a_click_and_sends_nothing_else(c, dip):
    assert "Noch keine Liste geholt." in c.get("/gesetze").text and not dip.asked
    page = fetch(c)
    assert "3 Gesetze der 21. Wahlperiode" in page and "unvollständig" not in page
    assert "Gesetz über Kredite" in page and "Regelt Kredite neu" in page
    assert page.index("Kredite") < page.index("Strommarkt")          # the latest step first
    assert [url.split("?")[1] for url, _ in dip.asked] == ["f.vorgangstyp=Gesetzgebung&f.wahlperiode=21", "f.vorgangstyp=Gesetzgebung&f.wahlperiode=21&cursor=2",
                                                           "f.vorgangstyp=Gesetzgebung&f.wahlperiode=21&cursor=3"][:len(dip.asked)]
    assert all(KEY not in url and headers["Authorization"] == f"ApiKey {KEY}" for url, headers in dip.asked) and KEY not in page


def test_g2_stages_fall_into_groups_and_the_page_shows_what_is_not_in_force(c, dip):
    assert [group(s) for s in ("Überwiesen", "Ganz neuer Stand", "", "Verabschiedet", "Verkündet", "Abgelehnt", "Einbringung abgelehnt")] == \
        ["laufend", "laufend", "laufend", "beschlossen", "verkuendet", "beendet", "beendet"]
    fetch(c)
    page = c.get("/gesetze").text
    assert "Kredite" in page and "Strommarkt" not in page and "Rente" not in page
    assert "Strommarkt" in c.get("/gesetze?stand=verkuendet").text and "Strommarkt" not in c.get("/gesetze?stand=alle&q=kredite").text
    assert "1 Gesetz," in c.get("/gesetze?stand=alle&q=regelt+kredite").text and "0 Gesetze" in c.get("/gesetze?gebiet=Umwelt").text


def test_g3_a_choice_stays_and_says_what_changed(root, c, dip):
    page = fetch(c)
    assert post(c, "/gesetz/2", page, wahl="auswerten", notiz="für Februar").status_code == 303
    post(c, "/gesetz/3", page, wahl="nein")
    other = client(root, "zwei").get("/gesetze?stand=alle").text
    assert "Das will ich auswerten (1)" in other and "für Februar" in other and "Rente" not in other and "Neu seit deiner Auswahl" not in other
    dip.bills[1] = procedure(2, "Gesetz über Kredite", "Verkündet", last="2027-01-01")
    page = fetch(c)
    assert "Neu seit deiner Auswahl" in page and "Vorher: Überwiesen" in page
    post(c, "/gesetz/2", page, wahl="auswerten", notiz="für Februar")
    assert "Neu seit deiner Auswahl" not in c.get("/gesetze").text
    dip.bills = dip.bills[:1]
    assert "Steht nicht mehr in der geholten Liste" in fetch(c)
    post(c, "/gesetz/2", page, wahl="")
    assert "Das will ich auswerten" not in c.get("/gesetze").text
    assert post(c, "/gesetz/999", page, wahl="merken").status_code == 400 and post(c, "/gesetz/2x", page, wahl="merken").status_code == 400


def test_g3_a_list_that_arrives_while_the_page_is_made_is_shown_next(c, dip, monkeypatch):
    """The fetch ends after the page read the old list: then the page still asks to be loaded again."""
    fetch(c)
    jobs, read, go = c.app.state.jobs, Laws.all, threading.Event()
    jobs.start(planning.JOB, planning.JOB, "", 0, lambda progress: go.wait(60) and {})

    def ends_then(self):
        found = read(self)
        go.set()
        while jobs.running(planning.JOB):
            time.sleep(0.01)
        return found
    monkeypatch.setattr(Laws, "all", ends_then)
    assert 'http-equiv="refresh"' in c.get("/gesetze").text and 'http-equiv="refresh"' not in c.get("/gesetze").text


def test_g3_a_date_is_filled_in_from_a_bill(c, dip):
    fetch(c)
    page = c.get("/termine?gesetz=1").text
    assert 'value="Gesetz zum Strommarkt"' in page and planning.german_day((TODAY + timedelta(40)).isoformat()) in page
    assert "Es steht kein Termin an." in page and c.get("/termine?gesetz=77").status_code == 400


@pytest.mark.parametrize("instead, said", [((401, b"{}"), "abgelehnt"), ((200, b'{"numFound": 0, "documents": []}'), "keine Gesetze geliefert"),
                                           ((200, b"kein JSON"), "nicht zu verwenden")])
def test_g4_a_failed_or_empty_answer_leaves_the_list(c, dip, instead, said):
    fetch(c)
    dip.instead = instead
    page = fetch(c)
    assert said in page and "Gesetz über Kredite" in page and "3 Gesetze der 21." in page


def test_g4_a_damaged_list_is_said_and_the_choice_stays(root, c, dip):
    post(c, "/gesetz/2", fetch(c), wahl="merken")
    next(root.parent.rglob("planung/gesetze.json")).write_text('{"abgerufen": "x", "gesetze": [1]}')
    page = c.get("/gesetze").text
    assert "nicht lesbar" in page and "Gemerkt (1)" in page


def test_g5_without_a_key_nothing_is_asked(c, dip, monkeypatch):
    monkeypatch.delenv("DIP_API_KEY")
    refused = post(c, "/gesetze/holen", c.get("/gesetze").text)
    assert refused.status_code == 400 and "bundestag-schluessel.sh" in refused.text and not dip.asked


def test_what_is_no_bill_is_not_kept():
    assert bill({**procedure(1, "x"), "vorgangstyp": "Antrag"}) is None and bill(procedure(1, " ")) is None
    assert bill({**procedure("1/../2", "x")}) is None
    assert bill(procedure(1, "x", inkrafttreten=[{"datum": "bald"}, 7, {"datum": "2027-01-01"}]))["in_kraft"] == ["2027-01-01"]


def test_g5_the_key_comes_through_a_pipe_and_goes_into_the_header_alone(root, dip, monkeypatch):
    import os
    from open_intelligence.redaktion import cli
    from open_intelligence.redaktion.app import Config, create_app
    from test_redaktion import TOKEN
    monkeypatch.delenv("DIP_API_KEY")
    read, write = os.pipe()
    os.write(write, b"aus-dem-schluesselbund\n")
    os.close(write)
    monkeypatch.setenv("OI_DIP_KEY_FD", str(read))
    key = cli._key("OI_DIP_KEY_FD", "the Bundestag")
    assert "OI_DIP_KEY_FD" not in os.environ
    page = fetch(client(root, app=create_app(Config(str(root), "eins", "jutta", TOKEN, dip_key=key))))
    assert {headers["Authorization"] for _, headers in dip.asked} == {"ApiKey aus-dem-schluesselbund"} and "aus-dem" not in page


def test_g5_the_starter_hands_the_key_over_through_a_pipe(root, tmp_path):
    from test_starter import PUBLIC, SCRIPTS, environment
    import subprocess
    import sys
    security, fake, answers = tmp_path / "security", tmp_path / "python", tmp_path / "antworten"
    security.write_text('#!/bin/bash\ncase " $* " in *" open-intelligence-dip "*) ;; *) exit 44;; esac\n[ "${!#}" = -w ] && echo erfunden-0815\nexit 0\n')
    fake.write_text(f'#!/bin/bash\ncase " $* " in *" redaktion "*) ;; *) exec {sys.executable} "$@";; esac\necho "ARGS $*"; env\n'
                    'echo "KEY $(cat <&"$OI_DIP_KEY_FD")"\n')
    for program in (security, fake):
        program.chmod(0o755)
    answers.write_text(PUBLIC + "\n")
    done = subprocess.run(["bash", "-x", str(SCRIPTS / "redaktion-starten.sh"), str(root)], capture_output=True, text=True, timeout=120,
                          env=environment(OI_STARTER_ANSWERS=str(answers), OI_STARTER_PYTHON=str(fake), OI_STARTER_SECURITY=str(security)))
    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    assert "KEY erfunden-0815" in lines and not any("0815" in line for line in lines if not line.startswith("KEY ")) and "0815" not in done.stderr


def test_g6_after_a_choice_the_page_stays_where_it_was(root, c, dip):
    import re
    page = fetch(c)

    from test_redaktion import BASE
    c.headers["Origin"] = BASE

    def choose(page, place, wahl):
        row = page.split(f'<tr id="{place}">')[1].split("</tr>")[0]
        given = dict(re.findall(r'<input type="hidden" name="([a-z]+)" value="([^"]*)">', row))
        answer = c.post(f"/gesetz/{place[1:]}", data={**given, "wahl": wahl})
        assert answer.status_code == 303
        return answer.headers["location"]
    assert re.findall(r'<tr id="(g\d)">', page) == ["g2", "g3", "g1"]
    there = choose(page, "g3", "auswerten")
    assert there.startswith("/gesetze?seite=1&stand=alle&") and there.endswith("#g3")
    page = c.get("/gesetze?stand=alle").text
    assert "ausgewählt</span>" in page
    assert "#" not in choose(page, "a3", "merken")           # alone above: no row beside it
    assert choose(page, "g3", "nein").endswith("#g1")                                                       # gone from the list: the next one
    page = c.get("/gesetze?stand=alle&q=Gesetz").text
    assert choose(page, "g3", "nein").endswith("#g3") and "q=Gesetz" in choose(page, "g3", "nein")          # a search shows it still
    bad = post(c, "/gesetz/2", page, wahl="merken", platz="x\"><script>", seite="1#x", stand="//boese.example")
    assert bad.status_code == 303 and bad.headers["location"].startswith("/gesetze?") and "#" not in bad.headers["location"] \
        and "script" not in bad.headers["location"]


def test_g7_every_page_of_the_list_is_one_click_away(root, c, dip, monkeypatch):
    monkeypatch.setattr(planning, "PAGE_SIZE", 1)
    fetch(c)
    page = c.get("/gesetze?seite=2&stand=alle&q=Gesetz").text.replace("&amp;", "&")
    for n in (1, 3):
        assert page.count(f'<a href="/gesetze?seite={n}&stand=alle&q=Gesetz&gebiet=" aria-label="Seite {n}">{n}</a>') == 2       # above and below
    assert page.count('<strong aria-current="page">2</strong>') == 2 and 'aria-label="Seite 4"' not in page


def test_a_note_never_goes_to_a_session(root, c, dip, capsys):
    from open_intelligence.redaktion import lesung_cli
    post(c, "/gesetz/2", fetch(c), wahl="auswerten", notiz="geheimes Interview")
    post(c, "/gesetz/1", c.get("/gesetze").text, wahl="merken")
    WorkspaceRegistry(root).create("streng", actor="tester", purpose="test", protection="keine_externe_ki")

    def ask(workspace, *more):
        code = lesung_cli.main(["gesetze", "--store", str(root), "--workspace", workspace, "--actor", "jutta", *more])
        return code, "".join(capsys.readouterr())
    assert ask("eins", "--extern-erlauben") == (0, "2  Gesetz über Kredite\n")
    for refused in (ask("streng", "--extern-erlauben"), ask("eins")):
        assert refused[0] != 0 and "Kredite" not in refused[1] and "Interview" not in refused[1]
    assert "An Claude gehen nur Nummer und Titel, keine Notiz." in c.get("/gesetze").text


def test_covered_wording_is_not_written_over(d):  # noqa: F811
    quote = DRAFT.splitlines()[1]
    dates, laws = (kind(Articles(d["k"]), d["orders"].folder.parent.parent) for kind in (Dates, Laws))
    name = dates.add(datum="1.2.2050", was="Kosten", art="termin", notiz=quote, actor="jutta")
    laws.keep(21, [procedure(1, "x")], 1)
    laws.choose("1", "merken", quote, actor="jutta")
    hide_quote(d, "draft", quote)
    dates.change(name, datum="2.2.2050", was="Kosten", art="termin", notiz=HIDDEN, actor="jutta")
    laws.choose("1", "auswerten", HIDDEN, actor="jutta")
    assert dates.get(name)["notiz"] == HIDDEN and dates.get(name)["datum"] == "2050-02-02"
    assert dates._kept(name)["notiz"] == quote and json.loads((laws.folder / "auswahl/1.json").read_text())["notiz"] == quote


def test_t4_a_folder_that_cannot_be_read_is_said(root, c, monkeypatch):
    post(c, "/termine", c.get("/termine").text, datum=TODAY.isoformat(), was="Heute dran", art="termin")
    page = c.get("/termine").text

    def fails(self):
        raise PermissionError("no")
    monkeypatch.setattr(Dates, "all", fails)
    answer = c.get("/termine")
    assert answer.status_code == 400 and "lässt sich nicht lesen" in answer.text
    overview = c.get("/")
    assert overview.status_code == 200 and "Nicht alle Termine ließen sich lesen." in overview.text
    monkeypatch.setattr(Dates, "add", lambda self, **given: fails(self))
    assert post(c, "/termine", page, datum="1.2.2050", was="x", art="termin").status_code == 400


def test_what_is_left_out_of_the_list_is_said(c, dip):
    post(c, "/gesetz/3", fetch(c), wahl="nein")
    assert "Dazu 1, das dich nicht interessiert" in c.get("/gesetze?stand=alle").text


@pytest.fixture(autouse=True)
def the_bundestag_answers(monkeypatch):
    """For the table of every route of the Redaktion (``requests_of_the_plans``): a key, and the invented interface instead of the network."""
    monkeypatch.setattr(planning, "TRANSPORT", Bundestag([procedure(1, "Gesetz zum Strommarkt")]))
    monkeypatch.setenv("DIP_API_KEY", KEY)
    monkeypatch.delenv("LOBBYREGISTER_API_KEY", raising=False)
    monkeypatch.setattr(news, "TRANSPORT", planning.TRANSPORT)


def requests_of_the_plans() -> list[tuple]:
    """(route, special, what makes (address, form) in that test's world, marks) for the pages „Organisationen“, „Termine“, „Gesetze“,
    „Neue Dokumente“ and „Fall wechseln“."""
    def kept(w, kind):
        from open_intelligence import cli_common
        from open_intelligence.knowledge import lesung_ablage
        from open_intelligence.knowledge.store import KnowledgeStore
        from test_flow_export import AUTH
        return kind(Articles(KnowledgeStore(cli_common.context(w.root, "fall"), AUTH)), lesung_ablage.beside(w.root).parent)

    def a_date(w) -> str:
        return "/termin/" + kept(w, Dates).add(datum="1.2.2050", was="Antwort", art="termin", actor="jutta")

    def a_bill(w) -> str:
        kept(w, Laws).keep(21, [procedure(1, "Gesetz zum Strommarkt")], 1)
        return "/gesetz/1"
    return [(route, "", made, []) for route, made in (
        ("GET /organisationen", lambda w: ("/organisationen?alle=ja", None)),
        ("GET /bereich", lambda w: ("/bereich", None)),
        ("POST /bereich", lambda w: ("/bereich", {"bereich": "oeffentlich"})),
        ("GET /termine", lambda w: (a_date(w) and "/termine", None)),
        ("POST /termine", lambda w: ("/termine", {"datum": "1.2.2050", "was": "Antwort", "art": "termin"})),
        ("GET /termin/{id}", lambda w: (a_date(w), None)),
        ("POST /termin/{id}", lambda w: (a_date(w), {"schritt": "erledigt"})),
        ("GET /gesetze", lambda w: (a_bill(w) and "/gesetze", None)),
        ("POST /gesetze/holen", lambda w: ("/gesetze/holen", {})),
        ("GET /fall/{name}/neues", lambda w: ("/fall/depot/neues", None)),
        ("POST /fall/{name}/neues", lambda w: ("/fall/depot/neues", {"schritt": "nachsehen"})),
        ("POST /gesetz/{id}", lambda w: (a_bill(w), {"wahl": "merken"})))]
