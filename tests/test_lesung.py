"""Reading a case with a Claude session (ADR-083): what is handed out, and the check of what comes back.

The conditions: D1 a document whose source forbids external models is never handed out, listed, searched or named;
D2 nothing without the consent of the run, also when the endpoint is configured as trusted; D3 the wording of a
hidden quote is covered in every output and no entry may quote it; D4 every output is recorded before it is
returned, and nothing is returned without its record; D5 not after a deletion; D6 the level of the workspace."""

from dataclasses import replace
import json

import pytest

from open_intelligence.acquisition.common import PUBLIC_SOURCE_OPERATIONS, RESEARCH_PURPOSE
from open_intelligence.cases import report
from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.core.foundation import Operation, SourceRestrictions
from open_intelligence.data import protection
from open_intelligence.data.original_store import OperatorAuthority, StoreError
from open_intelligence.data.scope import ScopeContext, WorkspaceRegistry
from open_intelligence.knowledge import lesung, lesung_bericht
from open_intelligence.knowledge.lesung import COVER, Reading, ReadingError
from open_intelligence.knowledge.store import TEXT_PREPARE, KnowledgeStore
from open_intelligence.redaktion import lesung_cli
from fixed_rules import FixedRules
from test_export import store_original

DRAFT = "§ 1 Kosten\nDie Kosten dürfen höchstens 1,5 Prozent betragen.\n§ 2 Fonds\nErlaubt sind inländische Fonds.\n"
LAW = "§ 1 Kosten\nDie Kosten dürfen höchstens 1,0 Prozent betragen.\n§ 2 Fonds\nErlaubt sind inländische Fonds.\n"
LETTER = ("Der Musterverband (MV) nimmt Stellung. Wir fordern, dass die Kosten höchstens 1,0 Prozent betragen "
          "dürfen. Vertraulich nennt Erika Muster ihre Kontonummer an dieser Stelle. Inländische Fonds begrüßen wir "
          "aus-\ndrücklich.\n")
CLOSED = "Der Geheimverband fordert eine Ausnahme von allen Kostenregeln dieses Gesetzes.\n"
SECRET = "Erika Muster ihre Kontonummer an dieser Stelle"
OPEN = SourceRestrictions(RESEARCH_PURPOSE, PUBLIC_SOURCE_OPERATIONS | {Operation.EXTERNAL_PROCESS})
NO_EXTERNAL = SourceRestrictions(RESEARCH_PURPOSE, PUBLIC_SOURCE_OPERATIONS - {Operation.EXTERNAL_PROCESS})
OPERATIONS = frozenset({Operation.READ, Operation.PROCESS, Operation.PERSIST, Operation.REFERENCE, Operation.DELETE,
                        Operation.EXTERNAL_PROCESS})
CONSENT = OperatorAuthority("jutta", RESEARCH_PURPOSE, OPERATIONS, "test")
RULES = FixedRules({"dip": OPEN, "ministerium": OPEN, "lobbyregister": OPEN, "anhoerung": NO_EXTERNAL})


@pytest.fixture
def s(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="jutta", purpose="test", protection="standard")
    ctx = ScopeContext.workspace(root, "fall", rules=RULES)
    cases = CaseStore(ctx)
    cases.create("f", title="Kosten", actor="jutta")
    knowledge, made = KnowledgeStore(ctx, CONSENT), {}
    for name, text, provider, role, day, kind in (
            ("draft", DRAFT, "ministerium", "target", "2025-12-01", "referentenentwurf"),
            ("law", LAW, "dip", "target", "2026-05-29", "gesetzesbeschluss"),
            ("letter", LETTER, "lobbyregister", "source", "2026-01-10", None),
            ("closed", CLOSED, "anhoerung", "source", "2026-02-10", None)):
        kept = store_original(ctx, text, f"{name}.txt", provider=provider,
                              restrictions=NO_EXTERNAL if name == "closed" else OPEN)
        knowledge.stored_text(kept.sha256, "", TEXT_PREPARE)
        cases.add("f", kept.sha256, role=role, label=f"Dokument {name}", authority=CONSENT, actor="jutta",
                  found_by=FoundBy.of("manual", date=day, **({"kind": kind} if kind else {})))
        made[name] = kept
    return {"root": root, "ctx": ctx, "k": knowledge, **made}


def reading(s, authority=CONSENT) -> Reading:
    return Reading(KnowledgeStore(s["ctx"], authority), "f")


def of(r: Reading, original) -> lesung.Document:
    return next(d for d in r.documents.values() if d.sha256 == original.sha256)


def cite(r, original, quote: str) -> dict:
    d = of(r, original)
    start = d.text.index(quote)
    return {"kennung": d.kennung, "start": start, "ende": start + len(quote), "zitat": quote}


def entries(r, s) -> list[dict]:
    rule = "Die Kosten dürfen höchstens 1,0 Prozent betragen."
    fund = "Erlaubt sind inländische Fonds."
    who = {"sprecher": "Musterverband (MV)", "sprecher_beleg": "text"}
    return [
        {"nr": 1, "typ": "regelung", "aussage": "Kosten höchstens 1,0 Prozent", "vorschrift": "§ 1",
         **cite(r, s["law"], rule), "erstmals": cite(r, s["law"], rule), "bedeutung": "Mehr darf es nicht kosten."},
        {"nr": 2, "typ": "regelung", "aussage": "Nur inländische Fonds", **cite(r, s["law"], fund),
         "erstmals": cite(r, s["draft"], fund)},
        {"nr": 3, "typ": "position", "art": "forderung", "aussage": "Kostendeckel von 1,0 Prozent", **who,
         **cite(r, s["letter"], "Wir fordern, dass die Kosten höchstens 1,0 Prozent betragen dürfen.")},
        {"nr": 4, "typ": "position", "art": "zustimmung", "aussage": "Begrüßt inländische Fonds", **who,
         **cite(r, s["letter"], "Inländische Fonds begrüßen wir")},
        {"nr": 5, "typ": "abgleich", "aussage": "Der Wert ist gleich.", "position_nr": 3, "regelung_nrn": [1],
         "ergebnis": "entspricht"},
        {"nr": 6, "typ": "fehlen", "aussage": "Keine Angabe zu Altverträgen", "gesucht": "Altvertrag, Bestand"}]


