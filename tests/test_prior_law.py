"""What the law said before it was changed (ADR-083 and ADR-084, addenda of 31.12.2026): how an earlier text of a law comes
into a case, and what it never counts as. No network: the pages are short samples made up here.

L1 only pages of gesetze-im-internet.de and their copies in the Web Archive; L2 the day of a copy is that of the copy
delivered; L3 nothing the archive added is stored; L4 the approval names the law; L5 earlier law is no statement, no
version, no mark and no document of a package; L6 a file saved by hand keeps the rules for files (ADR-072); L7 a block or a
reservation holds for every form of an address; L8 no word of a
document stands in the case or in what the commands print."""

import pytest

from open_intelligence.acquisition import web_address
from open_intelligence.acquisition.deletion import delete_original
from open_intelligence.acquisition.imports import QUOTABLE, import_original
from open_intelligence.cases import addresses as fetching, cli as case_cli, prior_law, versions
from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.cli_common import OK, USAGE, context
from open_intelligence.data import addresses
from open_intelligence.knowledge import marks
from open_intelligence.knowledge.store import KnowledgeStore
from open_intelligence.redaktion.app import Config, create_app
from test_addresses import (AUTHORITY, CLAUDE_API, HTML, Site, allowed_outside, ctx, documents, fetch as fetch_plain, root,  # noqa: F401
                            world)
from test_lesung import CONSENT
from test_redaktion import TOKEN, client

PAGE = "https://www.gesetze-im-internet.de/mustg/__5.html"
COPY = f"https://web.archive.org/web/20261114045417/{PAGE}"
RAW = f"https://web.archive.org/web/20261114045417id_/{PAGE}"
LAW = "MustG § 5"
OLD = "Die Kosten dürfen höchstens zwei Prozent betragen."
NEW = "Die Kosten dürfen höchstens ein Prozent betragen."


def page(words=OLD, extra="", stand="") -> bytes:
    return (f"<html><head><title>§ 5 MustG - Einzelnorm</title></head><body><h1>Mustergesetz</h1>{stand}<p>(1) {words}</p>"
            f"<p>(2) {'Das gilt für jeden Vertrag. ' * 12}</p>{extra}</body></html>").encode()


def fetch(ctx, site, *lines, approval=None):
    order = fetching.order("deckel", lines or [f"{COPY} | {LAW}"], role="recht")
    return fetching.collect(ctx, context(ctx.root, None), KnowledgeStore(ctx, AUTHORITY), order,
                            approval=approval or order.approval(ctx.scope), actor="jutta", transport=site, sleep=lambda s: None)


def members(ctx):
    return CaseStore(ctx).members("deckel")


# -- the addresses ---------------------------------------------------------------------------------------------------

def test_a_copy_of_the_archive_is_asked_for_unchanged_and_shown_as_a_reader_opens_it():
    found = prior_law.page_of(COPY)
    assert (found.asked, found.link, found.original, found.day) == (RAW, COPY, PAGE, "2026-11-14")
    assert prior_law.page_of(RAW) == found
    live = prior_law.page_of(PAGE)
    assert (live.asked, live.link, live.day) == (PAGE, PAGE, "")


@pytest.mark.parametrize("url", [
    "https://www.zeitung.de/mustg/__5.html", "https://web.archive.org/web/20261114045417/https://www.zeitung.de/x",
    f"https://web.archive.org/web/20261399045417/{PAGE}", f"https://web.archive.org/web/2026/{PAGE}",
    f"https://web.archive.org/web/*/{PAGE}", f"https://archive.example/web/20261114045417/{PAGE}",
    "https://www.gesetze-im-internet.de.example.org/mustg/__5.html", "", None])
def test_l1_no_other_address_counts(url):
    assert prior_law.page_of(url) is None


@pytest.mark.parametrize("line", [f"https://www.zeitung.de/a | {LAW}", COPY, f"{COPY} |  ", f"{COPY} | a [[S1]]",
                                  f"{COPY} | {'x' * 200}"])
def test_l1_a_line_needs_such_an_address_and_the_law(line):
    with pytest.raises(fetching.OrderError):
        fetching.order("deckel", [line], role="recht")
    with pytest.raises(fetching.OrderError, match="zwei verschiedenen"):
        fetching.order("deckel", [f"{COPY} | {LAW}", f"{RAW} | BGB § 1"], role="recht")


def test_l4_the_approval_names_the_law_and_other_approvals_stay_as_they_were(ctx):
    order = fetching.order("deckel", [f"{COPY} | {LAW}"], role="recht")
    assert order.urls == (RAW,) and order.role == "hint"
    codes = {order.approval(ctx.scope), fetching.order("deckel", [f"{COPY} | MustG § 6"], role="recht").approval(ctx.scope),
             fetching.order("deckel", [RAW], role="hint").approval(ctx.scope)}
    assert len(codes) == 3
    assert fetching.Order("f", ("https://example.org/a",)).approval("private:x") == "38c43e669e0d"      # as before earlier law existed
    site = Site().put(RAW, page())
    with pytest.raises(fetching.OrderError):
        fetch(ctx, site, approval=fetching.order("deckel", [RAW], role="hint").approval(ctx.scope))
    assert site.asked == []


