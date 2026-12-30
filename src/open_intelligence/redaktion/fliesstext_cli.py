"""Flowing text with locked quotes on the command line (ADR-082): the stub, the verbatim claims that can be
offered, the writer and the checker with a model, and the decision on each proposal.

    python -m open_intelligence.redaktion.fliesstext_cli KOMMANDO … --store BESTAND --workspace NAME --actor NAME

    anlegen KURZNAME --title TEXT --form FORM         a flowing text that holds its title only
    zitat-anlegen --case FALL --doc S1 --quote TEXT   a verbatim claim from a quote of a document of the case
    zitate --case FALL                                the verbatim claims of the case that can be offered
    schreiben KURZNAME (--anweisung TEXT | --anweisung-datei DATEI) [--zitat N]… [--passage N]
              [--hoechstens-usd BETRAG] [--extern-erlauben] [--schaetzen]
    pruefen KURZNAME [--hoechstens-usd BETRAG] [--extern-erlauben] [--schaetzen]
    vorschlaege KURZNAME                              proposals and hints with their decision
    uebernehmen NUMMER | ablehnen NUMMER              decide one proposal or hint
    zeigen KURZNAME                                   the latest version, passage by passage

A thin adapter: every rule is in ``knowledge.flowroles``, ``knowledge.flowcost``, ``knowledge.articles`` and the
guard of the model adapter. ``--schaetzen`` sends nothing and says what would go to whom and what it could cost at
most. ``--extern-erlauben`` is the operator's consent for this one order to a model outside this machine; an
order there also needs ``--hoechstens-usd`` (an amount with a comma or a point). Options are written in full: no
shortened option is taken, so that neither the consent nor the estimate is given by a few letters. The model is read from the environment (``ModelConfig.from_env``);
the key is taken out of the environment of this process as soon as it is read, and is never printed.

``scripts/fliesstext.sh`` calls this module with the settings of ``scripts/claude-schluessel.sh``. It only reads
the file of an instruction and prints.
"""

from __future__ import annotations

import argparse
import os
import re
from pathlib import Path
import sys

from open_intelligence import cli_common
from open_intelligence.ai.model import ModelConfig, ModelError
from open_intelligence.cases.store import CaseError
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import ScopeError
from open_intelligence.documents import source_text
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge import flowroles, flowtext
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.store import READ_OPERATIONS, KnowledgeError, KnowledgeStore
from open_intelligence.redaktion import messages

HIDDEN = knowledge_cli.HIDDEN
MODEL_COMMANDS = ("schreiben", "pruefen")
KEY_VARIABLE = "OI_MODEL_API_KEY"


class _Parser(argparse.ArgumentParser):
    """Takes no shortened option (``--e`` is not the consent ``--extern-erlauben``, ``--schaetz`` not the
    estimate), and says in German what is wrong with a command. Its commands are parsers of this class."""

    def __init__(self, *args, **kwargs):
        kwargs["allow_abbrev"] = False
        super().__init__(*args, **kwargs)

    def error(self, message):
        self.exit(cli_common.USAGE, f"Fehler: {messages.flow_usage(message)}\n"
                                    "Die Hilfe zeigt jedes Kommando mit --help.\n")


_AMOUNT = re.compile(r"[0-9]+(?:[.,][0-9]+)?")