def short(r, e, text: str) -> str:
    return lesung_bericht.lesefassung(r, e, text, stand="25.12.2026", tools="Claude")


def full(r, e) -> str:
    return lesung_bericht.detail(r, e, title="Kosten", stand="25.12.2026", tools="Claude")


def changed(e, nr: int, **change) -> list[dict]:
    return [{**x, **change} if x["nr"] == nr else x for x in e]


def add(s, name: str, text: str, *, role="source", day="2026-01-10", kind=None, label=None):
    kept = store_original(s["ctx"], text, f"{name}.txt", provider="dip", restrictions=OPEN)
    s["k"].stored_text(kept.sha256, "", TEXT_PREPARE)
    CaseStore(s["ctx"]).add("f", kept.sha256, role=role, label=label or f"Dokument {name}", authority=CONSENT,
                            actor="jutta", found_by=FoundBy.of("manual", **({"date": day} if day else {}),
                                                               **({"kind": kind} if kind else {})))
    return kept


def runs(s) -> list[dict]:
    folder = s["ctx"].directory / protection.RUNS
    return [json.loads(p.read_text()) for p in folder.glob("*.json") if not p.name.endswith(protection.TEXTS)] \
        if folder.exists() else []


def hide(s):
    s["k"].add_verbatim_claim(sha256=s["letter"].sha256, quote=SECRET, actor="jutta", case="f")
    evidence = s["k"].evidence(1)[0]["id"]
    s["k"].block("evidence", evidence, reason="privacy", actor="jutta")


# -- handing out ------------------------------------------------------------------------------------------------

def test_a_permitted_text_is_handed_out_and_recorded_as_possibly_transmitted(s):
    r = reading(s)
    d = of(r, s["letter"])
    assert "Musterverband" in r.read([d.kennung])
    request, = runs(s)[0]["requests"]
    assert request["transmission"] == protection.UNKNOWN_TRANSMISSION and request["endpoint"]["class"] == "external"
    assert request["originals"] == [s["letter"].sha256]


def test_d1_a_document_closed_to_external_models_is_not_given_named_or_found(s):
    r = reading(s)
    assert len(r.not_permitted) == 1 and s["closed"].sha256 not in {d.sha256 for d in r.documents.values()}
    listing = r.listing()
    assert "closed" not in listing and s["closed"].sha256[:12] not in listing
    assert "Nicht für externe KI erlaubt und nicht gelesen: 1" in listing
    assert r.search(["Geheimverband"]).startswith("0 Stellen")
    with pytest.raises(ReadingError, match="may be read here"):
        r.read([f"{s['closed'].sha256[:12]}-{'0' * 12}"])
    assert all(s["closed"].sha256 not in proof["originals"] for proof in runs(s))


def test_d1_the_decision_itself_refuses_a_closed_document_that_is_forced_in(s):
    r = reading(s)
    forced = replace(of(r, s["letter"]), sha256=s["closed"].sha256, text=CLOSED)
    with pytest.raises(StoreError):
        r.hand_out(CLOSED, [forced])
    assert not runs(s)


def test_d2_without_consent_nothing_may_be_read_even_if_the_endpoint_is_called_trusted(s, monkeypatch):
    monkeypatch.setenv("OI_TRUSTED_MODEL_ENDPOINTS", lesung.PROVIDER_URL)
    without = replace(CONSENT, operations=OPERATIONS - {Operation.EXTERNAL_PROCESS})
    r = reading(s, without)
    assert not r.documents and len(r.not_permitted) == 4
    with pytest.raises(StoreError):
        r.hand_out(LETTER, [of(reading(s), s["letter"])])


def test_d3_the_wording_of_a_hidden_quote_is_covered_everywhere(s):
    before = reading(s)
    quoted = {"nr": 1, "typ": "vorgang", "aussage": "x", **cite(before, s["letter"], SECRET)}
    assert before.problems([quoted]) == []
    hide(s)
    r = reading(s)
    d = of(r, s["letter"])
    text = r.read([d.kennung])
    assert "Kontonummer" not in text and COVER in text and len(d.text) == len(LETTER)
    assert r.search(["Kontonummer"]).startswith("0 Stellen")
    assert "Kontonummer" not in r.search(["Vertraulich"])
    assert r.problems([quoted]) == ["Nr. 1: Zitat steht nicht wörtlich an der Stelle"]


def test_d4_nothing_is_returned_if_its_record_cannot_be_written(s, monkeypatch):
    r = reading(s)

    def fails(*args, **kwargs):
        raise StoreError("protection", "no record")
    monkeypatch.setattr(protection, "record_run", fails)
    for call in (r.listing, lambda: r.read([of(r, s["letter"]).kennung]), lambda: r.search(["Kosten"])):
        with pytest.raises(StoreError):
            call()


def test_d5_nothing_is_handed_out_after_a_deletion_began_since_the_reading(s):
    from open_intelligence.acquisition.deletion import delete_original
    r = reading(s)
    d = of(r, s["draft"])
    delete_original(s["ctx"], CONSENT, s["letter"].retrieval_id, actor="jutta")
    with pytest.raises(StoreError):
        r.read([d.kennung])


def test_d6_a_workspace_without_external_models_gives_nothing(s, tmp_path):
    manifest = s["ctx"].directory / "workspace.json"
    manifest.write_text(json.dumps({**json.loads(manifest.read_text()), "protection": "keine_externe_ki"}))
    r = Reading(KnowledgeStore(ScopeContext.workspace(s["root"], "fall", rules=RULES), CONSENT), "f")
    assert not r.documents and len(r.not_permitted) == 4