# -- fetching ----------------------------------------------------------------------------------------------------------

def test_a_copy_comes_into_the_case_with_its_day_and_without_a_date(ctx):
    [result] = fetch(ctx, Site().put(RAW, page()))
    assert result.ok, result.problem
    [member] = members(ctx)
    assert member.role == "hint" and member.status == "confirmed" and member.link == COPY and member.found_by.date is None
    assert {k: member.recht[k] for k in ("gesetz", "archiv")} == {"gesetz": LAW, "archiv": "2026-11-14"}
    assert member.label == "MustG § 5, archivierte Fassung vom 14.11.2026"
    assert allowed_outside(ctx, member.sha256)


def test_todays_page_says_when_it_was_fetched(ctx):
    [result] = fetch(ctx, Site().put(PAGE, page()), f"{PAGE} | {LAW}")
    [member] = members(ctx)
    assert result.ok and member.recht["archiv"] == "" and "Fassung abgerufen am " in member.label


CHANGE = "zuletzt geändert durch Art. 1 G v. 21.12.2026 I Nr. 410"
ANEW = "Neugefasst durch Bek. v. 2.1.2002 I 42, 2909; 2003, 738;"


@pytest.mark.parametrize("text, state", [
    (f"Stand:\n\n{CHANGE}\n\nErsetzt V 720-17-1", CHANGE), (f"Stand:\n\n{ANEW}\n\n{CHANGE}\n\nNäheres", f"{ANEW} {CHANGE}"),
    (f"Stand: {ANEW}\n{CHANGE}\n", f"{ANEW} {CHANGE}"),
    ("Stand: Neugefasst durch Bek. v. 2.1.2002 I 42,\n2909; 2003, 738;\nzuletzt geändert durch Art. 1 G v. 21.12.2026 I\nNr. 410\nFußnote", f"{ANEW} {CHANGE}"),
    (f"Stand:\n\n{ANEW}\n\nErsetzt V 720-17-1", ""), (f"Stand:\n\n{CHANGE}\n12", ""), (f"Stand: {CHANGE}, 411", ""),
    ("Stand: zuletzt geändert durch Art. 1 G v. 21.12.2026 I\n\nFußnote", ""), ("Stand: Vermerk zur Akte 4711\n", ""),
    (f"Stand: {CHANGE}".replace("Art. 1", "[[S1]]"), ""), (f"Stand: {CHANGE}".replace("Art. 1", "█"), "")])
def test_the_state_of_a_law_is_read_whole_or_not_at_all(text, state):
    assert prior_law.state_in(text) == state


@pytest.mark.parametrize("line", ["Vertraulicher Vermerk von Erika Muster zur Akte 4711", f"{ANEW}<br>{CHANGE}"])
def test_l8_no_words_of_the_document_stand_in_the_case_or_in_what_the_commands_print(ctx, line, capsys, tmp_path, monkeypatch):
    common = ["--store", str(ctx.root), "--workspace", "fall", "--actor", "jutta"]
    monkeypatch.setattr(fetching, "TRANSPORT", Site().put(RAW, page(stand=f"<p>Stand:</p><p>{line}</p>"),
                                                          headers={**HTML, "tdm-reservation": "1"}))
    monkeypatch.setattr(fetching, "SLEEP", lambda s: None)
    code = fetching.order("deckel", [f"{COPY} | {LAW}"], role="recht").approval(ctx.scope)
    assert fetching.main(["holen", "deckel", f"{COPY} | {LAW}", "--rolle", "recht", "--freigabe", code, *common]) == OK
    file = tmp_path / "seite.html"
    file.write_bytes(page(NEW, stand=f"<p>Stand:</p><p>{line}</p>"))
    assert fetching.main(["datei", "deckel", str(file), "--adresse", PAGE, "--gesetz", LAW, "--ohne-claude", *common]) == OK
    assert fetching.main(["liste", "deckel", *common]) == OK
    said, kept = capsys.readouterr().out, str(members(ctx)) + str(CaseStore(ctx).searches("deckel"))
    assert len(members(ctx)) == 2 and "Claude darf diesen Text nicht lesen" in said and "schließt KI aus" in said
    for text in (said, kept):
        assert "Vermerk" not in text and "geändert durch" not in text and "Neugefasst" not in text


