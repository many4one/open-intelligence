"""``case``: collect stored originals under a research question and compare them.

    open-intelligence case create NAME --title TEXT [--question TEXT] [--anchor dip-vorgang:ID]
    open-intelligence case add NAME SHA256 --role source|target|hint --label TEXT [--found-by TEXT] [--proposed]
    open-intelligence case import NAME ORDER.json
    open-intelligence case collect NAME --dip-vorgang ID [--lobby-term TEXT ...] [--topic-term TEXT ...]
                                      [--no-lobbyregister]
    open-intelligence case coverage NAME [--out FILE.html]
    open-intelligence case hearing NAME URL [--block N] [--match-only]
    open-intelligence case consultation NAME [URL] [--match-only]
    open-intelligence case projects NAME [--all]
    open-intelligence case project NAME RV… [--confirm | --reject] [--except SG… ...] [--note TEXT] [--yes]
    open-intelligence case list | show NAME | remove NAME ID --reason TEXT | delete NAME
    open-intelligence case correct NAME [--member ID | --search N] [--title TEXT] [--question TEXT] [--label TEXT]
                                      [--query TEXT] [--note TEXT]
    open-intelligence case confirm NAME (ID ... | --role ROLE [--match printed-matter|title|topic])
    open-intelligence case order NAME [--output FILE]
    open-intelligence case compare NAME --out NEW_DIR
    open-intelligence case package NAME --out DIR --recipient TEXT --purpose TEXT [--full-text KEY=REASON ...]
                                      [--report BERICHT.md ...] [--no-pdf]
    open-intelligence case matches NAME
    open-intelligence case match NAME T1 "§ 40" T2 "§ 38" (--same | --different)

Every command takes --actor and --store; --workspace selects the private workspace the
case lives in (default: public area). Members must be originals that this workspace may read. What ``collect``,
``hearing`` and ``consultation`` fetch goes into the public area (``cases.destination`` names the exceptions).
"""

import argparse
import json
from pathlib import Path
import re
import sys

from open_intelligence import cli_common
from open_intelligence.cases import coverage, package, projects, report, versions
from open_intelligence.cases.destination import store_for
from open_intelligence.cases.intake import Intake, Report, describe
from open_intelligence.cases.store import (FILES_NOT_CHECKED, ROLES, CaseError, CaseStore, FoundBy, Method, Unreadable,
                                           left_out_note, member_state, version_kind)
from open_intelligence.comparison import cli as compare_cli, history, run as comparison
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import ScopeError
from open_intelligence.data import output
from open_intelligence.documents import source_text