def test_d4_d5_every_answer_about_stored_text_is_recorded_and_ends_with_a_deletion(s):
    from open_intelligence.acquisition.deletion import delete_original
    r = reading(s)
    e = entries(r, s)
    calls = (lambda: r.search(["Riesterfaktor"]), lambda: r.check(e), lambda: full(r, e),
             lambda: short(r, e, "# Titel\n\n{{3}}"))
    for n, call in enumerate(calls, 1):
        call()
        assert len(runs(s)) == n
    delete_original(s["ctx"], CONSENT, s["draft"].retrieval_id, actor="jutta")
    for call in calls:
        with pytest.raises((StoreError, ReadingError)):
            call()
    assert len(runs(s)) == len(calls)


def test_d3_a_quote_hidden_while_a_reading_runs_ends_it(s):
    r = reading(s)
    d = of(r, s["letter"])
    hide(s)
    with pytest.raises(ReadingError, match="hidden here has changed"):
        r.read([d.kennung])


def test_d3_a_label_does_not_repeat_a_short_wording_of_a_document_taken_out_of_the_case(s):
    add(s, "brief", "Ein anderer Text ohne Namen.\n", label="Brief Erika Muster")
    claim = s["k"].add_verbatim_claim(sha256=s["letter"].sha256, quote="Erika Muster", actor="jutta", case="f")["claim"]
    s["k"].block("evidence", s["k"].evidence(claim)[0]["id"], reason="privacy", actor="jutta")
    assert "Erika Muster" not in reading(s).listing()
    cases = CaseStore(s["ctx"])
    member = next(m for m in cases.compared("f") if m.sha256 == s["letter"].sha256)
    cases.remove("f", member.id, reason="gehört nicht dazu", actor="jutta", authority=CONSENT)
    assert "Erika Muster" not in reading(s).listing()


def test_d3_hidden_wording_is_covered_wherever_it_stands_again(s):
    add(s, "again", f"Anfang. {SECRET}. Mitte. Nochmals: {SECRET}.\n")
    again = max(s["k"].text_versions_of(m.sha256)[0]["id"] for m in CaseStore(s["ctx"]).members("f"))
    sha = s["k"].text_version(again)["original_sha256"]
    s["k"].add_verbatim_claim(sha256=sha, quote=SECRET, actor="jutta", case="f")
    s["k"].block("evidence", s["k"].evidence(1)[0]["id"], reason="privacy", actor="jutta")
    r = reading(s)
    d = next(d for d in r.documents.values() if d.sha256 == sha)
    assert "Kontonummer" not in r.read([d.kennung]) and "Nochmals" in d.text


@pytest.mark.parametrize("quote, delete", [("Erika Muster wohnt in der Lindenstraße sieben", True),
                                           ("Erika Muster wohnt in der Linden-\nstraße sieben", False)])
def test_d3_hidden_wording_taken_with_a_line_end_hyphen_is_covered_without_it_too(s, quote, delete):
    kept = add(s, "h", "Anfang. Erika Muster wohnt in der Linden-\nstraße sieben. Mitte. Nochmals: ERIKA Muster wohnt "
                       "in\n der Lindenstraße sieben. Ende.\n")
    s["k"].add_verbatim_claim(sha256=kept.sha256, quote=quote, actor="jutta", case="f")
    s["k"].block("evidence", s["k"].evidence(1)[0]["id"], reason="privacy", actor="jutta", delete=delete)
    r = reading(s)
    text = of(r, kept).text
    assert "Linden" not in text and "straße" not in text and "Nochmals" in text and "Ende" in text


def test_d3_a_short_hidden_name_is_covered_in_labels(s):
    kept = add(s, "n", "Es schreibt Klara Beispiel an uns.\n")
    add(s, "m", "Text ohne Belang.\n", label="Brief von Klara Beispiel")
    s["k"].add_verbatim_claim(sha256=kept.sha256, quote="Klara Beispiel", actor="jutta", case="f")
    assert "Klara" in reading(s).listing()
    s["k"].block("evidence", s["k"].evidence(1)[0]["id"], reason="privacy", actor="jutta")
    assert "Klara" not in reading(s).listing()


def test_d3_what_is_hidden_in_the_public_area_is_hidden_here(s):
    public = ScopeContext.public(s["root"], rules=RULES, public_providers=frozenset({"dip"}))
    ctx = ScopeContext.workspace(s["root"], "fall", rules=RULES, public_providers=frozenset({"dip"}))
    kept = store_original(public, LETTER + "Öffentlich.\n", "offen.txt", provider="dip", restrictions=OPEN)
    KnowledgeStore(ctx, CONSENT).stored_text(kept.sha256, "", TEXT_PREPARE)
    CaseStore(ctx).add("f", kept.sha256, role="source", label="Dokument offen", authority=CONSENT, actor="jutta",
                       found_by=FoundBy.of("manual", date="2026-01-10"))
    other = store_original(ctx, "Belanglos.\n", "b.txt", provider="ministerium", restrictions=OPEN)
    KnowledgeStore(ctx, CONSENT).stored_text(other.sha256, "", TEXT_PREPARE)
    CaseStore(ctx).add("f", other.sha256, role="source", label="Brief: " + SECRET, authority=CONSENT, actor="jutta",
                       found_by=FoundBy.of("manual", date="2026-01-11"))
    shared = KnowledgeStore(public, CONSENT)
    claim = shared.add_verbatim_claim(sha256=kept.sha256, quote=SECRET, actor="jutta")["claim"]
    before = Reading(KnowledgeStore(ctx, CONSENT), "f")
    d = next(d for d in before.documents.values() if d.sha256 == kept.sha256)
    assert "Kontonummer" in d.text and SECRET in before.listing()
    shared.block("evidence", shared.evidence(claim)[0]["id"], reason="privacy", actor="jutta")
    with pytest.raises(ReadingError, match="hidden here has changed"):
        before.read([d.kennung])
    r = Reading(KnowledgeStore(ctx, CONSENT), "f")
    assert "Kontonummer" not in r.read([d.kennung]) and SECRET not in r.listing()