def test_l2_the_day_is_that_of_the_copy_the_archive_delivered(ctx):
    other = RAW.replace("20261114045417", "20261201000000")
    site = Site().put(RAW, status=302, headers={"location": other}).put(other, page())
    [result] = fetch(ctx, site)
    [member] = members(ctx)
    assert result.ok and member.recht["archiv"] == "2026-12-01" and "20261201000000/" in member.link
    assert any("andere Kopie" in note and "2026-12-01" in note for note in result.notes)


@pytest.mark.parametrize("target", [PAGE, RAW.replace("__5", "__6")])
def test_l2_another_page_than_the_one_asked_for_is_not_stored(ctx, target):
    [result] = fetch(ctx, Site().put(RAW, status=302, headers={"location": target}).put(target, page(NEW)))
    assert not result.ok and "andere Seite" in result.problem
    assert members(ctx) == [] and documents(ctx) == documents(context(ctx.root, None)) == []


ADDED = ['<div id="wm-ipp">Wayback Machine</div>', "<!-- BEGIN WAYBACK TOOLBAR INSERT -->",
         '<script src="https://web-static.archive.org/_static/js/wombat.js?v=1"></script>',
         "<!-- FILE ARCHIVED ON 04:54:17 Nov 14, 2026 -->"]


@pytest.mark.parametrize("extra", ADDED)
def test_l3_a_page_the_archive_added_something_to_is_not_stored(ctx, extra):
    [result] = fetch(ctx, Site().put(RAW, page(extra=extra)))
    assert not result.ok and result.problem and members(ctx) == [] and documents(context(ctx.root, None)) == []


@pytest.mark.parametrize("where", ["https://web.archive.org/robots.txt", RAW, "https://web.archive.org/.well-known/tdmrep.json"])
def test_a_request_for_a_pause_is_said_and_the_host_is_not_asked_again(ctx, where):
    second = RAW.replace("__5", "__6")
    site = Site().put(RAW, page()).put(second, page()).put(where, status=429)
    results = fetch(ctx, site, f"{COPY} | {LAW}", f"{second} | MustG § 6")
    assert all(web_address.PAUSED in r.problem for r in results) and second not in site.urls
    assert members(ctx) == []


def test_l5_a_document_that_counts_as_something_else_in_the_case_does_not_become_earlier_law(ctx):
    order = fetching.order("deckel", [RAW], role="source")
    fetching.collect(ctx, context(ctx.root, None), KnowledgeStore(ctx, AUTHORITY), order, approval=order.approval(ctx.scope),
                     actor="jutta", transport=Site().put(RAW, page()), sleep=lambda s: None)
    [result] = fetch(ctx, Site().put(RAW, page()))
    assert "schon in anderer Rolle" in result.problem and [m.role for m in members(ctx)] == ["source"]


def block_text(ctx, sha256):
    k = KnowledgeStore(ctx, AUTHORITY)
    k.block("text_version", k.text_versions_of(sha256)[0]["id"], reason="privacy", actor="jutta")


def test_l5_a_blocked_statement_is_said_to_be_blocked_and_not_that_it_is_in_the_case(ctx):
    order = fetching.order("deckel", [RAW], role="source")
    fetching.collect(ctx, context(ctx.root, None), KnowledgeStore(ctx, AUTHORITY), order, approval=order.approval(ctx.scope),
                     actor="jutta", transport=Site().put(RAW, page()), sleep=lambda s: None)
    block_text(ctx, members(ctx)[0].sha256)
    [result] = fetch(ctx, Site().put(RAW, page()))
    assert result.problem == fetching.NOT_READABLE and [m.role for m in members(ctx)] == ["source"]


def test_l5_no_words_in_a_package_but_a_block_of_the_earlier_law_holds_it_back(ctx, tmp_path, capsys):
    passage = "Die Kosten des Vertrags dürfen im ersten Jahr und in jedem folgenden Jahr höchstens zwei Prozent betragen."
    for role, url in (("source", "https://example.org/brief"), ("target", "https://example.org/entwurf")):
        order = fetching.order("deckel", [url], role=role)
        fetching.collect(ctx, context(ctx.root, None), KnowledgeStore(ctx, AUTHORITY), order, approval=order.approval(ctx.scope),
                         actor="jutta", transport=Site().put(url, page(passage, extra=f"<p>{role}</p>")), sleep=lambda s: None)
    [result] = fetch(ctx, Site().put(RAW, page("Ein Satz nur aus dem alten Gesetz.")))

    def package(name):
        return case_cli.main(["package", "deckel", "--out", str(tmp_path / name), "--recipient", "Muster", "--purpose", "Test",
                              "--no-pdf", "--actor", "jutta", "--store", str(ctx.root), "--workspace", "fall"])
    assert package("eins") == OK, capsys.readouterr().err
    assert not any(b"nur aus dem alten Gesetz" in p.read_bytes() for p in (tmp_path / "eins").rglob("*") if p.is_file())
    block_text(ctx, result.sha256)
    assert package("zwei") != OK and not (tmp_path / "zwei").exists()
    [old] = [m for m in members(ctx) if m.recht]
    CaseStore(ctx).remove("deckel", old.id, reason="Versuch", actor="jutta", authority=AUTHORITY)
    assert package("drei") == OK