ACTIONS = (
    ("create", "create a case"),
    ("add", "add a stored original to a case"),
    ("import", "create or fill a case from an existing comparison order"),
    ("collect", "propose documents from a DIP procedure and the Lobbyregister (network; API keys from the environment)"),
    ("coverage", "show which organisations the case knows of and which of their papers it compares"),
    ("hearing", "propose the written statements of a public Bundestag hearing and match them with the case (network)"),
    ("consultation", "propose the statements a ministry published from its consultation on a draft bill "
                     "(Verbändebeteiligung) and match them with the case (network); without URL: list the ministry "
                     "pages the case's register entries name"),
    ("projects", "list the register statements of a case grouped by Regelungsvorhaben, open groups first"),
    ("project", "show one Regelungsvorhaben with its statements; confirm or reject them together"),
    ("list", "list the cases of this area"),
    ("show", "show a case and its members"),
    ("confirm", "confirm proposed members (recorded with who, when and an optional note)"),
    ("remove", "remove a member from a case"),
    ("correct", "correct the title or question of a case, the label or note of a member, or the query or note of a "
                "recorded search, in place (numbers and decisions stay)"),
    ("delete", "delete a case and its member list (stored originals are kept)"),
    ("order", "print or write the comparison order generated from a case"),
    ("compare", "generate the order, compare and write the HTML pages"),
    ("package", "write the web version of an Auswertungspaket for a named recipient and purpose"),
    ("matches", "list the matches of Vorschriften between versions that a person should decide"),
    ("match", "record that two Vorschriften (or annexes) of consecutive versions are the same or not"),
)
_UNIT = re.compile(r"(?:Artikel\s+(\S+)\s+)?(?:§\s*(\d+[a-z]?)|(Anlage(?:\s+\d+[a-z]?)?))")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="open-intelligence case", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="action", required=True)
    commands = {}
    for name, summary in ACTIONS:
        p = commands[name] = sub.add_parser(name, help=summary, description=summary)
        cli_common.add_common(p)
        if name != "list":
            p.add_argument("name", help="case name (lowercase letters, digits, hyphens)")
    commands["create"].add_argument("--title", required=True)
    commands["create"].add_argument("--question", default="", help="the research question")
    commands["create"].add_argument("--anchor", default="",
                                    help="what the case starts from, e.g. dip-vorgang:12345 (recorded, not fetched)")
    commands["create"].add_argument("--min-tokens", type=int, help="minimum passage length for the comparison")
    add = commands["add"]
    add.add_argument("sha256", help="SHA-256 (or a prefix of at least 12 characters) of a stored original")
    add.add_argument("--role", required=True, choices=ROLES,
                     help="source (e.g. lobby letter), target (e.g. a version of the law) or hint (not compared)")
    add.add_argument("--label", required=True)
    add.add_argument("--note", default="")
    add.add_argument("--link", default="", help="public URL of the document, if different from the stored source URL")
    add.add_argument("--found-by", default="", help="how the document was found (free text, recorded)")
    add.add_argument("--proposed", action="store_true", help="add as proposed; only confirmed members are compared")
    add.add_argument("--kind", choices=comparison.VERSION_KINDS,
                     help="for a target: which version of the law it is (collected targets get it from DIP)")
    commands["import"].add_argument("order", help=f"comparison order (JSON, format {comparison.ORDER_FORMAT})")
    commands["remove"].add_argument("member", type=int, help="member id (see 'case show')")
    commands["remove"].add_argument("--reason", required=True, help="why the member is removed (kept as a note)")
    correct = commands["correct"]
    which = correct.add_mutually_exclusive_group()
    which.add_argument("--member", type=int, help="the member to correct (its id, see 'case show')")
    which.add_argument("--search", type=int, metavar="N",
                       help="the recorded search to correct (its number, from 1, as 'case coverage' lists them)")
    correct.add_argument("--title", help="the case's new title")
    correct.add_argument("--question", help="the case's new research question")
    correct.add_argument("--label", help="with --member: its new label")
    correct.add_argument("--query", help="with --search: what was searched, corrected")
    correct.add_argument("--note", help="with --member or --search: its new note (empty removes it)")
    confirm = commands["confirm"]
    confirm.add_argument("members", type=int, nargs="*", help="member ids (see 'case show')")
    confirm.add_argument("--role", choices=ROLES, help="confirm every member with this role that nobody has decided "
                                                       "yet (rejected ones are left out)")
    confirm.add_argument("--match", choices=("printed-matter", "title", "topic"),
                         help="with --role: only Lobbyregister members found by this kind of match")
    confirm.add_argument("--note", default="", help="why they are confirmed, recorded with the decision")
    collect = commands["collect"]
    collect.add_argument("--dip-vorgang", required=True, help="DIP procedure id of the law, e.g. 334922")
    collect.add_argument("--lobby-term", action="append", default=[],
                         help="further term for the Lobbyregister search, e.g. the law's abbreviation (repeatable); "
                              "the short title and abbreviation in DIP's abstract are used anyway")
    collect.add_argument("--topic-term", action="append", default=[],
                         help="broader topic for the Lobbyregister search, e.g. 'Altersvorsorge' (repeatable): register "
                              "projects whose title or description contains it are proposed as candidates to confirm")
    collect.add_argument("--no-lobbyregister", action="store_true",
                         help="no Lobbyregister requests; with --draft-bill the draft bills named by the register "
                              "entries already stored for the case are downloaded")
    collect.add_argument("--draft-bill", action="store_true",
                         help="also download the draft bills (Referentenentwürfe) that matching register entries "
                              "name, if they lie on the ministry website the register gives")
    collect.add_argument("--max-entries", type=int, default=100, help="at most this many register entries (default 100)")
    hearing = commands["hearing"]
    hearing.add_argument("url", nargs="?", help="hearing page on bundestag.de (committee or text-archive page)")
    hearing.add_argument("--block", type=int, help="page with several hearings: only this one (0 = first)")
    hearing.add_argument("--match-only", action="store_true",
                         help="no network: only match the hearing statements already in the case")
    consultation = commands["consultation"]
    consultation.add_argument("url", nargs="?", help="the ministry's page of the bill, e.g. …/0-Gesetz.html on "
                                                     "bundesfinanzministerium.de")
    consultation.add_argument("--match-only", action="store_true",
                              help="no network: only match the consultation statements already in the case")
    commands["projects"].add_argument("--all", action="store_true", help="also groups already decided")
    project = commands["project"]
    project.add_argument("project", help="register id of the Regelungsvorhaben, e.g. RV0008823")
    decision = project.add_mutually_exclusive_group()
    decision.add_argument("--confirm", action="store_true", help="confirm the group's papers (they are compared)")
    decision.add_argument("--reject", action="store_true", help="reject the group's papers (about something else)")
    project.add_argument("--except", dest="excepted", action="append", default=[], metavar="SG…",
                         help="leave this paper as it is (statement number or member id; repeatable)")
    project.add_argument("--note", default="", help="why (recorded with the decision)")
    project.add_argument("--yes", action="store_true", help="apply the decision; without it only a preview is shown")
    commands["coverage"].add_argument("--out", help="also write the overview as an HTML page to this file")
    commands["order"].add_argument("--output", help="write the order to this file instead of printing it")
    commands["compare"].add_argument("--out", required=True, help="directory for the pages")
    pack = commands["package"]
    pack.add_argument("--out", required=True, help="new or empty directory for the package")
    pack.add_argument("--recipient", required=True, help="who receives the package (recorded)")
    pack.add_argument("--purpose", required=True, help="what the package is given for (recorded)")
    pack.add_argument("--full-text", action="append", default=[], metavar="KEY=REASON",
                      help="include document KEY (e.g. S3) in full; REASON names the permission")
    pack.add_argument("--report", action="append", default=[], metavar="BERICHT.md",
                      help="report in Markdown; the first one becomes the start page; each is also printed as PDF")
    pack.add_argument("--no-pdf", action="store_true", help="do not print the reports as PDF")
    pack.add_argument("--confirm-report-origin", action="store_true",
                      help="with --report: you confirm that " + package.REPORT_CONFIRMATION + " (recorded)")
    pack.add_argument("--hosting", default="", help="where the web version will be made available (recorded)")
    pack.add_argument("--keep-page-names", metavar="ERGEBNIS.json", default=None,
                      help="ergebnis.json of a package already handed out: every Vorschrift keeps its page name")
    match = commands["match"]
    match.add_argument("earlier_version", help="the earlier version, e.g. T1 (as in 'case matches')")
    match.add_argument("earlier_unit", help='e.g. "§ 40", "Artikel 1 § 40" or "Anlage 2"')
    match.add_argument("later_version", help="the next version, e.g. T2")
    match.add_argument("later_unit")
    decision = match.add_mutually_exclusive_group(required=True)
    decision.add_argument("--same", action="store_const", const="same", dest="decision",
                          help="the two are the same Vorschrift")
    decision.add_argument("--different", action="store_const", const="different", dest="decision",
                          help="the two are not the same Vorschrift")
    return parser