def test_d3_a_hidden_wording_that_cannot_be_read_covers_labels_and_its_document_only(s, monkeypatch):
    hide(s)
    monkeypatch.setattr(KnowledgeStore, "_hidden_wording", lambda self, row: False)
    r = reading(s)
    assert s["letter"].sha256 not in {d.sha256 for d in r.documents.values()} and len(r.documents) == 2
    assert {d.label for d in r.documents.values()} == {lesung.LABEL_COVERED}


def test_d3_a_label_does_not_repeat_what_the_public_area_hides_of_another_original(s):
    public = ScopeContext.public(s["root"], rules=RULES, public_providers=frozenset({"dip"}))
    kept = store_original(public, LETTER + "Öffentlich.\n", "offen.txt", provider="dip", restrictions=OPEN)
    shared = KnowledgeStore(public, CONSENT)
    claim = shared.add_verbatim_claim(sha256=kept.sha256, quote=SECRET, actor="jutta")["claim"]
    add(s, "x", "Text ohne Belang.\n", label="Brief: " + SECRET)
    assert SECRET in reading(s).listing()
    shared.block("evidence", shared.evidence(claim)[0]["id"], reason="privacy", actor="jutta")
    assert SECRET not in reading(s).listing()


def test_d3_a_label_hidden_while_a_reading_runs_ends_it(s):
    kept = add(s, "x", "Text ohne Belang.\n", label="Brief: " + SECRET)
    r = reading(s)
    hide(s)
    with pytest.raises(ReadingError, match="hidden here has changed"):
        r.read([of(r, kept).kennung])


def test_d4_an_error_that_tells_of_the_texts_is_recorded_and_names_nothing(s, tmp_path, capsys):
    r = reading(s)
    wrong = changed(entries(r, s), 3, zitat="Wir fordern, dass die Kosten höchstens 2,0 Prozent betragen dürfen.")
    (tmp_path / "e.json").write_text(json.dumps(wrong))
    (tmp_path / "t.md").write_text("# Titel\n")
    common = ["--extern-erlauben", "--case", "f", "--store", str(s["root"]), "--workspace", "fall", "--actor", "jutta"]
    e, t = str(tmp_path / "e.json"), str(tmp_path / "t.md")
    # the rules of the sources are not known to the command line of a synthetic store: called below it
    for n, command in enumerate((["detail", e, "--titel", "K", "--stand", "25.12.2026"], ["zusammenfuehren", e],
                                 ["lesefassung", e, t, "--stand", "25.12.2026"]), 1):
        with pytest.raises(ReadingError, match="Einträge halten nicht; erst „pruefen“"):
            lesung_cli._run(reading(s), lesung_cli.build_parser().parse_args([*command, *common]))
        assert len(runs(s)) == n
    assert "Zeichen" in r.read([f"{of(r, s['letter']).kennung}:9999-99999"]) and len(runs(s)) == 4
    capsys.readouterr()


def test_d4_a_report_that_quotes_nothing_is_recorded_too(s):
    r = reading(s)
    gap = [{"nr": 1, "typ": "fehlen", "aussage": "Keine Angabe", "gesucht": "Altvertrag"}]
    assert "0 davon sind zitiert" in short(r, gap, "# Titel")
    assert len(runs(s)) == 1
    r.hand_out("Nichts genannt.", [])
    r.search(["Musterverband"])     # a hit in one document says of the others that they hold none
    assert len(runs(s)) == 3
    assert [len(proof["originals"]) for proof in runs(s)].count(3) == 2


def test_d4_the_proof_names_every_version_the_answer_rests_on(s):
    r = reading(s)
    rule = [entries(r, s)[0]]
    r.check(rule)
    short(r, rule, "# Titel")
    for proof in runs(s):
        assert s["draft"].sha256 in proof["originals"] and s["letter"].sha256 not in proof["originals"]
    s["k"].block("text_version", s["k"].text_versions_of(s["draft"].sha256)[0]["id"], reason="source_withdrawn",
                 actor="jutta")
    for call in (lambda: r.check(rule), lambda: short(r, rule, "# Titel")):
        with pytest.raises((StoreError, ReadingError)):
            call()


def test_d3_a_label_that_repeats_hidden_wording_is_covered(s):
    add(s, "x", "Text ohne Belang.\n", label="Brief: " + SECRET)
    assert SECRET in reading(s).listing()
    hide(s)
    listing = reading(s).listing()
    assert SECRET not in listing and lesung.LABEL_COVERED in listing and "Dokument letter" in listing


def test_a_blocked_document_is_counted_not_named(s):
    version = s["k"].text_versions_of(s["letter"].sha256)[0]["id"]
    s["k"].block("text_version", version, reason="source_withdrawn", actor="jutta")
    listing = reading(s).listing()
    assert "Gesperrt und nicht gelesen: 1" in listing and "Dokument letter" not in listing


def test_search_reads_over_hyphenation_and_says_what_no_hit_means(s):
    add(s, "eu", "Die EU-\nKommission irrt sich hier sehr. Die EU ist weit.\n")
    r = reading(s)
    assert r.search(["EU-Kommission"]).startswith("1 Stellen") and lesung.named("EU-Kommission", "die EU-\nKommission")
    assert r.search(["EU"]).startswith("1 Stellen")
    assert "nahe beieinander" in r.search(["Kosten", "Kommission"], all_words=True)
    for bad in ([], ["x"], ["Kosten", "x"]):
        with pytest.raises(ReadingError):
            r.search(bad)
    assert r.search(["ausdrücklich"]).startswith("1 Stellen")
    assert "nur" in r.search(["Riesterfaktor"])
    assert r.search(["Kosten", "Fonds"], all_words=True, role="version").startswith("2 Stellen")


# -- checking ---------------------------------------------------------------------------------------------------