def test_what_is_in_the_case_already_is_named_as_it_stands_there(ctx):
    fetch(ctx, Site().put(PAGE, page()), f"{PAGE} | {LAW}")
    [old] = members(ctx)
    [result] = fetch(ctx, Site().put(RAW, page()), f"{COPY} | MustG § 6")
    said = "\n".join(result.notes)
    assert result.ok and members(ctx) == [old] and f"war schon im Fall als bisheriges Recht: {old.label}" in said
    assert "zuerst aus dem Fall" in said and "§ 6" not in said and "14.11.2026" not in said


# -- what it does not count as -----------------------------------------------------------------------------------------

def test_l5_earlier_law_is_no_statement_no_version_and_has_no_newer_version(ctx):
    fetch(ctx, Site().put(PAGE, page()), f"{PAGE} | {LAW}")
    cases, [old] = CaseStore(ctx), members(ctx)
    order = fetching.order("deckel", [PAGE], role="hint")
    fetching.collect(ctx, context(ctx.root, None), KnowledgeStore(ctx, AUTHORITY), order, approval=order.approval(ctx.scope),
                     actor="jutta", transport=Site().put(PAGE, page(NEW)), sleep=lambda s: None)
    assert marks.documents(ctx, "deckel") == {} and cases.compared("deckel") == []
    released = cases.order("deckel", workspace=None, need=())
    assert old.sha256 not in str(released)
    shown = cases.members_shown("deckel", authority=AUTHORITY)
    assert len(shown) == 2 and versions.newer_shown(cases, shown, authority=AUTHORITY) == {}
    docs = prior_law.documents(ctx, "deckel")
    assert [(key, d["sha256"]) for key, d in docs.items()] == [("R1", old.sha256)]


def test_l5_what_is_a_document_of_the_case_too_counts_as_that_only(ctx):
    fetch(ctx, Site().put(RAW, page()))
    [old] = members(ctx)
    CaseStore(ctx).add("deckel", old.sha256, role="source", label="Dasselbe", authority=AUTHORITY, actor="jutta",
                       found_by=FoundBy.of("manual"))
    assert set(marks.documents(ctx, "deckel")) == {"S1"} and prior_law.documents(ctx, "deckel") == {}


def test_only_a_confirmed_member_counts(ctx):
    fetch(ctx, Site().put(RAW, page()))
    [old] = members(ctx)
    assert list(prior_law.offered(ctx, "deckel", authority=AUTHORITY)) == ["R1"]
    CaseStore(ctx).review("deckel", [old.id], "rejected", actor="jutta")
    assert prior_law.documents(ctx, "deckel") == {}


# -- a file saved by hand ------------------------------------------------------------------------------------------------

def take(ctx, content, **more):
    return fetching.take_file(ctx, KnowledgeStore(ctx, AUTHORITY), "deckel", content, "seite.html",
                              **{"address": COPY, "law": LAW, "allow_external": False, "actor": "jutta", **more})


def test_l6_a_file_saved_by_hand_stays_private_and_closed_to_claude_without_a_yes(ctx):
    result = take(ctx, page())
    [member] = members(ctx)
    assert result.ok and member.recht["von_hand"] is True and "von Hand gespeichert" in member.label
    assert not allowed_outside(ctx, member.sha256, "https://api.anthropic.com/v1")
    assert fetching.STAYS_CLOSED in "".join(result.notes)
    assert not context(ctx.root, None).originals().exists()


def test_l6_with_a_yes_claude_may_read_it_and_the_quote_names_no_day_nobody_checked(ctx):
    take(ctx, page(), allow_external=True)
    [member] = members(ctx)
    assert allowed_outside(ctx, member.sha256, "https://api.anthropic.com/v1")
    k = KnowledgeStore(ctx, AUTHORITY)
    made = k.add_verbatim_claim(sha256=member.sha256, quote=OLD, actor="jutta")["claim"]
    assert "Fassung" not in k.claim(made)["text"]


def test_l6_a_yes_given_later_does_not_open_the_file_but_another_file_of_the_page_does(ctx):
    take(ctx, page())
    again = take(ctx, page(), allow_external=True)
    assert fetching.STAYS_CLOSED in "".join(again.notes)
    assert not allowed_outside(ctx, again.sha256, "https://api.anthropic.com/v1")
    assert delete_original(ctx, CONSENT, again.retrieval_id, actor="jutta").complete
    assert not take(ctx, page(), allow_external=True).ok        # nor does a deletion
    other = take(ctx, page(extra="<p>noch einmal gespeichert</p>"), allow_external=True)
    assert other.ok and allowed_outside(ctx, other.sha256, "https://api.anthropic.com/v1") and "Claude" not in "".join(other.notes)


