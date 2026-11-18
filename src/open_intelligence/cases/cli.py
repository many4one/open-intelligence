"""``case``: collect stored originals under a research question and compare them.

    open-intelligence case create NAME --title TEXT [--question TEXT] [--anchor dip-vorgang:ID]
    open-intelligence case add NAME SHA256 --role source|target|hint --label TEXT [--found-by TEXT] [--proposed]
    open-intelligence case import NAME ORDER.json
    open-intelligence case collect NAME --dip-vorgang ID [--lobby-term TEXT ...] [--no-lobbyregister]
    open-intelligence case list | show NAME | remove NAME ID | delete NAME
    open-intelligence case confirm NAME (ID ... | --role ROLE [--match printed-matter|title])
    open-intelligence case order NAME [--output FILE]
    open-intelligence case compare NAME --out DIR [--replace]

Every command takes --actor and --store; --workspace selects the private workspace the
case lives in (default: public area). Members must be originals that this workspace may read.
"""

import argparse
import json
from pathlib import Path
import sys

from open_intelligence import cli_common
from open_intelligence.cases.store import ROLES, CaseError, CaseStore, version_kind
from open_intelligence.comparison import cli as compare_cli, run as comparison
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import ScopeError

ACTIONS = (
    ("create", "create a case"),
    ("add", "add a stored original to a case"),
    ("import", "create or fill a case from an existing comparison order"),
    ("collect", "propose documents from a DIP procedure and the Lobbyregister (network; API keys from the environment)"),
    ("list", "list the cases of this area"),
    ("show", "show a case and its members"),
    ("confirm", "mark a proposed member as confirmed"),
    ("remove", "remove a member from a case"),
    ("delete", "delete a case and its member list (stored originals are kept)"),
    ("order", "print or write the comparison order generated from a case"),
    ("compare", "generate the order, compare and write the HTML pages"),
)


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
    confirm = commands["confirm"]
    confirm.add_argument("members", type=int, nargs="*", help="member ids (see 'case show')")
    confirm.add_argument("--role", choices=ROLES, help="confirm every proposed member with this role")
    confirm.add_argument("--match", choices=("printed-matter", "title"),
                         help="with --role: only Lobbyregister members found by this kind of match")
    collect = commands["collect"]
    collect.add_argument("--dip-vorgang", required=True, help="DIP procedure id of the law, e.g. 334922")
    collect.add_argument("--lobby-term", action="append", default=[],
                         help="further term for the Lobbyregister search, e.g. the law's abbreviation (repeatable); "
                              "the short title and abbreviation in DIP's abstract are used anyway")
    collect.add_argument("--no-lobbyregister", action="store_true",
                         help="no Lobbyregister requests; with --draft-bill the draft bills named by the register "
                              "entries already stored for the case are downloaded")
    collect.add_argument("--draft-bill", action="store_true",
                         help="also download the draft bills (Referentenentwürfe) that matching register entries "
                              "name, if they lie on the ministry website the register gives")
    collect.add_argument("--max-entries", type=int, default=100, help="at most this many register entries (default 100)")
    commands["order"].add_argument("--output", help="write the order to this file instead of printing it")
    commands["compare"].add_argument("--out", required=True, help="directory for the pages")
    commands["compare"].add_argument("--replace", action="store_true", help="overwrite the pages in a non-empty --out")
    return parser


def _show(store: CaseStore, name: str, as_json: bool) -> None:
    case, members = store.get(name), store.members(name)
    if as_json:
        print(json.dumps({"case": case, "members": [m.as_dict() for m in members]}, indent=1, ensure_ascii=False))
        return
    print(f"{case['name']}: {case['title']}")
    for key in ("question", "anchor"):
        if case[key]:
            print(f"  {key}: {case[key]}")
    for m in members:
        flag = "" if m.status == "confirmed" else "  [proposed]"
        kind = version_kind(m.found_by) if m.role == "target" else None
        print(f"  {m.id:>3} {m.role:<6} {m.sha256[:12]}  {m.label}" + (f"  [{kind}]" if kind else "") + flag)
        print(f"      found by: {m.found_by.get('method')}" + (f" – {m.found_by['detail']}" if m.found_by.get("detail")
                                                               else "") + f" ({m.added_by}, {m.added_at[:10]})")


def _import(store: CaseStore, args, authority) -> int:
    path = Path(args.order)
    order = comparison.load_order(path)
    try:
        store.get(args.name)
    except CaseError:
        store.create(args.name, title=order["title"], question=order.get("description") or "", actor=args.actor,
                     min_tokens=(order.get("settings") or {}).get("min_tokens"))
    found_by = {"method": "imported", "detail": f"comparison order {path.name} (sha256 {order['_sha256'][:12]})"}
    added = 0
    for role in ("source", "target"):
        for item in order[role + "s"]:
            try:
                store.add(args.name, item["sha256"], role=role, label=item["label"], note=item.get("note") or "",
                          link=item.get("link") or "", authority=authority, actor=args.actor,
                          found_by=found_by | ({"kind": item["kind"]} if item.get("kind") else {}))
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