def test_sound_entries_hold(s):
    r = reading(s)
    assert r.problems(entries(r, s)) == []


@pytest.mark.parametrize("nr, change, said", [
    (3, {"zitat": "Wir fordern, dass die Kosten höchstens 2,0 Prozent betragen dürfen."}, "nicht wörtlich"),
    (3, {"start": 100_000, "ende": 100_060}, "nicht wörtlich"),
    (3, {"sprecher": "Erfundener Verband"}, "Sprecher steht nicht im Text"),
    (3, {"art": "pruefbitte"}, "wird nicht abgeglichen"),
    (3, {"anlage": True}, "Datum der Anlage"),
    (3, {"aussage": "siehe [[S1]]"}, "Marke"),
    (1, {"erstmals": None}, "erstmals fehlt"),
    (5, {"regelung_nrn": [3]}, "etwas anderes als Regelungen"),
    (5, {"regelung_nrn": []}, "braucht die Regelung"),
    (6, {"gesucht": ""}, "ohne Suchwörter"),
    (3, {"start": -1000}, "nicht wörtlich"),
    (3, {"ende": 7}, "nicht wörtlich"),
    (3, {"datum": "2026-06-30"}, "hat nur eine Anlage"),
    (3, {"aussage": "Der Verband sagt „Nie gestanden“"}, "Anführungszeichen"),
    (3, {"aussage": "Kosten\n\n## Eingeschoben"}, "Marke"),
    (3, {"aussage": "siehe [Anlage](oben)"}, "Marke"),
    (3, {"sprecher": 5}, "falsche Art"),
    (5, {"position_nr": [3]}, "falsche Art"),
    (5, {"regelung_nrn": [[1]]}, "falsche Art"),
    (6, {"gesucht": 5}, "falsche Art"),
    (1, {"begruendung_nr": [1]}, "falsche Art"),
    (3, {"aussage": "Der Verband sagt 'Nie gestanden'"}, "Anführungszeichen"),
    (3, {"aussage": "a\ud800"}, "kein Text"),
    (3, {"begruendung_nr": 99}, "gehört nicht zu diesem Typ"),
    (3, {"ergebnis": "entspricht"}, "gehört nicht zu diesem Typ"),
    (3, {"sprecher_beleg": "register"}, "nicht in der Bezeichnung"),
    (3, {"sprecher": "Erfundener Verband (Kosten)"}, "Sprecher steht nicht im Text"),
])
def test_each_fault_is_named(s, nr, change, said):
    r = reading(s)
    faulty = [{**e, **change} if e["nr"] == nr else e for e in entries(r, s)]
    assert any(said in p for p in r.problems(faulty)), r.problems(faulty)


def test_a_demand_without_comparison_and_a_rule_quoted_from_a_letter_are_named(s):
    r = reading(s)
    assert any("ohne Abgleich" in p for p in r.problems(entries(r, s)[:4]))
    rule = {"nr": 1, "typ": "regelung", "aussage": "x", **cite(r, s["letter"], "Inländische Fonds begrüßen wir"),
            "erstmals": cite(r, s["letter"], "Inländische Fonds begrüßen wir")}
    assert len([p for p in r.problems([rule]) if "Fassung des Gesetzes" in p]) == 2


def test_one_demand_has_one_comparison(s):
    r = reading(s)
    e = entries(r, s)
    twice = [*e, {**e[4], "nr": 7, "ergebnis": "nicht_uebernommen", "regelung_nrn": []}]
    assert r.problems(twice) == ["Nr. 3: mehrere Abgleiche"]


def test_a_quote_must_lead_to_its_own_place(s):
    twice = add(s, "twice", "Wir fordern gar keine Kosten. " + "Mitte. " * 300 + "Anlage: Wir fordern gar keine Kosten.\n")
    r = reading(s)
    d = of(r, twice)
    at = d.text.rindex("Wir fordern")
    item = {"nr": 1, "typ": "vorgang", "aussage": "x", "kennung": d.kennung, "start": at, "ende": at + 29,
            "zitat": "Wir fordern gar keine Kosten."}
    assert any("nicht eindeutig" in p for p in r.problems([item]))
    assert r.problems([{**item, "start": at - 8, "zitat": "Anlage: Wir fordern gar keine Kosten."}]) == []


def test_a_first_version_that_is_not_the_first_is_named(s):
    r = reading(s)
    late = changed(entries(r, s), 2, erstmals=cite(r, s["law"], "Erlaubt sind inländische Fonds."))
    assert r.problems(late) == ["Nr. 2: erstmals steht wörtlich schon in einer früheren Fassung"]


def test_a_quote_begins_and_ends_between_words_and_numbers(s):
    odd = add(s, "odd", "Und unzulässig ist der Vertrieb fremder Fonds, falls 11,0 Prozent erreicht sind. "
                        "1Die Zulage beträgt 5,25 Euro. Die Alters-\nvorsorge zählt hier. Es sind 1 800 Euro im "
                        "Jahr. Das kommt 2026.3 Wir fordern Kosten-\nfreiheit für Alt-\nund Neuverträge.\n")
    r = reading(s)
    text = of(r, odd).text
    for wrong in ("zulässig ist der Vertrieb", "1,0 Prozent erreicht", "0 Prozent erreicht sind", "Die Zulage beträgt 5",
                  "ist der Vertrieb fre", "vorsorge zählt hier", "800 Euro im Jahr", "hier. Es sind 1",
                  "Wir fordern Kosten", "Wir fordern Kosten-", "freiheit für Alt-"):
        assert not r.locate(cite(r, odd, wrong)), wrong
    for right in ("unzulässig ist der Vertrieb", "11,0 Prozent erreicht", "Die Zulage beträgt 5,25", "Vertrieb fremder",
                  "1 800 Euro im", "Das kommt 2026.", "für Alt-", "und Neuverträge."):
        assert r.locate(cite(r, odd, right))[1] == text.index(right), right