def test_l6_a_file_the_store_has_keeps_its_rules(ctx):
    fetch(ctx, Site().put(RAW, page()))
    cases, [old] = CaseStore(ctx), members(ctx)
    cases.remove("deckel", old.id, reason="Versuch", actor="jutta", authority=AUTHORITY)
    result = take(ctx, page())
    assert result.ok and allowed_outside(ctx, old.sha256)       # a second, stricter copy would have closed it
    k = KnowledgeStore(ctx, AUTHORITY)
    made = k.add_verbatim_claim(sha256=old.sha256, quote=OLD, actor="jutta")["claim"]
    assert "Fassung" not in k.claim(made)["text"]               # the day is what a person stated of the file


@pytest.mark.parametrize("change", [{"address": "https://www.zeitung.de/a"}, {"law": " "}])
def test_l6_a_file_needs_its_address_and_law(ctx, change):
    with pytest.raises(fetching.OrderError):
        take(ctx, page(), **change)
    with pytest.raises(fetching.OrderError, match="id_"):
        take(ctx, page(extra=ADDED[2]))
    assert members(ctx) == []


def test_the_command_shows_the_law_and_takes_a_file(ctx, tmp_path, capsys):
    common = ["--store", str(ctx.root), "--workspace", "fall", "--actor", "jutta"]
    assert fetching.main(["holen", "deckel", f"{COPY} | {LAW}", "--rolle", "recht", *common]) == OK
    out = capsys.readouterr().out
    assert RAW in out and f"bisheriges Recht: {LAW}" in out and "Noch wurde nichts geholt" in out
    file = tmp_path / "seite.html"
    file.write_bytes(page())
    given = ["datei", "deckel", str(file), "--adresse", COPY, "--gesetz", LAW, *common]
    assert fetching.main(given) == USAGE and members(ctx) == [] and "--ohne-claude" in capsys.readouterr().err
    given.append("--ohne-claude")
    assert fetching.main(given) == OK and members(ctx)[0].recht["gesetz"] == LAW
    file.write_bytes(b"")
    assert fetching.main(given) == USAGE and "leer" in capsys.readouterr().err


CLAUDE_READS_ON = "Claude darf diesen Text weiter lesen"


@pytest.mark.parametrize("before", ["fetched", "by hand"])
def test_l6_a_no_that_has_no_effect_is_said(ctx, before, tmp_path, capsys):
    if before == "fetched":
        fetch(ctx, Site().put(RAW, page()))
    else:
        assert CLAUDE_READS_ON not in "".join(take(ctx, page(), allow_external=True).notes)
    file = tmp_path / "seite.html"
    file.write_bytes(page())
    assert fetching.main(["datei", "deckel", str(file), "--adresse", COPY, "--gesetz", LAW, "--ohne-claude", "--store", str(ctx.root),
                          "--workspace", "fall", "--actor", "jutta"]) == OK
    said = capsys.readouterr().out
    assert CLAUDE_READS_ON in said and "--ohne-claude hat nicht gewirkt" in said
    assert allowed_outside(ctx, members(ctx)[0].sha256, CLAUDE_API)         # the earlier decision stands
    assert CLAUDE_READS_ON not in "".join(take(ctx, page(), allow_external=True).notes)


def test_l6_a_no_that_holds_is_not_called_without_effect(ctx):
    for _ in range(2):
        assert CLAUDE_READS_ON not in "".join(take(ctx, page()).notes)


def test_a_blocked_file_is_refused_in_german_and_nothing_is_recorded(ctx, tmp_path, capsys):
    take(ctx, page(), allow_external=True)
    [old] = members(ctx)
    block_text(ctx, old.sha256)
    cases = CaseStore(ctx)
    asked = cases.searches("deckel")
    file = tmp_path / "seite.html"
    file.write_bytes(page())
    assert fetching.main(["datei", "deckel", str(file), "--adresse", COPY, "--gesetz", LAW, "--ohne-claude", "--store", str(ctx.root),
                          "--workspace", "fall", "--actor", "jutta"]) == USAGE
    said = capsys.readouterr()
    assert said.err.strip() == fetching.NOT_READABLE and said.out == "" and cases.searches("deckel") == asked


def test_a_file_deleted_before_is_said_to_be_stored_again(ctx):
    first = take(ctx, page())
    assert delete_original(ctx, CONSENT, first.retrieval_id, actor="jutta").complete
    again = take(ctx, page())
    assert not again.ok and again.problem == f"{fetching.NOT_READABLE}. {fetching.STORED_AGAIN}"
    assert [r.sha256 for r in ctx.originals().list(authority=AUTHORITY, sha256=first.sha256)] == [first.sha256]


