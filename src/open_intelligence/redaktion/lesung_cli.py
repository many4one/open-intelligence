"""Reading a case with a Claude session (ADR-083), on the command line.

    python -m open_intelligence.redaktion.lesung_cli KOMMANDO [--case FALL] … --store BESTAND --workspace NAME --actor NAME

    bestand                                            the documents the session may read
    suchen WORT… [--alle] [--nur KENNUNG]… [--rolle version|source|recht] [--hoechstens N]
    lesen KENNUNG[:START-ENDE]…                        the text at these places
    pruefen DATEI                                      what code can say against the entries of a reading
    zusammenfuehren DATEI…                             several checked readings as one list (standard output)
    detail DATEI --titel TEXT --stand TT.MM.JJJJ [--hinweis TEXT]  the Detailauswertung as Markdown (standard output)
    lesefassung DATEI TEXT.md --stand TT.MM.JJJJ       the Lesefassung with its quotes filled (standard output)
    auftraege                                          the orders waiting in the tray of the Redaktion
    gesetze                                            the bills a person picked to be analysed: number and title, no note
    stand AUFTRAG SCHRITT                              how far an order is (abgeholt, lesegang_1 … 3, pruefung)
    abgeben DATEI TEXT.md --auftrag AUFTRAG --stand TT.MM.JJJJ [--artikel-version N]
                                                       put a checked result back for the Redaktion
    zitate ARTIKEL DATEI [--case FALL] [--speichern --artikel-version N]
                                                       the quotes of DATEI for the notes of a flowing text: which stand
                                                       in the document their note names; with --speichern, hang them on
    artikel KURZNAME ENTWURF.md BELEGE.json [--case FALL] [--form FORM] [--speichern [--artikel-version N]]
                                                       a finished article out of a draft with marks like {frist} and the
                                                       sources and quotes of BELEGE: notes, pages, list of sources; with
                                                       --speichern, stored as a new text or as the version after N
    gegenpruefung ARTIKEL [--alles] | ARTIKEL --urteile DATEI --artikel-version N
                                                       the sentences of a flowing text beside the quotes of their notes,
                                                       those unchanged since the last reading only counted; with --urteile,
                                                       file a verdict on each: [{"nr": 12, "urteil": "teilweise", "grund": "…"}]

``auftraege`` and ``stand`` need no --case: an order names its own. ``zitate`` and ``artikel`` read the documents behind the notes; a claim
belongs to --case where the document is a confirmed one of it. DATEI: [{"nummer": 12, "zitat": "…", "seite": 5}],
with "kennung" where an address has several stored texts and the quote stands in more than one.

Every command tells its caller something of stored text; for a Claude session that means an external model. All need
``--extern-erlauben``, and every output is decided and recorded before it is printed (``knowledge.lesung``); only
``zusammenfuehren`` prints nothing but what it was given, and ``zitate`` or ``artikel`` that could read no document say
only which numbers lack one, without a record. ``gesetze`` names public data of the Bundestag and no document, so it makes no record either. A thin adapter: it reads the files named and prints.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from open_intelligence import cli_common
from open_intelligence.cases.store import CaseError
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import ScopeError
from open_intelligence.documents import source_text
from open_intelligence.knowledge import flowbuild, flowcheck, flownotes, flowtext, lesung, lesung_ablage, lesung_bericht
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.planning import Laws
from open_intelligence.knowledge.store import READ_OPERATIONS, KnowledgeError, KnowledgeStore
from open_intelligence.redaktion import messages

TOOLS = "Claude (Anthropic) in einer Sitzung"
UNCHECKED = "Vor der Freigabe muss sie noch gegengeprüft werden (gegenpruefung)."


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m open_intelligence.redaktion.lesung_cli", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)

    def command(name, text, case=True):
        p = sub.add_parser(name, help=text, allow_abbrev=False)
        if case:
            p.add_argument("--case", required=True)
        p.add_argument("--extern-erlauben", action="store_true", dest="extern_erlauben",
                       help="your consent that what is read here goes to an external model")
        cli_common.add_common(p, json=False)
        return p
    command("bestand", "the documents the session may read")
    p = command("suchen", "every place of the words")
    p.add_argument("wort", nargs="+")
    p.add_argument("--alle", action="store_true", help="only places where all words stand near each other")
    p.add_argument("--nur", action="append", default=[], metavar="KENNUNG")
    p.add_argument("--rolle", choices=("version", "source", "recht"), default="")
    p.add_argument("--hoechstens", type=int, default=30)
    command("lesen", "the text at these places").add_argument("stelle", nargs="+")
    command("pruefen", "check the entries of a reading").add_argument("datei")
    command("zusammenfuehren", "several readings as one list").add_argument("datei", nargs="+")
    p = command("detail", "the Detailauswertung as Markdown")
    p.add_argument("datei")
    p.add_argument("--titel", required=True)
    p.add_argument("--hinweis", default="", help="one line a reader must know of this case")
    p.add_argument("--stand", required=True)
    p = command("lesefassung", "the Lesefassung with its quotes filled")
    p.add_argument("datei")
    p.add_argument("text")
    p.add_argument("--stand", required=True)
    command("auftraege", "the orders waiting in the tray", case=False)
    command("gesetze", "the bills picked to be analysed", case=False)
    p = command("stand", "how far an order is", case=False)
    p.add_argument("auftrag")
    p.add_argument("schritt", choices=tuple(lesung_ablage.STEPS))
    p = command("abgeben", "put a checked result back for the Redaktion")
    p.add_argument("datei")
    p.add_argument("text")
    p.add_argument("--auftrag", required=True)
    p.add_argument("--stand", required=True)
    p.add_argument("--artikel-version", type=int, help="for an order with an article: the version TEXT.md was made from")
    p = command("zitate", "quotes for the notes of a flowing text", case=False)
    p.add_argument("artikel")
    p.add_argument("datei")
    p.add_argument("--case", default="", help="the case whose confirmed documents the claims belong to")
    p.add_argument("--speichern", action="store_true", help="hang the quotes that were found on their notes, as a new "
                   "version; only after the person said yes")
    p.add_argument("--artikel-version", type=int, help="with --speichern: the version the check was made on")
    p = command("artikel", "a finished article out of a draft and its quotes", case=False)
    p.add_argument("artikel", metavar="KURZNAME")
    p.add_argument("entwurf")
    p.add_argument("belege")
    p.add_argument("--case", default="", help="the case whose confirmed documents the claims belong to")
    p.add_argument("--form", choices=flowtext.FORMS, help=f"of a new article: {flowbuild.FORM} without it")
    p.add_argument("--speichern", action="store_true", help="store the article if nothing is missing; only after the "
                   "person said yes")
    p.add_argument("--artikel-version", type=int, help="with --speichern: the version the new one follows")
    p = command("gegenpruefung", "read a flowing text against its sources before the release", case=False)
    p.add_argument("artikel")
    p.add_argument("--alles", action="store_true", help="also the places unchanged since the last reading")
    p.add_argument("--urteile", metavar="DATEI", help="file these verdicts; needs --artikel-version")
    p.add_argument("--artikel-version", type=int, help="with --urteile: the version that was read")
    return parser


def _text(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        raise lesung.ReadingError(f"{Path(path).name} ist nicht lesbar") from None


def _entries(path: str) -> list:
    try:
        return json.loads(_text(path))
    except (ValueError, RecursionError) as error:
        line = f" (Zeile {error.lineno})" if isinstance(error, json.JSONDecodeError) else ""
        raise lesung.ReadingError(f"{Path(path).name} ist kein gültiges JSON{line}") from None


def main(argv=None) -> int:
    return cli_common.run(_main, argv)


def _main(argv) -> int:
    args = build_parser().parse_args(argv)
    try:
        operations = set(READ_OPERATIONS) | {Operation.REFERENCE, Operation.EXTERNAL_PROCESS}
        if not args.extern_erlauben:    # every command here decides per document whether an external model may have it
            raise lesung.ReadingError("diese Kommandos brauchen --extern-erlauben: Was sie lesen, geht an eine externe KI")
        ctx = cli_common.context(args.store, args.workspace)
        knowledge = KnowledgeStore(ctx, cli_common.operator_authority(args.actor, operations))
        orders = lesung_ablage.Orders(knowledge, lesung_ablage.beside(ctx.root)) \
            if args.command in ("auftraege", "gesetze", "stand", "abgeben") else None
        if args.command == "gesetze":
            return _picked(knowledge, orders)
        if args.command == "auftraege":
            return _waiting(orders)
        if args.command == "stand":
            orders.step(args.auftrag, args.schritt)
            return cli_common.OK
        if args.command == "zitate":
            return _quotes(knowledge, args)
        if args.command == "artikel":
            return _article(knowledge, args)
        if args.command == "gegenpruefung":
            return _checked(knowledge, args)
        reading = lesung.Reading(knowledge, args.case)
        if args.command == "abgeben":
            print(orders.deliver(args.auftrag, reading, _entries(args.datei), _text(args.text), stand=args.stand,
                                 tools=TOOLS, version=args.artikel_version))
            return cli_common.OK
        return _run(reading, args)
    except (lesung.ReadingError, KnowledgeError, CaseError, source_text.OriginalError, ScopeError, StoreError) as error:
        print("Fehler: " + messages.german(str(error)), file=sys.stderr)
        return cli_common.USAGE


def _picked(knowledge: KnowledgeStore, orders: lesung_ablage.Orders) -> int:
    orders._level()     # a stricter workspace hands nothing to a session
    rows = Laws(Articles(knowledge), lesung_ablage.beside(knowledge.ctx.root).parent).picked()
    print("\n".join(f"{row['id']}  {row['titel']}" for row in rows) or "Kein Gesetz ist zum Auswerten ausgewählt.")
    return cli_common.OK


def _quotes(knowledge: KnowledgeStore, args) -> int:
    if args.speichern != (args.artikel_version is not None):
        raise lesung.ReadingError("zum Speichern gehören --speichern und --artikel-version zusammen")
    notes = flownotes.Notes(knowledge, args.artikel, case=args.case)
    items = notes.look_up(flownotes.items_of(_entries(args.datei)), actor=args.actor)
    answer = notes.hand_out(notes.report(items))        # before anything is stored
    if args.speichern:
        saved = notes.save(items, basis=args.artikel_version, actor=args.actor)
        answer += "Nichts Neues: Diese Zitate hängen schon an ihren Fußnoten.\n" if saved.get("unchanged") else \
            f"Gespeichert als Version {saved['number']}. Der Text ist derselbe, freigegeben ist sie noch nicht. {UNCHECKED}\n"
    print(answer, end="")
    return cli_common.INTEGRITY if any(item.said for item in items) else cli_common.OK


def _article(knowledge: KnowledgeStore, args) -> int:
    if args.artikel_version is not None and not args.speichern:
        raise lesung.ReadingError("--artikel-version gehört zu --speichern")
    build = flowbuild.Build(knowledge, args.artikel, _text(args.entwurf), flowbuild.plan_of(_entries(args.belege)),
                            case=args.case, form=args.form)
    build.look(actor=args.actor)
    answer = build.hand_out(build.report())             # before anything is stored
    if args.speichern and not build.problems:
        saved = build.save(basis=args.artikel_version, actor=args.actor, tools=TOOLS)
        answer += "Nichts Neues: Der Artikel steht schon genau so da.\n" if saved.get("unchanged") else \
            f"Gespeichert als Version {saved['number']}. Freigegeben ist sie noch nicht. {UNCHECKED}\n"
    print(answer, end="")
    return cli_common.INTEGRITY if build.problems else cli_common.OK


def _checked(knowledge: KnowledgeStore, args) -> int:
    if (args.urteile is None) != (args.artikel_version is None):
        raise lesung.ReadingError("zum Speichern gehören --urteile und --artikel-version zusammen")
    checks = flowcheck.Checks(Articles(knowledge), lesung_ablage.beside(knowledge.ctx.root).parent)
    print(checks.listing(args.artikel, everything=args.alles) if args.urteile is None else
          checks.save(args.artikel, _entries(args.urteile), basis=args.artikel_version, actor=args.actor), end="")
    return cli_common.OK


def _waiting(orders: lesung_ablage.Orders) -> int:
    """Every order without a result, and every one whose article went on since its result. One that may not go out is named by its id only."""
    found, lost = orders.all()
    waiting, refused = [], 0
    for order in found:
        try:
            if order["stand"] not in ("fertig", "zurueckgezogen") or orders.outdated(order):
                waiting.append(order)
        except lesung.ReadingError:         # a damaged result; the page of the order says so
            lost += 1
    for order in reversed(waiting):         # the oldest first
        try:
            print(orders.hand_out(order["id"]), end="")
        except (lesung.ReadingError, KnowledgeError, CaseError, StoreError, ScopeError) as error:
            refused += 1
            print(f"Auftrag {order['id']}: nicht ausgegeben: {messages.german(str(error))}", file=sys.stderr)
    if not waiting:
        print("Kein Auftrag im Briefkasten.")
    if lost:
        print(f"{lost} Ordner im Briefkasten nicht lesbar", file=sys.stderr)
    return cli_common.INTEGRITY if refused or lost else cli_common.OK


def _run(reading: lesung.Reading, args) -> int:
    if args.command == "bestand":
        print(reading.listing(), end="")
    elif args.command == "suchen":
        print(reading.search(args.wort, all_words=args.alle, only=args.nur, role=args.rolle, limit=args.hoechstens),
              end="")
    elif args.command == "lesen":
        print(reading.read(args.stelle), end="")
    elif args.command == "pruefen":
        problems, answer = reading.check(_entries(args.datei))
        print(answer, end="")
        return cli_common.INTEGRITY if problems else cli_common.OK
    elif args.command == "zusammenfuehren":
        lists = [_entries(path) for path in args.datei]
        for entries in lists:
            reading.sound(entries)
        entries = lesung.merged(lists)
        problems, answer = reading.check(entries)
        print(json.dumps(entries, ensure_ascii=False, indent=1))
        for numbers in lesung.doubles(entries):
            print("Dasselbe Zitat in Nr. " + ", ".join(map(str, numbers)), file=sys.stderr)
        print(answer, end="", file=sys.stderr)
        return cli_common.INTEGRITY if problems else cli_common.OK
    elif args.command == "detail":
        print(lesung_bericht.detail(reading, _entries(args.datei), title=args.titel, stand=args.stand, tools=TOOLS,
                                    note=args.hinweis),
              end="")
    elif args.command == "lesefassung":
        print(lesung_bericht.lesefassung(reading, _entries(args.datei), _text(args.text), stand=args.stand,
                                         tools=TOOLS), end="")
    return cli_common.OK


if __name__ == "__main__":
    sys.exit(main())