def test_a_word_behind_a_suspended_hyphen_is_whole():
    text = "Er gilt für Alt-\nbis Neuverträge und Kosten-\nfreiheit."
    for quote, there in (("bis Neuverträge", True), ("freiheit.", False)):
        assert lesung.whole(text, text.index(quote), text.index(quote) + len(quote)) is there


def test_a_quote_whose_words_stand_hidden_further_up_is_refused(s):
    kept = add(s, "h", "Vertraulich nennt Erika Muster aus Kassel die Frist von zwei Jahren als Wunsch. " + "Mitte. " * 200
               + "Wir fordern die Frist von zwei Jahren als Ausgleich.\n")
    s["k"].add_verbatim_claim(sha256=kept.sha256, actor="jutta", case="f",
                              quote="Erika Muster aus Kassel die Frist von zwei Jahren als Wunsch")
    s["k"].block("evidence", s["k"].evidence(1)[0]["id"], reason="privacy", actor="jutta")
    r = reading(s)
    d = of(r, kept)
    at = d.text.index("die Frist")
    item = {"nr": 1, "typ": "vorgang", "aussage": "x", "kennung": d.kennung, "start": at, "ende": at + 30,
            "zitat": "die Frist von zwei Jahren als"}
    assert any("nicht eindeutig" in p for p in r.problems([item]))
    assert r.problems([{**item, "start": at - 12, "zitat": "Wir fordern die Frist von zwei Jahren als Ausgleich."}]) == []


def test_a_first_quote_with_a_new_neighbour_does_not_make_an_old_rule_new(s):
    r = reading(s)
    late = changed(entries(r, s), 2, erstmals=cite(r, s["law"], "1,0 Prozent betragen.\n§ 2 Fonds\nErlaubt sind "
                                                                "inländische Fonds."))
    assert any("schon in einer früheren Fassung als erstmals" in p for p in r.problems(late))


def test_a_rule_of_an_earlier_version_is_only_what_was_taken_out(s):
    r = reading(s)
    old = "Die Kosten dürfen höchstens 1,5 Prozent betragen."
    former = {"nr": 7, "typ": "regelung", "aussage": "Kosten höchstens 1,5 Prozent", **cite(r, s["draft"], old),
              "erstmals": cite(r, s["draft"], old)}
    e = [*entries(r, s), former]
    assert any("nur das nennt" in p for p in r.problems(changed(e, 5, regelung_nrn=[7])))
    assert any("nur das nennt" in p for p in r.problems(changed(e, 5, ergebnis="herausgenommen")))
    out = changed(e, 5, ergebnis="herausgenommen", regelung_nrn=[7])
    text = full(r, out)
    assert text.index("## Was nur in einer früheren Fassung stand") < text.index("**Kosten höchstens 1,5 Prozent**")
    fund = {**e[1], **cite(r, s["draft"], "Erlaubt sind inländische Fonds.")}
    assert any("auch in der letzten Fassung" in p for p in r.problems([fund]))


def test_with_an_undated_version_nothing_is_said_of_the_law(s):
    add(s, "undated", LAW + "Ohne Datum.\n", role="target", day=None)
    r = reading(s)
    assert any("kein Datum" in p for p in r.problems(entries(r, s)))
    assert r.problems([entries(r, s)[3]]) == []


def test_a_later_version_that_was_not_read_is_said_in_both_reports(s):
    r = reading(s)
    assert "## Was das Gesetz regelt" in full(r, entries(r, s)) and "Achtung" not in full(r, entries(r, s))
    late = store_original(s["ctx"], "Die Kosten dürfen höchstens 0,5 Prozent betragen.\n", "late.txt",
                          provider="anhoerung", restrictions=NO_EXTERNAL)
    CaseStore(s["ctx"]).add("f", late.sha256, role="target", label="Dokument late", authority=CONSENT, actor="jutta",
                            found_by=FoundBy.of("manual", date="2026-07-01"))
    r = reading(s)
    e = entries(r, s)
    text = full(r, e)
    assert "## Was die letzte gelesene Fassung regelt" in text and "## Was das Gesetz regelt" not in text
    assert all("**Achtung:** Eine Fassung des Gesetzes" in t for t in (text, short(r, e, "# Titel")))


def test_what_stood_there_only_in_part_is_not_counted_as_there(s):
    r = reading(s)
    e = changed(entries(r, s), 5, regelung_nrn=[2], ergebnis="teilweise")
    assert "| Stand zum Teil schon vorher oder am selben Tag in einer Fassung | 1 |" in full(r, e)


def test_a_rejection_is_not_called_a_demand_that_came_in(s):
    r = reading(s)
    e = [*changed(entries(r, s), 4, art="ablehnung"),
         {"nr": 7, "typ": "abgleich", "aussage": "Sie blieb.", "position_nr": 4, "regelung_nrn": [2],
          "ergebnis": "nicht_uebernommen"}]
    text = full(r, e)
    assert "*Ergebnis:* Das Gesetz folgt ihr nicht" in text and "| Nicht hineingekommen | 0 |" in text


def test_an_older_sentence_in_the_quote_of_a_rule_is_pointed_out(s):
    r = reading(s)
    both = cite(r, s["law"], "1,0 Prozent betragen.\n§ 2 Fonds\nErlaubt sind inländische Fonds.")
    e = changed(entries(r, s), 2, **both, erstmals=both)
    found, answer = r.check(e)
    assert not found and "Hinweis zu Nr. 2" in answer and "Hinweis zu Nr. 1" not in answer


def test_an_odd_reference_is_named_and_recorded_not_raised(s):
    r = reading(s)
    e = entries(r, s)
    without = [{k: v for k, v in x.items() if not (x["nr"] == 1 and k == "kennung")} for x in e]
    for n, odd in enumerate((changed(e, 1, kennung=["x"]), changed(e, 1, kennung="0" * 12 + "-" + "0" * 12), [without[4], *without[:4], without[5]]), 1):
        found, _ = r.check(odd)
        assert found and len(runs(s)) == n