# -- the addresses in the rest of the program ----------------------------------------------------------------------------

def test_l7_both_forms_of_a_copy_are_one_address(ctx):
    assert addresses.same_key(RAW) == addresses.same_key(COPY) != addresses.same_key(PAGE)
    assert addresses.same_key("https://example.org/20261114045417id_/x") != addresses.same_key("https://example.org/20261114045417/x")
    assert set(addresses.spellings(COPY)) >= {RAW, COPY} and set(addresses.spellings(RAW)) >= {RAW, COPY}
    fetch(ctx, Site().put(RAW, page()))
    found = addresses.stored_under(ctx, [COPY], authority=AUTHORITY)
    assert [sha for sha, *_ in found[COPY]] == [members(ctx)[0].sha256]


@pytest.mark.parametrize("found, stored", [(RAW, COPY), (COPY, RAW)])
def test_l7_a_reservation_found_under_one_form_holds_for_the_other(ctx, found, stored):
    private = {"private": True}
    fetch_plain(ctx, Site().put(stored, page()), stored, **private)
    [member] = members(ctx)
    assert allowed_outside(ctx, member.sha256)
    fetch_plain(ctx, Site().put(found, page(NEW), headers={**HTML, "tdm-reservation": "1"}), found, **private)
    assert not allowed_outside(ctx, member.sha256)


NO_AI = {**HTML, "tdm-reservation": "1"}
ONLY_CLAUDE = b"User-agent: GPTBot\nDisallow: /\n\nUser-agent: ClaudeBot\nAllow: /\n"


@pytest.mark.parametrize("first", ["page", "copy"])
def test_l7_a_reservation_of_the_page_holds_for_its_copy_in_the_archive(ctx, first):
    reserved = lambda: fetch(ctx, Site().put(PAGE, page(NEW), headers=NO_AI), f"{PAGE} | {LAW}")  # noqa: E731
    if first == "page":
        reserved()
    [copy] = fetch(ctx, Site().put(RAW, page()))
    if first == "copy":
        assert allowed_outside(ctx, copy.sha256, CLAUDE_API)
        reserved()
    assert copy.ok and not allowed_outside(ctx, copy.sha256, CLAUDE_API)
    assert ("das gilt weiter" in "".join(copy.notes)) == (first == "page")
    assert not set(addresses.spellings(RAW)) & set(addresses.reserving(PAGE))    # and not the other way round
    other = "https://web.archive.org/web/20261114045417id_/https://www.gesetze-im-internet.de/mustg/__6.html"
    [free] = fetch(ctx, Site().put(other, page("Ein anderer Paragraf.")), f"{other} | MustG § 6")
    assert allowed_outside(ctx, free.sha256, CLAUDE_API)


def test_l7_a_page_open_to_claude_only_makes_its_copy_so(ctx):
    fetch(ctx, Site().put(PAGE, page(NEW)).put("https://www.gesetze-im-internet.de/robots.txt", ONLY_CLAUDE), f"{PAGE} | {LAW}")
    [copy] = fetch(ctx, Site().put(RAW, page()))
    assert allowed_outside(ctx, copy.sha256, CLAUDE_API) and not allowed_outside(ctx, copy.sha256)


@pytest.mark.parametrize("first", ["page", "copy"])
def test_l7_a_reservation_found_in_private_protects_the_public_copy_in_every_workspace(ctx, first):
    reserved = lambda: fetch_plain(ctx, Site().put(PAGE, page(NEW), headers=NO_AI), PAGE, private=True)  # noqa: E731
    if first == "page":
        reserved()
    [copy] = fetch(ctx, Site().put(RAW, page()))
    if first == "copy":
        reserved()
    assert not allowed_outside(world(ctx.root, name="zweiter"), copy.sha256, CLAUDE_API)


def test_l7_a_file_saved_by_hand_follows_the_reservation_of_its_page(ctx):
    fetch(ctx, Site().put(PAGE, page(NEW), headers=NO_AI), f"{PAGE} | {LAW}")
    result = take(ctx, page(), allow_external=True)
    assert result.ok and not allowed_outside(ctx, result.sha256, CLAUDE_API) and "Claude darf diesen Text nicht lesen" in result.notes


@pytest.mark.parametrize("found, other", [("https://bücher.de/x", "https://bücher.de/x"),
                                         (PAGE, PAGE.replace("www.", "")), (PAGE.replace("www.", ""), PAGE)])