def _handing_on(args):
    """The authority for an output to third parties: the operator's command is the consent to hand it on
    (REFERENCE); whether the content may leave is decided by ``data/protection``."""
    return cli_common.operator_authority(args.actor, {Operation.READ, Operation.REFERENCE, Operation.PROCESS})


def _versions(store: CaseStore, args) -> tuple[dict, list]:
    """The case's order and its versions (Fassungen) with text, sources not needed."""
    order = store.order(args.name, workspace=args.workspace, need=("target",))
    _, documents = comparison.load(order, store=args.store, actor=args.actor, workspace=args.workspace,
                                   roles=("target",))
    versions = comparison.versions_of(documents)
    if len(versions) < 2:
        raise CaseError(f"case {args.name} needs at least two confirmed targets with a kind of version "
                        "(Referentenentwurf, Gesetzentwurf, Gesetzesbeschluss)")
    return order, versions


def _unit(ref: dict, article: bool = False) -> str:
    number = ref["number"]
    shown = number if number.startswith("Anlage") else f"§ {number}"
    return (f"Artikel {ref['article'] or '–'} " if article else "") + shown


def _matches(store: CaseStore, args) -> int:
    order, versions = _versions(store, args)
    found = history.build(versions, order.get("assignments") or ()).proposals()
    for p in found:
        e, l = p["earlier"], p["later"]
        if p["kind"] == "match":
            print(f"{e['version']} {_unit(e, True)} {e['title']} → {l['version']} {_unit(l, True)} {l['title']}"
                  f"  (similarity {p['similarity']:.2f}, to decide)")
        elif p["kind"] == "split":
            print(f"split: {l['version']} {_unit(l)} {l['title']} from {e['version']} {_unit(e)}")
        else:
            print(f"merge: {e['version']} {_unit(e)} {e['title']} into {l['version']} {_unit(l)}")
    keys = {v.sha256: v.key for v in versions}
    decided = store.assignments(args.name)
    for d in decided:
        print(f"decided: {d['decision']}  {keys.get(d['earlier']['sha256'], '?')} {d['earlier']['unit']} → "
              f"{keys.get(d['later']['sha256'], '?')} {d['later']['unit']} ({d['by']}, {d['at'][:10]})")
    if not found and not decided:
        print("nothing to decide: every match is certain")
    return cli_common.OK