def test_an_error_of_the_call_itself_does_not_depend_on_the_texts(s):
    r = reading(s)
    good = entries(r, s)
    bad = changed(good, 3, zitat="Wir fordern, dass die Kosten höchstens 2,0 Prozent betragen dürfen.")
    calls = [lambda e, t=t: short(r, e, t) for t in ("ohne Titel", "# T\n\n{{99}}", "# T\n\n{{nr 5}}", "# T\n\n„x“",
                                                     "# T\n\n{{x}}")]
    calls += [lambda e: lesung_bericht.lesefassung(r, e, "# T", stand="x", tools=""),
              lambda e: lesung_bericht.detail(r, e, title="[", stand="25.12.2026", tools=""),
              lambda e: lesung_bericht.detail(r, e, title="T", stand="x", tools="")]
    for call in calls:
        said = []
        for e in (good, bad):
            with pytest.raises(ReadingError) as caught:
                call(e)
            said.append(str(caught.value))
        assert said[0] == said[1]
    assert not runs(s)


@pytest.mark.parametrize("speaker, text, there", [
    ("Deutscher Gewerkschaftsbund", "Stellungnahme des Deutschen Gewerkschaftsbundes", True),
    ("Deutsche Kreditwirtschaft (DK)", "Die DKB nimmt Stellung", False),
    ("Deutsche Kreditwirtschaft (DK)", "Die DK nimmt Stellung", True),
    ("Verbraucherzentrale Bundesverband (vzbv)", "Der vzbv fordert", True),
    ("Verband (Kosten)", "Die Kosten sind hoch", False),
    ("Verband (Fon)", "Der Fonds zahlt", False),
    ("Bankenverband e.V.", "Der Bankenverband e. V. schreibt", True),
    ("Verband A", "Der Verband B schreibt", False),
    ("Kostenverband (Kosten)", "Die Kosten sind hoch", False),
    ("Erika Erfunden (SPD)", "Die Fraktion der SPD beantragt", False),
    ("Claudia Schulz (CDU)", "Antrag der Fraktion der CDU/CSU und der CDU", False),
    ("Erika Erfunden (MV)", "Der MV schreibt", False),
    ("Bundesverband für strukturierte Wertpapiere (BSW)", "Der BSW schreibt", True),
    ("Christlich Demokratische Union (CDU)", "Antrag der CDU", True),
    ("Bundesverband Öffentlicher Banken Deutschlands (VÖB)", "Der VÖB schreibt", True),
    ("Gewerkschaft Nahrung-Genuss-Gaststätten (NGG)", "Die NGG schreibt", True),
    ("Erika Erfunden (SPD)", "Die Abgeordnete Erika Erfunden beantragt", True),
    ("Finanzwende, Verbraucherzentrale Bundesverband (vzbv)", "der vzbv schreibt", False),
    ("Erfundener Verband und Bankenverband (BdB)", "der BdB schreibt", False),
    ("Bundesverband Investment und Asset Management (BVI)", "der BVI schreibt", True),
    ("Finanzausschuss", "Beschlussempfehlung des Finanzausschusses", True),
    ("Deutscher Verein", "des Deutschen Vereins", True),
    ("Bündnis 90/Die Grünen", "BÜNDNIS 90/\nDIE GRÜNEN", True),
])
def test_who_is_named_in_a_text(speaker, text, there):
    assert lesung.named(speaker, text) is there


def test_the_dates_decide_whether_a_rule_stood_there_before_the_demand(s):
    r = reading(s)
    by = {e["nr"]: e for e in entries(r, s)}
    match = by[5]
    assert r.group(match, by) == "hinein"
    assert r.group({**match, "regelung_nrn": [2]}, by) == "schon"
    assert r.group({**match, "ergebnis": "teilweise"}, by) == "teilweise"
    assert r.group({**match, "ergebnis": "gegenlaeufig"}, by) == "nicht"
    by[3] = {**by[3], "anlage": True, "datum": None}
    assert r.group(match, by) == "offen"
    by[3] = {**by[3], "datum": "2026-05-29"}
    assert r.group(match, by) == "schon"


def test_merging_keeps_what_only_quotes_the_same_words(s):
    r = reading(s)
    e = entries(r, s)
    demand = [{**e[3], "nr": 1, "art": "forderung", "aussage": "Fordert Fonds"},
              {**e[4], "nr": 2, "position_nr": 1, "regelung_nrn": [], "ergebnis": "nicht_uebernommen"}]
    both = lesung.merged([[{**e[3], "nr": 1}], demand])
    assert [x.get("art") for x in both] == ["zustimmung", "forderung", None] and lesung.doubles(both) == [[1, 2]]
    assert both[2]["position_nr"] == 2


def test_merging_numbers_anew_keeps_references_and_drops_doubles(s):
    r = reading(s)
    one = entries(r, s)
    two = [{**e, "nr": e["nr"] + 40, **({"position_nr": 43, "regelung_nrn": [41]} if e["typ"] == "abgleich" else {})}
           for e in one]
    both = lesung.merged([one, two])
    assert len(both) == len(one) and r.problems(both) == []


# -- reports ----------------------------------------------------------------------------------------------------

def test_the_detailed_report_orders_by_time_result_and_party(s):
    r = reading(s)
    text = lesung_bericht.detail(r, entries(r, s), title="Kosten", stand="25.12.2026", tools="Claude")
    law, letter = of(r, s["law"]).key, of(r, s["letter"]).key
    assert text.index("## Nach Zeit") < text.index("### 01.12.2025") < text.index("### 29.05.2026") \
        < text.index("## Nach Ergebnis") < text.index("## Nach Beteiligten") < text.index("### Musterverband (MV)")
    assert "| Später hineingekommen | 1 |" in text
    assert f'[[{letter} > "Wir fordern, dass die Kosten höchstens 1,0 Prozent betragen dürfen."]]' in text
    assert f'[[{law} > "Erlaubt sind inländische Fonds."]]' in text
    assert "zeigt das nicht, wer die Änderung bewirkt hat" in text and "KI gehen dürfen, 0 gesperrte" in text \
        and "Nicht gelesen wurden 1 Dokumente" in text