def _collect(store: CaseStore, args, authority) -> int:
    from open_intelligence.acquisition import dip, lobbyregister
    from open_intelligence.cases import collect
    from open_intelligence.core.foundation import Operation
    store.get(args.name)
    keeper = cli_common.operator_authority(args.actor, {Operation.READ, Operation.PERSIST, Operation.PROCESS})
    originals = store.ctx.originals()
    report = collect.Report()
    try:
        dip_connector = dip.DIPConnector(_fetcher(dip.policy()), dip.api_key())
        lobby = None if args.no_lobbyregister else lobbyregister.LobbyregisterConnector(
            _fetcher(lobbyregister.policy()), lobbyregister.api_key())
    except ValueError as error:
        raise CaseError(str(error)) from None
    from open_intelligence.acquisition.common import InvalidResponse
    from open_intelligence.acquisition.http import FetchError
    try:
        procedure = collect.collect_dip(store, args.name, dip_connector, originals, procedure_id=args.dip_vorgang,
                                        authority=keeper, actor=args.actor, report=report)
        print(f"DIP-Vorgang {args.dip_vorgang}: {' '.join(str(procedure.get('titel') or '').split())}")
        if lobby is not None:
            numbers = collect.printed_matters_of(store, args.name)
            terms = tuple(dict.fromkeys([*collect.law_terms(procedure), *args.lobby_term]))
            drafts = collect.collect_lobbyregister(store, args.name, lobby, originals, printed_matters=numbers,
                                                   terms=terms, authority=keeper, actor=args.actor, report=report,
                                                   max_entries=args.max_entries)
        else:
            drafts = collect.stored_draft_bills(store, args.name, keeper) if args.draft_bill else []
        if args.draft_bill:
            collect.collect_draft_bills(store, args.name, drafts, _fetcher, originals, authority=keeper,
                                        actor=args.actor, report=report)
        elif drafts:
            urls = sorted({d["url"] for d in drafts})
            report.notes.append(f"{len(urls)} draft bill(s) named in the register, not downloaded "
                                f"(use --draft-bill): " + " ".join(urls))
    except (FetchError, InvalidResponse) as error:
        print(f"case collect: source not reachable or invalid: {error}", file=sys.stderr)
        print(collect.describe(report))
        return cli_common.PARTIAL if report.added else cli_common.FAILED
    for note in report.notes:
        print(note)
    for problem in report.problems:
        print(f"  problem: {problem}", file=sys.stderr)
    print(collect.describe(report))
    print(f"Review with: open-intelligence case show {args.name}; confirm with: case confirm {args.name} …")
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
            found_by = ({"method": "manual"} | ({"detail": args.found_by} if args.found_by else {})
                        | ({"kind": args.kind} if args.kind else {}))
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
        elif args.action == "show":
            _show(store, args.name, args.json)
        elif args.action == "confirm":
            ids = list(args.members)
            if args.role:
                ids += [m.id for m in store.members(args.name) if m.status == "proposed" and m.role == args.role
                        and (not args.match or m.found_by.get("match") == args.match)]
            elif args.match:
                raise CaseError("--match needs --role")
            if not ids:
                raise CaseError("name member ids or --role")
            for member in ids:
                store.set_status(args.name, member, "confirmed")
            print(f"{args.name}: {len(ids)} member(s) confirmed")
        elif args.action == "remove":
            store.remove(args.name, args.member)
            print(f"member {args.member} of {args.name}: removed")
        elif args.action == "delete":
            count = store.delete(args.name)
            print(f"case {args.name} deleted ({count} member(s)); the stored originals are kept")
        elif args.action == "collect":
            return _collect(store, args, authority)
        elif args.action == "order":
            text = json.dumps(store.order(args.name, workspace=args.workspace), indent=1, ensure_ascii=False) + "\n"
            if args.output:
                Path(args.output).write_text(text, encoding="utf-8")
                print(f"order written to {args.output}")
            else:
                print(text, end="")
        elif args.action == "compare":
            out = Path(args.out)
            order = store.order(args.name, workspace=args.workspace)
            if not compare_cli.out_is_free(out, args.replace):
                return cli_common.USAGE
            out.mkdir(parents=True, exist_ok=True)
            order_path = out / "auftrag.json"
            order_path.write_text(json.dumps(order, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
            return compare_cli.execute(order_path, out, store=args.store, actor=args.actor,
                                       workspace=args.workspace, as_json=args.json)
    except (CaseError, comparison.OrderError, ScopeError) as error:
        print(f"case {args.action}: {error}", file=sys.stderr)
        return cli_common.USAGE
    except (StoreError, OSError) as error:
        print(f"case {args.action}: {error}", file=sys.stderr)
        return cli_common.FAILED
    return cli_common.OK