def _resolve(version: history.Version, spec: str) -> str:
    """The unit key of a Vorschrift or annex named like "§ 40" or "Artikel 1 Anlage 2"."""
    match = _UNIT.fullmatch(spec.strip())
    if not match:
        raise CaseError(f'name a Vorschrift like "§ 40" or "Artikel 1 § 40", or an annex like "Anlage 2": {spec}')
    article, number = match.group(1), match.group(2) or " ".join(match.group(3).split())
    units = [u for u in version.reading.structure.units()
             if u.number == number and (article is None or u.article == article)]
    if not units:
        raise CaseError(f"{version.key} has no {spec}")
    if len(units) > 1:
        raise CaseError(f"{version.key} has {spec} in several Artikel; name the Artikel, e.g. Artikel 1 {spec}")
    return history.unit_key(units[0].article, units[0].number)


def _match(store: CaseStore, args) -> int:
    _, versions = _versions(store, args)
    keys = [v.key for v in versions]
    for key in (args.earlier_version, args.later_version):
        if key not in keys:
            raise CaseError(f"{key} is not a version of case {args.name} (versions: {', '.join(keys)})")
    earlier, later = keys.index(args.earlier_version), keys.index(args.later_version)
    if later != earlier + 1:
        raise CaseError("a decision is between consecutive versions, e.g. T1 and T2")
    first, second = versions[earlier], versions[later]
    store.decide(args.name, earlier=(first.sha256, _resolve(first, args.earlier_unit)),
                 later=(second.sha256, _resolve(second, args.later_unit)), decision=args.decision, actor=args.actor)
    print(f"{args.name}: {first.key} {args.earlier_unit} and {second.key} {args.later_unit} recorded as {args.decision}")
    return cli_common.OK


def _show(store: CaseStore, name: str, as_json: bool, authority) -> None:
    case, members, reviews = store.get(name), store.members(name), store.reviews(name)
    # a member whose original may not be shown here now names nothing of it (CaseStore.members_shown), nor a newer
    # version of it
    shown = store.members_shown(name, authority=authority, members=members)
    newer = versions.newer_shown(store, shown, authority=authority)
    # the packages given to a recipient and whether each still holds (CaseStore.released, Paket 10); named only where
    # there are any, so what a case without a package shows stays as it was
    released = store.released(name, authority)
    if as_json:
        print(json.dumps({"case": case, "members": [{**s.as_dict(), "state": member_state(s.member,
                                                                                       reviews.get(s.member.id))}
                                                    for s in shown],
                          "newer_versions": [n.as_dict() for n in newer.values()],
                          **({"releases": released} if released else {})},
                         indent=1, ensure_ascii=False))
        return
    print(f"{case['name']}: {case['title']}")
    for key in ("question", "anchor"):
        if case[key]:
            print(f"  {key}: {case[key]}")
    for s in shown:
        m = s.member
        flag = {"confirmed": "", "proposed": "  [proposed]", "rejected": "  [verworfen]"}[
            member_state(m, reviews.get(m.id))]
        if s.hidden:
            print(f"  {m.id:>3} {m.role:<6} {s.mark}" + flag)
            print(f"      found by: {m.found_by.method} ({m.added_by}, {m.added_at[:10]})")
            continue
        kind = version_kind(m.found_by) if m.role == "target" else None
        print(f"  {m.id:>3} {m.role:<6} {m.sha256[:12]}  {m.label}" + (f"  [{kind}]" if kind else "") + flag)
        print(f"      found by: {m.found_by.method}" + (f" – {m.found_by.detail}" if m.found_by.detail
                                                               else "") + f" ({m.added_by}, {m.added_at[:10]})")
        if m.id in newer:
            print("      note: " + versions.describe(newer[m.id], name))
    if released:
        print(f"  Freigegebene Pakete ({FILES_NOT_CHECKED}):")
    for r in released:
        print(f"    Paket {r['id']}, {r['created_at'][:10]}, für {r['recipient']}, Zweck {r['purpose']}: "
              + ("gilt" if r["holds"] else "betroffen – " + "; ".join(r["affected"])))
        for notice in r["notices"]:
            print(f"      Hinweis: {notice}")