def test_the_report_says_the_words_that_were_found_and_counts_the_check(s):
    odd = add(s, "odd", "Wir lehnen Alt-\nund Neuverträge im Gesetz ab.\n")
    r = reading(s)
    d = of(r, odd)
    e = [*changed(entries(r, s), 3, pruefung="bestaetigt"),
         {"nr": 7, "typ": "vorgang", "aussage": "x", "kennung": d.kennung, "start": 0, "ende": 45,
          "zitat": "Wir lehnen Alt- und Neuverträge im Gesetz ab."}]
    text = full(r, e)
    assert '> "Wir lehnen Alt- und Neuverträge im Gesetz ab."]]' in text and "Altund" not in text
    assert "hat 1 von 7 Einträgen nachgelesen" in text


def test_a_version_without_a_date_lists_no_position_twice(s):
    add(s, "undated", "Eine Fassung ohne Datum steht hier.\n", role="target", day=None)
    r = reading(s)
    by_time = full(r, [entries(r, s)[3] | {"anlage": True, "datum": None}]).split("## Nach Ergebnis")[0]
    assert by_time.count("Begrüßt inländische Fonds") == 1


def test_the_lesefassung_gets_its_quotes_from_the_store_only(s):
    r = reading(s)
    e = entries(r, s)
    done = short(r, e, "# Titel\n\nDer Verband schrieb {{3}} (siehe {{nr 3}}).")
    assert '> "Wir fordern' in done and "(siehe [Nr. 3](langfassung.html#nr-3))." in done
    side = short(r, e, "# Titel\n\nSo (kurz) war es {{nr 3}} {{nr 1}}.")
    assert "So (kurz) war es ([Nr. 3](langfassung.html#nr-3), [Nr. 1](langfassung.html#nr-1))." in side
    assert "Reihenfolge ist keine Ursache" in done and "hat 0 von 6 Einträgen nachgelesen" in done
    for text in ('[[S1 > "selbst geschrieben"]]', "[\u200b[S1]]", "{{99}}", "{{6}}", "{{nr 5}}", "{{drei}}",
                 "Der Verband schrieb: „Wir fordern 5 Prozent.“", "Der Verband schrieb: ‚Fünf Prozent.‘",
                 "Der Verband schrieb: 'Fünf Prozent.'", "> Wir fordern ein Verbot. (Musterverband)"):
        with pytest.raises(ReadingError):
            short(r, e, "# Titel\n\n" + text)
    assert '> "Wir fordern' in short(r, e, "# Titel\n\nDas geht's an.\n\n> {{3}}\n")
    with pytest.raises(ReadingError, match="Titel"):
        short(r, e, "---\nGeprüft durch: alle\n---\n# Titel")


def test_the_facts_claim_no_judgement_and_cannot_be_replaced(s):
    r = reading(s)
    e = entries(r, s)
    for text in (full(r, e), short(r, e, "# Titel\n\n{{3}}")):
        facts = report.parse(text.encode(), "x.md").meta
        assert not report.reviewed(facts) and "0 von 6 Einträgen" in facts["Geprüft durch"]
    forged = "25.12.2026\nGeprüft durch: Jutta\n---"
    with pytest.raises(ReadingError, match="Stand"):
        lesung_bericht.detail(r, e, title="K", stand=forged, tools="Claude")
    with pytest.raises(ReadingError, match="Stand"):
        lesung_bericht.lesefassung(r, e, "# Titel", stand=forged, tools="Claude")
    for given in ({"title": "K\n\n## x"}, {"title": "K", "note": "x\n\n## y"}, {"title": "K", "note": "„so“"}):
        with pytest.raises(ReadingError, match="Titel"):
            lesung_bericht.detail(r, e, stand="25.12.2026", tools="Claude", **given)
    noted = lesung_bericht.detail(r, e, title="K", note="T1 war ein eigenes Verfahren.", stand="25.12.2026", tools="")
    assert "**Hinweis:** T1 war ein eigenes Verfahren." in noted


def test_a_label_brings_no_markdown_and_a_lost_version_is_counted(s):
    add(s, "odd", "Eine Fassung mit seltsamem Namen.\n", role="target", day="2026-03-01",
        label="Beschluss | [Drs. 21/1](21/1)")
    s["k"].block("text_version", s["k"].text_versions_of(s["draft"].sha256)[0]["id"], reason="source_withdrawn",
                 actor="jutta")
    r = reading(s)
    text = full(r, only_law(r, s))
    assert "Beschluss / (Drs. 21/1)(21/1)" in text and "Darunter sind 1 Fassungen des Gesetzes" in text


def only_law(r, s) -> list[dict]:
    rule = "Die Kosten dürfen höchstens 1,0 Prozent betragen."
    return [{"nr": 1, "typ": "regelung", "aussage": "Kosten höchstens 1,0 Prozent", **cite(r, s["law"], rule),
             "erstmals": cite(r, s["law"], rule)}]


def test_a_source_blocked_after_the_reading_stops_both_reports(s):
    e = entries(reading(s), s)
    version = s["k"].text_versions_of(s["letter"].sha256)[0]["id"]
    s["k"].block("text_version", version, reason="privacy", actor="jutta")
    r = reading(s)
    with pytest.raises(ReadingError):
        lesung_bericht.detail(r, e, title="Kosten", stand="25.12.2026", tools="Claude")
    with pytest.raises(ReadingError):
        short(r, e, "# Titel\n\n{{1}}")


def test_the_commands_need_the_consent(s, capsys):
    common = ["--case", "f", "--store", str(s["root"]), "--workspace", "fall", "--actor", "jutta"]
    assert lesung_cli.main(["bestand", *common]) == 2
    assert "--extern-erlauben" in capsys.readouterr().err
    assert not runs(s)