def _amount(text: str) -> float:
    """An amount as a person writes it, with a comma or a point (the estimate shows it with a comma)."""
    if not _AMOUNT.fullmatch(text):
        raise argparse.ArgumentTypeError("ein Betrag in US-Dollar, zum Beispiel 0,50")
    return float(text.replace(",", "."))


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="python -m open_intelligence.redaktion.fliesstext_cli", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("anlegen", help="create a flowing text that holds its title only")
    p.add_argument("slug", metavar="KURZNAME")
    p.add_argument("--title", required=True)
    p.add_argument("--form", required=True, choices=flowtext.FORMS)
    cli_common.add_common(p)

    p = sub.add_parser("zitat-anlegen", help="a verbatim claim from a quote of a document of a case")
    p.add_argument("--case", required=True)
    p.add_argument("--doc", required=True, help="document key of the case (S1, T2 …)")
    p.add_argument("--quote", required=True)
    cli_common.add_common(p)

    p = sub.add_parser("zitate", help="the verbatim claims of a case that can be offered to the writer")
    p.add_argument("--case", required=True)
    cli_common.add_common(p)

    p = sub.add_parser("schreiben", help="ask the model to write; its answer becomes a proposal")
    p.add_argument("slug", metavar="KURZNAME")
    instruction = p.add_mutually_exclusive_group(required=True)
    instruction.add_argument("--anweisung", metavar="TEXT")
    instruction.add_argument("--anweisung-datei", dest="anweisung_datei", metavar="DATEI")
    p.add_argument("--zitat", type=int, action="append", default=[], metavar="N",
                   help="number of a verbatim claim the writer may cite (repeatable)")
    p.add_argument("--passage", type=int, metavar="N", help="write this passage anew (default: the first draft)")
    _order(p)

    p = sub.add_parser("pruefen", help="ask the model to check the draft; each hint becomes a proposal")
    p.add_argument("slug", metavar="KURZNAME")
    _order(p)

    p = sub.add_parser("vorschlaege", help="proposals and hints of a flowing text with their decision")
    p.add_argument("slug", metavar="KURZNAME")
    cli_common.add_common(p)

    for name, help_text in (("uebernehmen", "adopt a proposal or hint (a new version)"),
                            ("ablehnen", "reject a proposal or leave a hint as it is")):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("proposal", type=int, metavar="NUMMER")
        p.add_argument("--basis-version", type=int, dest="basis_version",
                       help="version the change is made on; refused if the text is at another")
        cli_common.add_common(p)

    p = sub.add_parser("zeigen", help="the latest version, passage by passage")
    p.add_argument("slug", metavar="KURZNAME")
    cli_common.add_common(p)
    return parser


def _order(p) -> None:
    """What every order to a model takes."""
    p.add_argument("--hoechstens-usd", type=_amount, dest="hoechstens_usd", metavar="BETRAG",
                   help="the most this order may cost, in US dollars; needed for a model outside this machine")
    p.add_argument("--extern-erlauben", action="store_true", dest="extern_erlauben",
                   help="your consent for this one order to a model outside this machine")
    p.add_argument("--schaetzen", action="store_true", help="send nothing; say what would go to whom and the "
                                                            "upper bound of its cost")
    cli_common.add_common(p)


def main(argv=None) -> int:
    return cli_common.run(_main, argv)


def _fail(text: str, code: int) -> int:
    print(text, file=sys.stderr)
    return code


def _main(argv) -> int:
    args = build_parser().parse_args(argv)
    try:
        operations = set(READ_OPERATIONS)
        if args.command in MODEL_COMMANDS and args.extern_erlauben:
            operations.add(Operation.EXTERNAL_PROCESS)      # the consent for this one order, and for no other
        authority = cli_common.operator_authority(args.actor, operations)
        ctx = cli_common.context(args.store, args.workspace)
        store = KnowledgeStore(ctx, authority)
        articles = Articles(store)
        if args.command in MODEL_COMMANDS:
            return _model(articles, args)
        return _plain(ctx, store, articles, args)
    except (KnowledgeError, CaseError, source_text.OriginalError, ScopeError, StoreError) as error:
        return _fail("Fehler: " + messages.german(str(error)), cli_common.USAGE)