def _import(store: CaseStore, args, authority) -> int:
    path = Path(args.order)
    order = comparison.load_order(path)
    try:
        store.get(args.name)
    except CaseError:
        store.create(args.name, title=order["title"], question=order.get("description") or "", actor=args.actor,
                     min_tokens=(order.get("settings") or {}).get("min_tokens"))
    found_by = FoundBy.of(Method.IMPORTED, detail=f"comparison order {path.name} (sha256 {order['_sha256'][:12]})")
    added = 0
    for role in ("source", "target"):
        for item in order[role + "s"]:
            try:
                store.add(args.name, item["sha256"], role=role, label=item["label"], note=item.get("note") or "",
                          link=item.get("link") or "", authority=authority, actor=args.actor,
                          found_by=found_by.with_(**({"kind": item["kind"]} if item.get("kind") else {}),
                                                  **({"date": item["date"]} if item.get("date") else {})),
                          pointer=item.get("json_pointer") or "")
                added += 1
            except CaseError as error:
                if "already" not in str(error):
                    raise
    print(f"{args.name}: {added} member(s) imported")
    return cli_common.OK


# Fetchers are built here so tests can substitute a transport.
TRANSPORT = None


def _fetcher(policy):
    from open_intelligence.acquisition.http import Fetcher
    return Fetcher(policy) if TRANSPORT is None else Fetcher(policy, transport=TRANSPORT, sleep=lambda s: None)


def _report(intake: Intake) -> None:
    """The end of a collection run: name the members with a newer version not named yet (``Intake.finish``), then
    print the run's notes, its problems (on stderr) and what it added; also when a source ended it half way."""
    intake.finish()
    for note in intake.report.notes:
        print(note)
    for problem in intake.report.problems:
        print(f"  problem: {problem}", file=sys.stderr)
    print(describe(intake.report))


def _collect(store: CaseStore, args, authority) -> int:
    from open_intelligence.acquisition import dip, lobbyregister
    from open_intelligence.cases import collect
    from open_intelligence.core.foundation import Operation
    store.get(args.name)
    keeper = cli_common.operator_authority(args.actor, {Operation.READ, Operation.PERSIST, Operation.PROCESS})
    originals = store_for(store.ctx)
    intake = Intake(store, args.name, authority=keeper, actor=args.actor)
    report = intake.report
    try:
        dip_connector = dip.DIPConnector(_fetcher(dip.policy()), dip.api_key())
        lobby = None if args.no_lobbyregister else lobbyregister.LobbyregisterConnector(
            _fetcher(lobbyregister.policy()), lobbyregister.api_key())
    except ValueError as error:
        raise CaseError(str(error)) from None
    from open_intelligence.acquisition.common import InvalidResponse
    from open_intelligence.acquisition.http import FetchError
    try:
        procedure = collect.collect_dip(intake, dip_connector, originals, procedure_id=args.dip_vorgang)
        print(f"DIP-Vorgang {args.dip_vorgang}: {' '.join(str(procedure.get('titel') or '').split())}")
        if lobby is not None:
            numbers = collect.printed_matters_of(store, args.name, keeper)
            terms = tuple(dict.fromkeys([*collect.law_terms(procedure), *args.lobby_term]))
            drafts = collect.collect_lobbyregister(intake, lobby, originals, printed_matters=numbers, terms=terms,
                                                   max_entries=args.max_entries,
                                                   topics=tuple(dict.fromkeys(args.topic_term)))
        else:
            drafts = collect.drafts_of_case(intake) if args.draft_bill else []
        if args.draft_bill:
            collect.collect_draft_bills(intake, drafts, _fetcher, originals,
                                        procedure_title=str(procedure.get("titel") or ""))
        elif drafts:
            urls = sorted({d["url"] for d in drafts})
            report.notes.append(f"{len(urls)} draft bill(s) named in the register, not downloaded "
                                f"(use --draft-bill): " + " ".join(urls))
    except (FetchError, InvalidResponse) as error:
        print(f"case collect: source not reachable or invalid: {error}", file=sys.stderr)
        _report(intake)
        return cli_common.PARTIAL if report.added else cli_common.FAILED
    _report(intake)
    print(f"Review with: open-intelligence case show {args.name}; confirm with: case confirm {args.name} …")
    return cli_common.PARTIAL if report.problems else cli_common.OK