def test_l7_a_reservation_holds_for_a_copy_that_writes_the_name_of_the_site_in_another_way(ctx, found, other):
    fetch_plain(ctx, Site().put(addresses.address_key(found), page(NEW), headers=NO_AI), found)
    copy = f"https://web.archive.org/web/20261114045417id_/{other}"
    [result] = fetch_plain(ctx, Site().put(addresses.address_key(copy), page()), copy)
    assert result.ok and not allowed_outside(ctx, result.sha256, CLAUDE_API)


def test_l7_a_copy_taken_earlier_in_the_same_list_is_protected_in_every_workspace(ctx):
    """The public area is read for the first address; the copy the second one brings must be remembered with its page."""
    gone, binary = "https://www.gesetze-im-internet.de/mustg/__9.html", {**NO_AI, "Content-Type": "application/zip"}
    site = Site().put(gone, b"", status=404, headers=NO_AI).put(RAW, page()).put(PAGE, b"PK\x03\x04" + b"\x00" * 400, headers=binary)
    first, copy, last = fetch_plain(ctx, site, gone, RAW, PAGE)
    assert first.reserved and copy.ok and last.reserved and not last.ok
    assert not allowed_outside(world(ctx.root, name="zweiter"), copy.sha256, CLAUDE_API)


def without_address(ctx, allow_external=True):
    return import_original(ctx, AUTHORITY, content=page(), name="seite.html", public_url=None, allow_external=allow_external,
                           formats=QUOTABLE).retrieval


@pytest.mark.parametrize("allow_external", [True, False])
@pytest.mark.parametrize("only_claude", [True, False])
def test_l7_a_file_the_store_has_without_the_address_is_refused_if_its_page_shuts_out_ai(ctx, allow_external, only_claude):
    kept = without_address(ctx)
    site = Site().put(PAGE, page(NEW), headers=HTML if only_claude else NO_AI)
    if only_claude:
        site.put("https://www.gesetze-im-internet.de/robots.txt", ONLY_CLAUDE)
    fetch_plain(ctx, site, PAGE)
    before, asked = members(ctx), CaseStore(ctx).searches("deckel")
    with pytest.raises(fetching.OrderError) as refused:
        take(ctx, page(), allow_external=allow_external)
    assert str(refused.value) == fetching.RESERVED_ELSEWHERE
    assert allowed_outside(ctx, kept.sha256)                    # why it is refused: the reservation does not reach this file
    assert members(ctx) == before and CaseStore(ctx).searches("deckel") == asked
    other = take(ctx, page(extra="<p>noch einmal gespeichert</p>"), allow_external=True)       # the way the message names
    assert other.ok and not allowed_outside(ctx, other.sha256) and allowed_outside(ctx, other.sha256, CLAUDE_API) == only_claude


@pytest.mark.parametrize("found, stated", [(PAGE, PAGE.replace("www.", "")), (PAGE.replace("www.", ""), PAGE)])
def test_l7_the_page_itself_is_one_with_and_without_www(ctx, found, stated):
    without_address(ctx)
    fetch_plain(ctx, Site().put(found, page(NEW), headers=NO_AI), found)
    with pytest.raises(fetching.OrderError, match="Vorbehalt gegen KI"):
        take(ctx, page(), address=stated, allow_external=True)
    new = take(ctx, page(extra="<p>noch einmal gespeichert</p>"), address=stated, allow_external=True)
    assert new.ok and not allowed_outside(ctx, new.sha256, CLAUDE_API)


def test_l7_a_file_open_to_claude_only_is_refused_if_the_page_shuts_out_claude_too(ctx):
    """Its own address has a reservation, but the weaker one: that does not stand in for the full one of the stated page."""
    other = PAGE.replace("__5", "__7")
    fetch_plain(ctx, Site().put(other, page()).put("https://www.gesetze-im-internet.de/robots.txt", ONLY_CLAUDE), other)
    kept = next(m for m in members(ctx))
    CaseStore(ctx).remove("deckel", kept.id, reason="Versuch", actor="jutta", authority=AUTHORITY)
    fetch_plain(ctx, Site().put(PAGE, page(NEW), headers=NO_AI), PAGE)
    assert allowed_outside(ctx, kept.sha256, CLAUDE_API) and not allowed_outside(ctx, kept.sha256)
    with pytest.raises(fetching.OrderError) as refused:
        take(ctx, page(), address=PAGE, allow_external=True)
    assert str(refused.value) == fetching.RESERVED_ELSEWHERE


def test_l7_a_file_already_in_the_case_is_not_said_to_stay_out(ctx):
    without_address(ctx)
    assert take(ctx, page(), allow_external=True).ok
    fetch_plain(ctx, Site().put(PAGE, page(NEW), headers=NO_AI), PAGE)
    before = members(ctx)
    with pytest.raises(fetching.OrderError) as refused:
        take(ctx, page(), allow_external=True)
    assert str(refused.value) == fetching.RESERVED_SINCE and members(ctx) == before