def _plain(ctx, store, articles: Articles, args) -> int:
    command = args.command
    if command == "anlegen":
        articles.create(args.slug, title=args.title, actor=args.actor, flow=args.form)
        knowledge_cli._print(args, {"slug": args.slug, "form": args.form},
                             [f"Fließtext {args.slug} angelegt (Form {args.form}); er besteht bisher nur aus seinem "
                              "Titel."])
    elif command == "zitat-anlegen":
        item = knowledge_cli._doc(ctx, args.case, args.doc)
        made = store.add_verbatim_claim(sha256=item["sha256"], pointer=item.get("json_pointer", ""),
                                        quote=args.quote, actor=args.actor, case=args.case)
        knowledge_cli._print(args, made, [f"Wörtliche Aussage A{made['claim']} angelegt; das Zitat steht so im "
                                          "gespeicherten Text."])
    elif command == "zitate":
        rows = articles.offerable(args.case)
        lines = []
        for row in rows:
            text = HIDDEN if row["text"] is None else " ".join(row["text"].split())
            if row["problem"] is not None:
                lines.append(f"A{row['claim']}: nicht anbietbar: {messages.german(row['problem'])}")
            elif row["external"] is not None:
                lines += [f"A{row['claim']}: {text}",
                          "  Nur für ein Modell auf diesem Rechner, nicht für eines außerhalb: "
                          + messages.german(row["external"])]
            else:
                lines.append(f"A{row['claim']}: {text}")
        knowledge_cli._print(args, rows, lines or [f"Der Fall {args.case} hat keine wörtlichen Aussagen."])
    elif command == "vorschlaege":
        proposals, hints = articles.proposals(args.slug), articles.hints(args.slug)
        knowledge_cli._print(args, {"proposals": proposals, "hints": hints},
                             messages.flow_proposal_lines(proposals, hints))
    elif command in ("uebernehmen", "ablehnen"):
        done = articles.decide(args.proposal, adopt=command == "uebernehmen", actor=args.actor,
                               basis=args.basis_version)
        knowledge_cli._print(args, done, [messages.flow_decision_line(done)])
    elif command == "zeigen":
        version, passages = articles.shown(args.slug)
        if version is None:
            raise KnowledgeError(f"article {args.slug} has no version")
        lines = [f"{args.slug}, Version {version['number']} ({messages.STATUS.get(version['status'], version['status'])})"]
        lines += [f"[{p['position']}] {HIDDEN if p['hidden'] or p['text'] is None else p['text']}" for p in passages]
        knowledge_cli._print(args, {"version": version["number"], "status": version["status"],
                                    "passages": [{"position": p["position"], "kind": p["kind"],
                                                  "text": None if p["hidden"] else p["text"]} for p in passages]},
                             lines)
    return cli_common.OK


def _model(articles: Articles, args) -> int:
    """``schreiben`` and ``pruefen``: the model of the environment, the order, and what it says."""
    print(f"Bestand: {Path(args.store).resolve()}, Arbeitsbereich: {args.workspace or 'öffentlicher Bereich'}",
          file=sys.stderr if args.json else sys.stdout)
    try:
        config = ModelConfig.from_env()
    except ModelError as error:
        return _fail(f"Das Modell ist nicht eingerichtet: {messages.german(str(error))} Rufe "
                     "scripts/claude-schluessel.sh auf.", cli_common.USAGE)
    finally:
        os.environ.pop(KEY_VARIABLE, None)      # the key lives in the configuration of this one order only
    try:
        if args.command == "schreiben":
            instruction = args.anweisung
            if instruction is None:
                try:
                    instruction = knowledge_cli._read_file(args.anweisung_datei).decode("utf-8").strip()
                except UnicodeDecodeError:
                    raise KnowledgeError(f"{args.anweisung_datei}: the instruction is no UTF-8 text") from None
            result = flowroles.write_draft(articles, args.slug, config, actor=args.actor, instruction=instruction,
                                           offered=args.zitat, position=args.passage,
                                           limit_usd=args.hoechstens_usd, estimate_only=args.schaetzen)
        else:
            result = flowroles.check_draft(articles, args.slug, config, actor=args.actor,
                                           limit_usd=args.hoechstens_usd, estimate_only=args.schaetzen)
    except flowroles.FlowRunError as error:
        print("Fehler: " + messages.german(str(error)), file=sys.stderr)
        if error.kind == "not_sent":
            return cli_common.USAGE
        cost = None
        if error.run is not None:
            try:
                cost = flowroles.run_cost(articles, error.run)
            except (KnowledgeError, StoreError, ValueError):
                cost = None
        if cost is not None and cost["tokens"]["input"] is not None:
            print(messages.flow_cost_line(cost["tokens"], cost["cost_usd"]), file=sys.stderr)
        else:
            print(messages.FLOW_COST_NOT_REPORTED, file=sys.stderr)
        return cli_common.FAILED
    if args.schaetzen:
        knowledge_cli._print(args, result, messages.flow_estimate_lines(result))
    else:
        knowledge_cli._print(args, result, messages.flow_run_lines(result))
    return cli_common.OK


if __name__ == "__main__":
    sys.exit(main())