def _hearing(store: CaseStore, args, authority) -> int:
    from open_intelligence.acquisition import bundestag_hearings
    from open_intelligence.acquisition.common import InvalidResponse
    from open_intelligence.acquisition.http import FetchError
    from open_intelligence.cases import hearings
    store.get(args.name)
    report = Report()
    if args.match_only and args.url:
        print("case hearing: note: --match-only: the page is not fetched", file=sys.stderr)
    if not args.match_only:
        if not args.url:
            raise CaseError("name the hearing page (URL) or use --match-only")
        keeper = cli_common.operator_authority(args.actor, {Operation.READ, Operation.PERSIST, Operation.PROCESS})
        connector = bundestag_hearings.HearingConnector(_fetcher(bundestag_hearings.policy()))
        intake = None
        try:
            intake = Intake(store, args.name, authority=keeper, actor=args.actor)
            report = intake.report
            hearings.collect_hearing(intake, connector, store_for(store.ctx), args.url, block=args.block)
        except (FetchError, InvalidResponse, ValueError) as error:
            print(f"case hearing: page not reachable or not a hearing page: {error}", file=sys.stderr)
            if intake is not None:
                _report(intake)   # what the run found before it ended is still named (#207, Paket 7)
            return cli_common.FAILED
        _report(intake)
    rows, left_out = hearings.shown_match(store, args.name, authority)
    if left_out:
        print(f"case hearing: note: {left_out_note(left_out, 'rows')}", file=sys.stderr)
    if args.json:
        print(json.dumps(rows, indent=1, ensure_ascii=False))
    else:
        print("\n".join(hearings.describe(rows)) or "no hearing statements in the case")
    return cli_common.PARTIAL if report.problems else cli_common.OK