def test_l7_a_file_the_store_has_is_taken_where_no_reservation_is_passed_over(ctx):
    without_address(ctx)
    assert take(ctx, page(), allow_external=True).ok            # none is stored for its page


def test_l7_a_file_closed_to_claude_or_reserved_itself_is_taken_in_spite_of_the_reservation(ctx):
    fetch_plain(ctx, Site().put(PAGE, page(NEW)).put("https://www.gesetze-im-internet.de/robots.txt", ONLY_CLAUDE), PAGE)
    [copy] = fetch_plain(ctx, Site().put(RAW, page()), RAW)     # its own address carries the reservation
    CaseStore(ctx).remove("deckel", next(m.id for m in members(ctx) if m.sha256 == copy.sha256), reason="Versuch", actor="jutta",
                          authority=AUTHORITY)
    assert take(ctx, page(), allow_external=True).ok and not allowed_outside(ctx, copy.sha256)
    fetch_plain(ctx, Site().put(PAGE, page(NEW), headers=NO_AI), PAGE)
    second = world(ctx.root, name="zweiter")
    without_address(second, allow_external=False)
    assert take(second, page()).ok and not allowed_outside(second, copy.sha256, CLAUDE_API)


@pytest.mark.parametrize("copy, original", [
    (RAW, PAGE), (COPY, PAGE), ("https://web.archive.org/web/2026if_/http://a.de/x?id=7", "https://a.de/x?id=7"),
    ("https://web.archive.org/web/20261114045417/a.de/x", "https://a.de/x"),
    ("https://web.archive.org/web/2026/https://web.archive.org/web/2025id_/https://a.de/x", "https://a.de/x"),
    ("https://web.archive.org/web/2026id_/https://bücher.de/x", "https://bücher.de/x"),
    ("https://web.archive.org/web/2026id_/https://b%C3%BCcher.de?id=7", "https://bücher.de/?id=7"),
    ("https://web.archive.org/web/2026id_/https://gesetze-im-internet.de/mustg/__5.html", PAGE),
    (RAW, PAGE.replace("www.", "")),
    ("https://web.archive.org/web/2026id_/https://a.de/x%2Fy", "https://a.de/x%2Fy"),       # only the name of the site is decoded
    ("https://web.archive.org/web/2026id_/https://a.de?u=a%26b", "https://a.de/?u=a%26b"),
    (PAGE, PAGE.replace("www.", "")), (PAGE.replace("www.", ""), PAGE),
    ("https://a.de/x", None), ("https://www.a.de/x", None), ("https://a.de/web/2026/https://b.de/x", None)])
def test_l7_the_page_a_copy_was_taken_of(copy, original):
    assert (addresses.address_key(original) in addresses.reserving(copy)) if original else addresses.reserving(copy) == addresses.spellings(copy)
    assert set(addresses.spellings(copy)) <= set(addresses.reserving(copy))


def test_a_quote_names_which_text_of_the_law_it_is_from(ctx):
    fetch(ctx, Site().put(RAW, page()))
    k = KnowledgeStore(ctx, AUTHORITY)
    made = k.add_verbatim_claim(sha256=members(ctx)[0].sha256, quote=OLD, actor="jutta")["claim"]
    assert "(archivierte Fassung vom 14.11.2026)" in k.claim(made)["text"]


def test_the_pages_call_it_earlier_law(ctx):
    [result] = fetch(ctx, Site().put(RAW, page()))
    c = client(ctx.root, app=create_app(Config(str(ctx.root), "fall", "jutta", TOKEN)))
    assert "Bisheriges Recht" in c.get("/fall/deckel").text and "<td>Hinweis</td>" not in c.get("/fall/deckel").text
    assert "Bisheriges Recht" in c.get(f"/quelle/{result.retrieval_id}").text
    assert "1 × Bisheriges Recht" in c.get("/faelle").text and "Hinweise" not in c.get("/faelle").text
    cases, [old] = CaseStore(ctx), members(ctx)
    fetch_plain(ctx, Site().put("https://example.org/a", page(NEW)), "https://example.org/a")
    order = fetching.order("deckel", ["https://example.org/b"], role="hint")
    fetching.collect(ctx, context(ctx.root, None), KnowledgeStore(ctx, AUTHORITY), order, approval=order.approval(ctx.scope),
                     actor="jutta", transport=Site().put("https://example.org/b", page("Etwas anderes.")), sleep=lambda s: None)
    assert "1 Hinweise, 1 × Bisheriges Recht, 1 Stellungnahmen" in " ".join(c.get("/faelle").text.split())
    cases.remove("deckel", old.id, reason="Versuch", actor="jutta", authority=AUTHORITY)
    assert "Hinweis oder bisheriges Recht (SHA-256" in c.get("/fall/deckel").text and "Bisheriges Recht" not in c.get("/faelle").text
