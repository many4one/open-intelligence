"""``case``: collect stored originals under a research question and compare them.

    open-intelligence case create NAME --title TEXT [--question TEXT] [--anchor dip-vorgang:ID]
    open-intelligence case add NAME SHA256 --role source|target|hint --label TEXT [--found-by TEXT] [--proposed]
    open-intelligence case import NAME ORDER.json
    open-intelligence case list | show NAME | confirm NAME ID | remove NAME ID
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
from open_intelligence.cases.store import ROLES, CaseError, CaseStore
from open_intelligence.comparison import cli as compare_cli, run as comparison
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import ScopeError

ACTIONS = (
    ("create", "create a case"),
    ("add", "add a stored original to a case"),
    ("import", "create or fill a case from an existing comparison order"),
    ("list", "list the cases of this area"),
    ("show", "show a case and its members"),
    ("confirm", "mark a proposed member as confirmed"),
    ("remove", "remove a member from a case"),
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
    commands["import"].add_argument("order", help=f"comparison order (JSON, format {comparison.ORDER_FORMAT})")
    for action in ("confirm", "remove"):
        commands[action].add_argument("member", type=int, help="member id (see 'case show')")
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
        print(f"  {m.id:>3} {m.role:<6} {m.sha256[:12]}  {m.label}{flag}")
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
                          link=item.get("link") or "", authority=authority, actor=args.actor, found_by=found_by)
                added += 1
            except CaseError as error:
                if "already" not in str(error):
                    raise
    print(f"{args.name}: {added} member(s) imported")
    return cli_common.OK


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
            found_by = {"method": "manual"} | ({"detail": args.found_by} if args.found_by else {})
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
        elif args.action in ("confirm", "remove"):
            if args.action == "confirm":
                store.set_status(args.name, args.member, "confirmed")
            else:
                store.remove(args.name, args.member)
            done = {"confirm": "confirmed", "remove": "removed"}[args.action]
            print(f"member {args.member} of {args.name}: {done}")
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