def _consultation(store: CaseStore, args, authority) -> int:
    from open_intelligence.acquisition import ministry_consultation
    from open_intelligence.acquisition.common import InvalidResponse
    from open_intelligence.acquisition.http import FetchError
    from open_intelligence.cases import consultations, hearings
    store.get(args.name)
    report = Report()
    if not args.url and not args.match_only:
        found = consultations.pages(store, args.name, authority, problems=report.problems)
        for problem in report.problems:
            print(f"  problem: {problem}", file=sys.stderr)
        if args.json:
            print(json.dumps(found, indent=1, ensure_ascii=False))
        else:
            print("\n".join(f"{p['date'] or '?':10} {p['ministry']:6} {p['title'][:90]}\n           {p['url']}"
                            + ("" if p["known"] else "  (website not read by this connector)") for p in found)
                  or "the case's register entries name no ministry page of a draft bill")
            if found:
                print(f"Collect with: open-intelligence case consultation {args.name} URL")
        return cli_common.PARTIAL if report.problems else cli_common.OK
    if args.match_only and args.url:
        print("case consultation: note: --match-only: the page is not fetched", file=sys.stderr)
    if args.url and not args.match_only:   # --match-only never goes to the network (#207, Paket 13)
        keeper = cli_common.operator_authority(args.actor, {Operation.READ, Operation.PERSIST, Operation.PROCESS})
        connector = ministry_consultation.ConsultationConnector(_fetcher(ministry_consultation.policy()))
        intake = None
        try:
            intake = Intake(store, args.name, authority=keeper, actor=args.actor)
            report = intake.report
            consultations.collect_consultation(intake, connector, store_for(store.ctx), args.url)
        except (FetchError, InvalidResponse, ValueError) as error:
            print(f"case consultation: page not reachable or not a ministry page of a bill: {error}", file=sys.stderr)
            if intake is not None:
                _report(intake)   # what the run found before it ended is still named (#207, Paket 7)
            return cli_common.FAILED
        _report(intake)
    rows, left_out = hearings.shown_match(store, args.name, authority, consultations.METHOD)
    if left_out:
        print(f"case consultation: note: {left_out_note(left_out, 'rows')}", file=sys.stderr)
    if args.json:
        print(json.dumps(rows, indent=1, ensure_ascii=False))
    else:
        print("\n".join(hearings.describe(rows)) or "no consultation statements in the case")
    return cli_common.PARTIAL if report.problems else cli_common.OK


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        authority = cli_common.operator_authority(args.actor, {Operation.READ, Operation.PROCESS})
        ctx = cli_common.context(args.store, args.workspace)
        store = CaseStore(ctx)
        if args.action == "create":
            case = store.create(args.name, title=args.title, question=args.question, anchor=args.anchor,
                                actor=args.actor, min_tokens=args.min_tokens)
            print(json.dumps(case, ensure_ascii=False) if args.json else f"case {case['name']} created in {ctx.label}")
        elif args.action == "add":
            found_by = FoundBy.of(Method.MANUAL, **({"detail": args.found_by} if args.found_by else {}),
                                  **({"kind": args.kind} if args.kind else {}))
            member = store.add(args.name, args.sha256, role=args.role, label=args.label, note=args.note,
                               link=args.link, authority=authority, actor=args.actor, found_by=found_by,
                               status="proposed" if args.proposed else "confirmed")
            print(json.dumps(member.as_dict(), ensure_ascii=False) if args.json
                  else f"member {member.id} added: {member.role} {member.sha256[:12]} {member.label}")
        elif args.action == "import":
            return _import(store, args, authority)
        elif args.action == "list":
            cases = store.list()
            if args.json:
                print(json.dumps(cases, indent=1, ensure_ascii=False))
            for case in [] if args.json else cases:
                counts = ", ".join(f"{n} {role}" for role, n in sorted(case["members"].items())) or "no members"
                print(f"{case['name']}: {case['title']} ({counts})")
            if not cases and not args.json:
                print(f"no cases in {ctx.label}")
            for name in [] if args.json else store.unfinished_deletions():
                print(f"{name}: deletion not finished; repeat it (case delete {name})")
        elif args.action == "show":
            _show(store, args.name, args.json, authority)
        elif args.action == "confirm":
            # One transaction for all of them, each with a Prüfvermerk (who, when, the note); --role never
            # takes a member whose latest decision is a rejection (CaseStore.confirm).
            done = store.confirm(args.name, list(args.members), role=args.role or "", match=args.match or "",
                                 actor=args.actor, note=args.note)
            left_out = done["rejected_left_out"]
            print(f"{args.name}: {len(done['confirmed'])} member(s) confirmed"
                  + (f"; {left_out} rejected left out (confirm one by its member id or with case project --confirm)"
                     if left_out else ""))
        elif args.action == "remove":
            store.remove(args.name, args.member, reason=args.reason, actor=args.actor,
                         authority=cli_common.operator_authority(args.actor, {Operation.READ}))
            print(f"member {args.member} of {args.name}: removed")
        elif args.action == "correct":
            # the check that the original may be shown here now reads like ``remove`` (CaseStore.correct)
            done = store.correct(args.name, member=args.member, search=args.search, title=args.title,
                                 question=args.question, label=args.label, query=args.query, note=args.note,
                                 actor=args.actor, authority=cli_common.operator_authority(args.actor, {Operation.READ}))
            where = (f"member {args.member}" if args.member is not None
                     else f"search {args.search}" if args.search is not None else "case")
            print(json.dumps({"case": args.name, "corrected": sorted(done)}, ensure_ascii=False) if args.json
                  else f"{args.name}, {where}: {', '.join(sorted(done))} corrected")
        elif args.action == "delete":
            # ending the case's relationships in the knowledge layer needs that layer's permissions
            from open_intelligence.knowledge.store import READ_OPERATIONS
            count = store.delete(args.name, authority=cli_common.operator_authority(args.actor, set(READ_OPERATIONS)),
                                 actor=args.actor)
            print(f"case {args.name} deleted ({count} member(s)); the stored originals are kept")
            from open_intelligence.data.compaction import FREE_SPACE
            print(FREE_SPACE)           # E1 (#207 Paket 13): until the store is compacted
        elif args.action == "collect":
            return _collect(store, args, authority)
        elif args.action == "hearing":
            return _hearing(store, args, authority)
        elif args.action == "consultation":
            return _consultation(store, args, authority)
        elif args.action == "projects":
            items, left_out = projects.overview(store, args.name, authority)
            items = items if args.all else [g for g in items if g["state"] in ("open", "mixed")]
            note = left_out_note(sum(1 for state in left_out if args.all or state in ("open", "mixed")), "projects")
            if note:
                print(f"case projects: note: {note}", file=sys.stderr)
            if args.json:
                print(json.dumps(items, indent=1, ensure_ascii=False))
            else:
                print("\n".join(projects.describe_list(items)) or "no open Regelungsvorhaben")
        elif args.action == "project":
            group = projects.find(store, args.name, authority, args.project)
            if args.excepted and not (args.confirm or args.reject):
                raise CaseError("--except needs --confirm or --reject")
            step = None
            if args.confirm or args.reject:
                decision = "confirmed" if args.confirm else "rejected"
                step = (projects.decide(store, args.name, group, decision, args.excepted, actor=args.actor,
                                        note=args.note) if args.yes else projects.plan(group, decision, args.excepted))
            if args.json:
                print(json.dumps({"group": group, "step": step, "applied": bool(step and args.yes)},
                                 indent=1, ensure_ascii=False))
            else:
                print("\n".join(projects.describe_group(group)))
                if step:
                    print("\n".join(projects.describe_plan(step, done=args.yes)))
        elif args.action == "coverage":
            if args.out:   # the staging is made before anything of the case is read (E-3)
                cov, _ = coverage.put_out(store, args.name, Path(args.out), authority=_handing_on(args))
            else:
                cov = coverage.build(store, args.name, authority)
            if args.json:
                print(json.dumps(cov, indent=1, ensure_ascii=False))
            else:
                print("\n".join(coverage.describe(cov)))
                if args.out:
                    print(f"page written to {args.out}")
        elif args.action == "order":
            if args.output:
                package.put_out_order(store, args.name, Path(args.output), workspace=args.workspace,
                                      authority=_handing_on(args))
                print(f"order written to {args.output}")
            else:
                print(json.dumps(store.shown_order(args.name, workspace=args.workspace, authority=authority),
                                 indent=1, ensure_ascii=False))
        elif args.action == "compare":
            def read_order():   # called once the staging exists (E-3)
                subject = store.output_subject(args.name)   # made before the order: bound to the case as it is now
                # from the subject's reading of the case only (Paket 9, owner decision 3)
                raw = (json.dumps(subject.store.order(args.name, workspace=args.workspace), indent=1,
                                  ensure_ascii=False) + "\n").encode("utf-8")
                return comparison.load_order_bytes(raw, "auftrag.json"), raw, subject
            return compare_cli.execute(read_order, Path(args.out), store=args.store, actor=args.actor,
                                       workspace=args.workspace, as_json=args.json)
        elif args.action == "package":
            # The case, its members and the fields are read before the package's staging: the check before an
            # output to third parties comes first, so that nothing is read from a database that is not whole, and
            # an interrupted write is refused here, not rolled back by the first store that opens it (#207 Paket 12,
            # owner decisions 7 and 8 of 19.12.2026). The staging checks once more.
            from open_intelligence.knowledge import store as knowledge_store   # the marks of the wordings
            output.check_whole(store.ctx, also=knowledge_store.passing_on_marks)
            full_text = {}
            for item in args.full_text:
                key, sep, reason = item.partition("=")
                if not sep or not key.strip():
                    raise CaseError("--full-text needs KEY=REASON")
                full_text[key.strip()] = reason
            # said before the package is made (and recorded in its release note): a compared document whose source
            # has a newer stored version goes out in the version the case uses; a member whose original may not be
            # shown here now is named by none (CaseStore.members_shown, versions.newer_shown; Paket 8)
            shown = store.members_shown(args.name, authority=authority, members=store.compared(args.name))
            for item in versions.newer_shown(store, shown, authority=authority).values():
                print(f"case package: note: {versions.describe(item, args.name)}", file=sys.stderr)
            note = package.build(store, args.name, Path(args.out), recipient=args.recipient, purpose=args.purpose,
                                 actor=args.actor, store_root=args.store, workspace=args.workspace,
                                 full_text=full_text, hosting=args.hosting, reports=args.report,
                                 pdf=not args.no_pdf, keep_names_from=args.keep_page_names,
                                 reports_confirmed=args.confirm_report_origin)
            if args.json:
                print(json.dumps(note, indent=1, ensure_ascii=False))
            else:
                counts = {}
                for doc in note["documents"]:
                    counts[doc["included"]] = counts.get(doc["included"], 0) + 1
                print(f"package for {note['recipient']} written to {args.out}: "
                      + ", ".join(f"{n} {kind}" for kind, n in counts.items())
                      + f"; release recorded in case {args.name}")
                for item in note.get("reports", []):
                    print(f"  {item['title']}: {len(item['quotes'])} quotes and {item['marks']} marks checked; "
                          + (f"PDF {item['pdf']}" if item["pdf"] else
                             f"no PDF (no Chrome or --no-pdf): open {item['print_page']} and save it as PDF"))
        elif args.action == "matches":
            return _matches(store, args)
        elif args.action == "match":
            return _match(store, args)
    except Unreadable as error:  # a stored original of a member cannot be read
        print(f"case {args.action}: {error}", file=sys.stderr)
        return cli_common.FAILED
    except (CaseError, source_text.OriginalError, ScopeError, package.PackageError, report.ReportError) as error:
        print(f"case {args.action}: {error}", file=sys.stderr)
        return cli_common.USAGE
    except (StoreError, OSError) as error:
        print(f"case {args.action}: {error}", file=sys.stderr)
        return cli_common.FAILED
    return cli_common.OK
