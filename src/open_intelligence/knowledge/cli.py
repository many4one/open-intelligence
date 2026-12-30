"""``knowledge``: claims with evidence and reviews, knowledge entries and links (ADR-068).

    open-intelligence knowledge entry add --kind organisation --identity lobbyregister:R000123 --title BVI
    open-intelligence knowledge entry list | entry show ID-OR-IDENTITY
    open-intelligence knowledge claim add --text TEXT --kind KIND [--case NAME] [--supersedes ID]
    open-intelligence knowledge claim list [--case NAME]
    open-intelligence knowledge claim typed-sources
    open-intelligence knowledge evidence add CLAIM (--doc S16 [--case NAME] | --sha256 HASH [--pointer /p])
                                       --quote TEXT [--direction supports|contradicts|context] [--replaces ID]
    open-intelligence knowledge evidence history CLAIM (--recompute | --result ergebnis.json) --vorschrift "EStG § 10a"
                                       --fassung T6
    open-intelligence knowledge assess CLAIM --decision DECISION --note REASON --state N [--stage support|corroboration]
                                       [--replacement ID]
    open-intelligence knowledge link claim:3 concerns entry:lobbyregister:R000123 [--basis ID] [--note TEXT]
    open-intelligence knowledge unlink LINK --reason TEXT
    open-intelligence knowledge show CLAIM [--verify]
    open-intelligence knowledge claim release CLAIM
    open-intelligence knowledge claim end-supersession --claim OLD --successor NEW --reason CODE
    open-intelligence knowledge block claim|evidence|text_version|history_ref|entry ID --reason CODE [--delete]
    open-intelligence knowledge prune [--apply]
    open-intelligence knowledge migrate | verify [--documents-index] | compact
    open-intelligence knowledge text list SHA256 | prepare SHA256 [--pointer /p]
    open-intelligence knowledge text check (SHA256 | --all)
    open-intelligence knowledge text repair TEXT-VERSION
    open-intelligence knowledge text renew SHA256 [--pointer /p] [--yes]
    open-intelligence knowledge article create SLUG --title TEXT [--kind artikel|dossier|kapitel|notiz]
    open-intelligence knowledge article import FILE.md --slug SLUG [--tools "Claude (Anthropic)"]
    open-intelligence knowledge article save SLUG FILE.md | list | show SLUG [--version N] | passages SLUG
    open-intelligence knowledge article review SLUG POSITION [--asserts-fact] --basis BASIS --result ok|change [--note]
    open-intelligence knowledge article problems SLUG | approval SLUG
    open-intelligence knowledge article status SLUG draft|in_review|withdrawn [--note]
    open-intelligence knowledge article status SLUG approved --purpose "Weitergabe an …" [--note]
    open-intelligence knowledge article comment SLUG TEXT [--position N] | resolve COMMENT | comments SLUG
    open-intelligence knowledge article diff SLUG A B | restore SLUG N | export SLUG --out FILE.md [--with-comments]
    open-intelligence knowledge article propose SLUG POSITION TEXT | proposals SLUG | adopt PROPOSAL | reject PROPOSAL
    open-intelligence knowledge article preview SLUG --out FILE.html [--version N]
    open-intelligence knowledge article preflight SLUG --purpose TEXT [--case NAME] [--version N]
    open-intelligence knowledge article release SLUG --purpose TEXT --out DIR [--case NAME] [--version N]
    open-intelligence knowledge article exports [SLUG]
    open-intelligence knowledge collection create SLUG --title TEXT --kind dossier|buch
    open-intelligence knowledge collection save SLUG --part ARTICLE[:VERSION] … | list | show SLUG | problems SLUG
    open-intelligence knowledge collection approve SLUG --purpose TEXT | withdraw SLUG --note TEXT | approval SLUG
    open-intelligence knowledge collection preflight SLUG --purpose TEXT | release SLUG --purpose TEXT --out DIR
    open-intelligence knowledge collection exports [SLUG]
    open-intelligence knowledge claim-index
    open-intelligence knowledge research release --workspaces A,B --purpose TEXT --valid-until YYYY-MM-DD [--person NAME]
    open-intelligence knowledge research releases | revoke RELEASE --reason TEXT
    open-intelligence knowledge research documents QUERY [--mode words|semantic|hybrid] [--phrase] [--model-dir D]
    open-intelligence knowledge research claims [QUERY] [--topic NAME]

``--doc`` names a document as the case pages do (S1 … sources, T1 … versions, in the order of
``case order``). ``--state`` is the evidence state shown by ``show``: an assessment is accepted only
for the current one. A history reference from ``--result`` is unchecked until ``show --verify``
computes the case again and finds the same finding; ``--recompute`` computes it at once. Every command
takes --actor, --store and --workspace.

``research``: the personal research view (C1.4). It searches the workspace given with ``--workspace``, the
public area and, only with a valid research release for ``--actor`` that names that workspace, the other
workspaces of the release. A release is the operator's explicit decision; it permits reading in this view and
nothing else. ``claim-index`` builds the derived index the search in claims uses.
"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from open_intelligence import cli_common
from open_intelligence.cases.store import CaseError, CaseStore
from open_intelligence.comparison import run as comparison
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import ScopeError
from open_intelligence.documents import source_text
from open_intelligence.documents.index import QueryError
from open_intelligence.knowledge.articles import BASES, KINDS, Articles, front_matter, tools_given
from open_intelligence.knowledge.collections import Collections
from open_intelligence.knowledge.export import ExportError, Exporter, export_state
from open_intelligence.knowledge import texts
from open_intelligence.knowledge.labels import (SUPERSESSION_END_REASONS as END_REASON_NAMES, TODAY, state_name,
                                                supersession_end_line, supersession_ended, superseded_now, ways_text,
                                                deletion_notes)
from open_intelligence.knowledge.store import (BLOCK_TARGETS, CLAIM_KINDS, COLLECTION_KINDS, DIRECTIONS, ENTRY_KINDS,
                                               READ_OPERATIONS,
                                               PERSON_RENDERINGS, REASONS, RELATIONS, STAGES,
                                               SUPERSESSION_END_REASONS, KnowledgeError,
                                               KnowledgeStore, TextNotRestorable, row_number)

HIDDEN = "[gesperrt]"


def _common(parser):
    cli_common.add_common(parser)


def _seen(parser):
    """The version the change is made on (0: none yet); refused, and nothing stored, if the article is at
    another version by then (checked in the same transaction as the change, as in the Redaktion)."""
    parser.add_argument("--basis-version", type=int, dest="basis_version",
                        help="version the change is made on (0: none yet); refused if the article is at another")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="open-intelligence knowledge", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="action", required=True)

    entry = sub.add_parser("entry", help="knowledge entries").add_subparsers(dest="what", required=True)
    p = entry.add_parser("add", help="add a knowledge entry")
    p.add_argument("--kind", required=True, choices=ENTRY_KINDS)
    p.add_argument("--identity", required=True, help="scheme:value, e.g. lobbyregister:R000123, vorschrift:EStG § 10a")
    p.add_argument("--title", required=True)
    _common(p)
    _common(entry.add_parser("list", help="list knowledge entries"))
    p = entry.add_parser("show", help="an entry with its claims, cases and contradictions")
    p.add_argument("entry", help="id or identity")
    _common(p)

    claim = sub.add_parser("claim", help="claims").add_subparsers(dest="what", required=True)
    p = claim.add_parser("add", help="add a claim (a person's)")
    p.add_argument("--text", required=True)
    p.add_argument("--kind", required=True, choices=CLAIM_KINDS)
    p.add_argument("--rendering", required=True, choices=PERSON_RENDERINGS,
                   help="how the claim renders its source; every one needs a person's decision (a verbatim claim "
                        "is made from a quote, not typed)")
    p.add_argument("--case", default="", help="case the claim belongs to")
    p.add_argument("--supersedes", type=int, help="claim this one corrects")
    _common(p)
    p = claim.add_parser("release", help="show a claim's text again: it repeats nothing of its withdrawn or "
                                         "blocked evidence (your decision, recorded)")
    p.add_argument("claim", type=int)
    p.add_argument("--note", required=True, help="why the text repeats nothing protected (recorded)")
    _common(p)
    p = claim.add_parser("end-supersession", help="end the replacement of a claim by its corrected version: the "
                                                  "old claim is not replaced by it any more and must be reviewed "
                                                  "anew (your decision, recorded with its reason)")
    p.add_argument("--claim", type=int, required=True, help="the claim that was corrected")
    p.add_argument("--successor", type=int, required=True, help="its corrected version")
    p.add_argument("--reason", required=True, choices=SUPERSESSION_END_REASONS,
                   help="reason code: " + ", ".join(f"{k} ({END_REASON_NAMES[k]})" for k in SUPERSESSION_END_REASONS))
    _common(p)
    p = claim.add_parser("list", help="list claims with their status")
    p.add_argument("--case")
    _common(p)
    _common(claim.add_parser("typed-sources", help="the verbatim claims whose stored source attribution („Laut …“) "
                                                   "differs from the one a new claim gets now (only what a source "
                                                   "delivered); reads only, changes nothing"))

    evidence = sub.add_parser("evidence", help="evidence").add_subparsers(dest="what", required=True)
    p = evidence.add_parser("add", help="quote evidence from a stored original")
    p.add_argument("claim", type=int)
    where = p.add_mutually_exclusive_group(required=True)
    where.add_argument("--doc", help="document key of the case (S1, T2 …)")
    where.add_argument("--sha256", help="SHA-256 (or prefix) of a stored original")
    p.add_argument("--case", help="case for --doc (default: the claim's case)")
    p.add_argument("--pointer", default="", help="with --sha256: JSON pointer of a text field")
    p.add_argument("--quote", required=True)
    p.add_argument("--direction", default="supports", choices=DIRECTIONS)
    p.add_argument("--replaces", type=int, help="active evidence this one replaces")
    _common(p)
    p = evidence.add_parser("history", help="evidence from a computed Verlauf of the claim's case")
    p.add_argument("claim", type=int)
    basis = p.add_mutually_exclusive_group(required=True)
    basis.add_argument("--recompute", action="store_true", help="compute the case now (checked at once)")
    basis.add_argument("--result", help="ergebnis.json of case compare (unchecked until show --verify)")
    p.add_argument("--vorschrift", required=True, help='e.g. "EStG § 10a" or "Artikel 1 § 5"')
    p.add_argument("--fassung", required=True, help="document key of the Fassung in that result (T1 …)")
    p.add_argument("--direction", default="supports", choices=DIRECTIONS)
    p.add_argument("--replaces", type=int)
    _common(p)

    article = sub.add_parser("article", help="articles: versions, passages, reviews, comments, status") \
        .add_subparsers(dest="what", required=True)
    p = article.add_parser("create", help="create an article")
    p.add_argument("slug")
    p.add_argument("--title", required=True)
    p.add_argument("--kind", default="artikel", choices=KINDS)
    _common(p)
    p = article.add_parser("import", help="import a Markdown file as a new version (the file is not changed)")
    p.add_argument("file")
    p.add_argument("--slug", required=True)
    p.add_argument("--tools", default="", help="tools used, e.g. 'ChatGPT' (default: the file's Hilfsmittel line)")
    p.add_argument("--kind", default="artikel", choices=KINDS)
    _common(p)
    p = article.add_parser("save", help="save a Markdown file as the next version")
    p.add_argument("slug")
    p.add_argument("file")
    p.add_argument("--tools", default="",
                   help="tools used (default: the file's Hilfsmittel line, else the latest version's; "
                        "'Hilfsmittel: keine angegeben' in the file clears them)")
    _seen(p)
    _common(p)
    _common(article.add_parser("list", help="list articles"))
    p = article.add_parser("show", help="a version with its status")
    p.add_argument("slug")
    p.add_argument("--version", type=int)
    _common(p)
    for name, help_text in (("passages", "the passages of a version with their review"),
                            ("problems", "what stands in the way of approving the latest version"),
                            ("comments", "the comments of an article"),
                            ("approval", "the approvals of a version (per purpose) and whether they hold today"),
                            ("proposals", "the text proposals of an article")):
        p = article.add_parser(name, help=help_text)
        p.add_argument("slug")
        p.add_argument("--version", type=int)
        _common(p)
    p = article.add_parser("review", help="review one passage of the latest version")
    p.add_argument("slug")
    p.add_argument("position", type=int)
    p.add_argument("--asserts-fact", action="store_true", help="the passage states something checkable")
    p.add_argument("--basis", required=True, choices=BASES)
    p.add_argument("--result", required=True, choices=("ok", "change"))
    p.add_argument("--note", default="")
    _seen(p)
    _common(p)
    p = article.add_parser("status", help="move the latest version to a status")
    p.add_argument("slug")
    p.add_argument("to", choices=("draft", "in_review", "approved", "withdrawn"))
    p.add_argument("--note", default="")
    p.add_argument("--purpose", default="", help="with approved: what the version is approved for")
    p.add_argument("--case", help="with approved: the case the source marks refer to (default: the cited claims' case)")
    _seen(p)
    _common(p)
    p = article.add_parser("comment", help="comment on the latest version (or one passage of it)")
    p.add_argument("slug")
    p.add_argument("text")
    p.add_argument("--position", type=int)
    _seen(p)
    _common(p)
    p = article.add_parser("resolve", help="mark a comment as resolved")
    p.add_argument("comment", type=int)
    p.add_argument("--note", default="")
    _common(p)
    p = article.add_parser("diff", help="compare two versions passage by passage")
    p.add_argument("slug")
    p.add_argument("a", type=int)
    p.add_argument("b", type=int)
    _common(p)
    p = article.add_parser("restore", help="save the text of an earlier version as a new version")
    p.add_argument("slug")
    p.add_argument("number", type=int)
    _seen(p)
    _common(p)
    p = article.add_parser("export", help="write a version as an editable Markdown file")
    p.add_argument("slug")
    p.add_argument("--out", required=True)
    p.add_argument("--version", type=int)
    p.add_argument("--with-comments", action="store_true")
    _common(p)
    p = article.add_parser("propose", help="propose a new wording of one passage (changes nothing yet)")
    p.add_argument("slug")
    p.add_argument("position", type=int)
    p.add_argument("text")
    _seen(p)
    _common(p)
    for name in ("adopt", "reject"):
        p = article.add_parser(name, help=f"{name} a proposal")
        p.add_argument("proposal", type=int)
        _seen(p)
        _common(p)
    p = article.add_parser("preview", help="write the page as it would look, marked as a preview (not a release)")
    p.add_argument("slug")
    p.add_argument("--out", required=True, help="HTML file; the KERN files are written next to it")
    p.add_argument("--version", type=int)
    _common(p)
    for name, help_text in (("preflight", "check now whether a released export would be possible"),
                            ("release", "write the released export of an approved version for its purpose")):
        p = article.add_parser(name, help=help_text)
        p.add_argument("slug")
        p.add_argument("--purpose", required=True, help="the purpose the version was approved for")
        p.add_argument("--case", help="case the source marks refer to (default: the case of the cited claims)")
        p.add_argument("--version", type=int)
        if name == "release":
            p.add_argument("--out", required=True, help="new or empty folder outside the store")
        _common(p)
    p = article.add_parser("exports", help="released exports and whether they still hold")
    p.add_argument("slug", nargs="?")
    _common(p)

    p = sub.add_parser("assess", help="record a person's assessment of a claim in its current evidence state")
    p.add_argument("claim", type=int)
    p.add_argument("--decision", required=True, choices=sorted({d for ds in STAGES.values() for d in ds}))
    p.add_argument("--note", required=True, help="the reason, recorded with the decision")
    p.add_argument("--state", required=True, type=int, help="evidence state number the decision is about")
    p.add_argument("--stage", default="support", choices=tuple(STAGES))
    p.add_argument("--replacement", type=int, help="with --decision corrected: the claim that supersedes it")
    _common(p)

    p = sub.add_parser("link", help="link two things (claim:ID, entry:ID-OR-IDENTITY, case:NAME, original:SHA256, "
                                    "history_ref:ID)")
    p.add_argument("source")
    p.add_argument("relation", choices=RELATIONS)
    p.add_argument("target")
    p.add_argument("--basis", type=int, help="claim the link rests on")
    p.add_argument("--note", default="")
    _common(p)
    p = sub.add_parser("unlink", help="remove a link (recorded)")
    p.add_argument("link", type=int)
    p.add_argument("--reason", required=True)
    _common(p)

    p = sub.add_parser("show", help="a claim with evidence, states, assessments and status")
    p.add_argument("claim", type=int)
    p.add_argument("--verify", action="store_true",
                   help="check the evidence again (history references: the case is computed again) and record it")
    _common(p)

    p = sub.add_parser("block", help="block (or with --delete delete) a claim, evidence, text version, history "
                                     "reference or entry")
    p.add_argument("kind", choices=BLOCK_TARGETS)
    p.add_argument("id", type=int)
    p.add_argument("--reason", required=True, choices=tuple(REASONS),
                   help="ground code: " + ", ".join(f"{k} ({v})" for k, v in REASONS.items()))
    p.add_argument("--delete", action="store_true", help="also remove the content; a tombstone remains")
    _common(p)
    p = sub.add_parser("migrate", help="bring the knowledge database to the current schema and check that "
                                       "no row or value was lost (row counts and checksums before and after)")
    _common(p)
    p = sub.add_parser("verify", help="check the erasure records of the knowledge database: triggers present "
                                      "and unchanged, no open record, every erased hash by its table's rule; "
                                      "and the file of every text version (missing, a link, another SHA-256). "
                                      "Reports only, repairs nothing ('knowledge text repair' writes a "
                                      "text file again)")
    p.add_argument("--documents-index", action="store_true", dest="documents_index",
                   help="also check the content of the document index (documents.sqlite3) for damage; takes minutes "
                        "at many documents, and writers of the index wait meanwhile")
    _common(p)
    p = sub.add_parser("compact", help="Verdichten: schreibt jede Datenbank des Bereichs neu (VACUUM), damit nichts "
                                       "Gelöschtes im freien Platz der Dateien bleibt; im öffentlichen Bereich auch "
                                       "die der Arbeitsbereiche, mit --workspace nur dessen eigene",
                       description="Schreibt jede Datenbank des Bereichs neu (VACUUM), damit keine Teile "
                                   "gelöschter Texte im freien Platz der Dateien bleiben. Ändert keinen Inhalt. Lehnt "
                                   "ab, solange eine Löschung läuft oder offen ist oder ein anderes Programm schreibt, "
                                   "und wenn der freie Platz fehlt (etwa zweimal die Größe der Datei). Sperrt jede "
                                   "Datenbank, solange sie neu geschrieben wird (beim Dokumentindex mit vielen "
                                   "Dokumenten Minuten).")
    _common(p)
    text = sub.add_parser("text", help="text versions: the stored text a quote from an original is checked in") \
        .add_subparsers(dest="what", required=True)
    p = text.add_parser("list", help="the text versions of an original (superseded: made the way no longer used, "
                                     "e.g. the page source of an HTML page; its quotes stay valid)")
    p.add_argument("sha256", help="SHA-256 of the original (or an unambiguous prefix)")
    _common(p)
    p = text.add_parser("prepare", help="make (or find) the text version of an original as today's extraction gives "
                                        "it; earlier versions and the quotes in them stay as they are")
    p.add_argument("sha256", help="SHA-256 of the original (or an unambiguous prefix)")
    p.add_argument("--pointer", default="", help="JSON pointer of the text field (JSON originals)")
    _common(p)
    p = text.add_parser("check", help="compare the stored text versions with what today's tool extracts: identical, "
                                      "differs, not extractable today, not checked. Reads only, stores nothing and "
                                      "never shows text")
    p.add_argument("sha256", nargs="?", help="SHA-256 of the original (or an unambiguous prefix)")
    p.add_argument("--all", action="store_true", help="every original that has a text version here")
    _common(p)
    p = text.add_parser("repair", help="write the missing or damaged file of a text version again, only if today's "
                                       "extraction gives exactly the stored text (same SHA-256); the text version "
                                       "itself is not changed")
    p.add_argument("version", type=int, help="id of the text version, as 'knowledge verify' and 'text list' name it")
    _common(p)
    p = text.add_parser("renew", help="make today's text version of an original beside the stored one (after the "
                                      "tool changed). Shows what would be made; writes only with --yes. Earlier "
                                      "versions and the quotes in them stay as they are")
    p.add_argument("sha256", help="SHA-256 of the original (or an unambiguous prefix)")
    p.add_argument("--pointer", default="", help="JSON pointer of the text field (JSON originals)")
    p.add_argument("--yes", action="store_true", help="make the text version shown by the preview")
    _common(p)
    p = sub.add_parser("prune", help="list (or --apply: delete) text versions and history references whose original "
                                     "is gone or not permitted")
    p.add_argument("--apply", action="store_true")
    _common(p)
    share = sub.add_parser("share", help="share single claims of this workspace with one other workspace "
                                         "(ADR-076): add, list, revoke").add_subparsers(dest="what", required=True)
    p = share.add_parser("add", help="share the named claims, each in its current evidence state; the target "
                                     "reads them here, nothing is copied")
    p.add_argument("claims", nargs="+", type=int, metavar="CLAIM")
    p.add_argument("--to", required=True, dest="target", help="label or id of the target workspace")
    p.add_argument("--purpose", required=True, help="what the claims are shared for (recorded with each)")
    p.add_argument("--carry-protection", action="store_true", dest="carry",
                   help="the explicit decision that this workspace's stricter protection level goes with the "
                        "claims (needed when the target is less strict)")
    _common(p)
    p = share.add_parser("list", help="the shares this workspace gave, with their state now")
    p.add_argument("--claim", type=int)
    _common(p)
    p = share.add_parser("revoke", help="revoke a share (recorded; it holds at the target's next read)")
    p.add_argument("share", help="share id or uid")
    p.add_argument("--reason", required=True)
    _common(p)
    p = sub.add_parser("shared", help="the claims other workspaces shared with this one, read live")
    _common(p)
    basis = sub.add_parser("basis", help="a claim of this workspace on the basis of a claim shared with it "
                                         "(ADR-077): add, list, end").add_subparsers(dest="what", required=True)
    p = basis.add_parser("add", help="name a share as the basis of a claim: the claim depends on it, it is not "
                                     "evidenced by it")
    p.add_argument("claim", type=int)
    p.add_argument("share", help="uid of a share addressed to this workspace (see: knowledge shared)")
    _common(p)
    p = basis.add_parser("list", help="the bases of a claim, with whether each holds now")
    p.add_argument("claim", type=int)
    _common(p)
    p = basis.add_parser("end", help="end a basis (recorded with the reason); the claim is not usable again "
                                     "until a person decides so (basis release)")
    p.add_argument("basis", type=int)
    p.add_argument("--reason", required=True)
    _common(p)
    p = basis.add_parser("release", help="a person's decision that a claim stands without its ended bases, on "
                                         "its own verified evidence and review (recorded with the reason)")
    p.add_argument("claim", type=int)
    p.add_argument("--reason", required=True)
    _common(p)
    collection = sub.add_parser("collection", help="collections (dossier, buch): ordered, immutable article "
                                                   "versions with their own version and approval (ADR-078)") \
        .add_subparsers(dest="what", required=True)
    p = collection.add_parser("create", help="create a collection")
    p.add_argument("slug")
    p.add_argument("--title", required=True)
    p.add_argument("--kind", required=True, choices=COLLECTION_KINDS)
    _common(p)
    p = collection.add_parser("save", help="save a new version: the parts in their order")
    p.add_argument("slug")
    p.add_argument("--part", action="append", required=True, metavar="ARTICLE[:VERSION]", dest="parts",
                   help="an article of this workspace and the number of its version (default: its latest now); "
                        "repeat in the order of the collection")
    p.add_argument("--title")
    _seen(p)
    _common(p)
    _common(collection.add_parser("list", help="list collections"))
    for name, help_text in (("show", "a version with its parts, their state now and later article versions"),
                            ("approval", "the approvals of a version and whether they hold now")):
        p = collection.add_parser(name, help=help_text)
        p.add_argument("slug")
        p.add_argument("--version", type=int)
        _common(p)
    p = collection.add_parser("problems", help="what stands in the way of an approval, read now")
    p.add_argument("slug")
    p.add_argument("--purpose")
    p.add_argument("--version", type=int)
    _common(p)
    p = collection.add_parser("approve", help="approve the latest version for a purpose (every part must be "
                                              "approved for the same purpose)")
    p.add_argument("slug")
    p.add_argument("--purpose", required=True)
    p.add_argument("--note", default="")
    _seen(p)
    _common(p)
    p = collection.add_parser("withdraw", help="withdraw the latest version")
    p.add_argument("slug")
    p.add_argument("--note", required=True)
    _seen(p)
    _common(p)
    for name, help_text in (("preflight", "check now whether a released export would be possible"),
                            ("release", "write the released export of an approved version, whole or not at all")):
        p = collection.add_parser(name, help=help_text)
        p.add_argument("slug")
        p.add_argument("--purpose", required=True)
        p.add_argument("--version", type=int)
        if name == "release":
            p.add_argument("--out", required=True, help="new or empty folder outside the store")
        _common(p)
    p = collection.add_parser("exports", help="released exports of collections and whether they still hold")
    p.add_argument("slug", nargs="?")
    _common(p)
    p = sub.add_parser("claim-index", help="build this scope's claim index anew from the claims usable now "
                                           "(derived search data; the search in claims uses it)")
    _common(p)
    research = sub.add_parser("research", help="research view over several workspaces: releases "
                                               "(Recherchefreigaben) and the search they permit") \
        .add_subparsers(dest="what", required=True)
    p = research.add_parser("release", help="create a research release: this person's research view may search "
                                            "the named workspaces together, for this purpose, until it expires "
                                            "or is revoked; it copies and transfers nothing")
    p.add_argument("--workspaces", required=True, help="labels or ids of at least two workspaces, comma-separated")
    p.add_argument("--purpose", required=True, help="what the combined search is for (recorded)")
    p.add_argument("--valid-until", required=True, dest="valid_until",
                   help="YYYY-MM-DD (end of that day, UTC) or a date and time with a time zone")
    p.add_argument("--person", help="whose research view it is for (default: --actor)")
    _common(p)
    p = research.add_parser("releases", help="list the research releases of this store and their state")
    _common(p)
    p = research.add_parser("revoke", help="revoke a research release (recorded; holds at the next search)")
    p.add_argument("release", help="release id (at least 6 characters)")
    p.add_argument("--reason", required=True)
    _common(p)
    p = research.add_parser("documents", help="search the originals of this workspace, the public area and the "
                                              "workspaces a valid release names")
    p.add_argument("query")
    p.add_argument("--mode", choices=("words", "semantic", "hybrid"), default="words")
    p.add_argument("--phrase", action="store_true", help="search the words as one phrase")
    p.add_argument("--model-dir", dest="model_dir",
                   help="local embedding model directory for semantic and hybrid (default: $OI_EMBEDDING_MODEL)")
    _common(p)
    p = research.add_parser("claims", help="search the usable claims of this workspace, the public area and the "
                                           "workspaces a valid release names")
    p.add_argument("query", nargs="?", default="")
    p.add_argument("--topic", default="", help="only claims assigned to this topic (thema:<name> or <name>)")
    _common(p)
    return parser


def _sharing(ctx, store, action: str, args) -> int:
    """Shares given and received. The rules are ``KnowledgeStore.share``/``revoke_share`` and ``knowledge.shared``."""
    from open_intelligence.data.scope import WorkspaceRegistry
    from open_intelligence.knowledge import shared
    names = {w.workspace_id: w.label for w in WorkspaceRegistry(args.store).list()[0]}
    states = {"active": "gültig", "revoked": "widerrufen", "changed": "Belegstand geändert, erneut teilen",
              "unavailable": "derzeit nicht verwendbar"}

    def line(record: dict) -> str:
        return (f"Teilung {record['id']} ({record['uid']}): Aussage {record['claim']}, Belegstand "
                f"{record['state_number']}, an {names.get(record['target'], record['target'][:8])}, "
                f"{states[record['status']]}; Zweck: {record['purpose']}")
    if action == "share add":
        made = store.share(args.claims, args.target, purpose=args.purpose, actor=args.actor, carry=args.carry)
        _print(args, made, [line(r) for r in made] + ["Nichts wurde kopiert; der Zielbereich liest hier."])
    elif action == "share list":
        found = store.shares(args.claim)
        _print(args, found, [line(r) for r in found] or [f"keine Teilungen in {ctx.label}"])
    elif action == "share revoke":
        ref = int(args.share) if args.share.isascii() and args.share.isdigit() else args.share
        record = store.revoke_share(ref, reason=args.reason, actor=args.actor)
        _print(args, record, ["widerrufen: " + line(record)])
    else:
        items = shared.received(ctx, store.authority)
        lines = []
        for item in items:
            lines.append(f"aus {item['source']} ({states[item['status']]}), Zweck: {item['purpose']}")
            if item["status"] == "active":
                lines.append(f"    zitieren mit [[G:{item['share']}]] (in eigenen Worten; nichts wird kopiert)")
                lines.append(f"    {item['claim']['text']}")
                lines += [f"    Beleg: {e['title']}" + (f", S. {e['page']}" if e["page"] else "")
                          + (f": „{e['quote']}“" if e["quote"] else "") for e in item["evidence"]]
        _print(args, items, lines or [f"mit {ctx.label} ist nichts geteilt"])
        return cli_common.OK if items else cli_common.NOTHING
    return cli_common.OK


def _collection(collections, what: str, args) -> int:
    """Collections. The rules are those of ``knowledge.collections.Collections``; nothing is decided here."""
    def part(p: dict) -> str:
        return f"{p['slug']} Fassung {p['version']} ({p['sha256'][:12]}…)"

    if what == "create":
        made = collections.create(args.slug, title=args.title, kind=args.kind, actor=args.actor)
        _print(args, {"collection": made}, [f"Sammlung {args.slug} angelegt ({args.kind})"])
    elif what == "save":
        parts = []
        for spec in args.parts:
            slug, _, number = spec.partition(":")
            # A number no version can have is a version that does not exist (``row_number``), never 0 or "the
            # latest version"; refused there like any other.
            if number and not (number.isascii() and number.isdigit() and number.lstrip("0")):
                raise KnowledgeError(f"--part {spec}: ARTICLE or ARTICLE:VERSION")
            parts.append((slug, row_number(number) if number else None))
        version = collections.save(args.slug, parts, actor=args.actor, title=args.title, basis=args.basis_version)
        _print(args, version, [f"Fassung {version['number']} von {args.slug}: {len(version['parts'])} Teile, "
                               f"{version['sha256'][:16]}… (nicht freigegeben)"]
               + [f"  {i}. {part(p)}" for i, p in enumerate(version["parts"], 1)])
    elif what == "list":
        rows = collections.collections()
        _print(args, rows, [f"{r['slug']} ({r['kind']}): {r['title']}"
                            + (f", Fassung {r['latest']['number']}, {r['latest']['status']}"
                               + (" (Freigabe gerade nicht prüfbar)" if r["latest"].get("unasked") else
                                  {True: " (Freigabe gilt)", False: " (Freigabe gilt nicht mehr)"}.get(
                                      r["latest"]["holds"], ""))
                               + f", {r['latest']['parts']} Teile" if r["latest"] else ", noch keine Fassung")
                            for r in rows] or ["keine Sammlungen"])
    elif what == "show":
        version = collections.version(args.slug, args.version)
        if version is None:
            raise KnowledgeError(f"collection {args.slug} has no version")
        problems = collections.problems(args.slug, number=version["number"])
        newer = {n["position"]: n for n in collections.newer(args.slug, version["number"])}
        lines = [f"{version['title']} ({version['kind']}), Fassung {version['number']}: {version['status']}, "
                 f"{version['sha256'][:16]}…"]
        for i, p in enumerate(version["parts"], 1):
            hit = [x["problem"] for x in problems if x["position"] == i]
            lines.append(f"  {i}. {part(p)}" + (f" – betroffen: {'; '.join(hit)}" if hit else "")
                         + (f" – es gibt Fassung {newer[i]['latest']} ({newer[i]['latest_status']}); die Sammlung "
                            "bleibt bei ihrer Fassung" if i in newer else ""))
        lines += [f"  freigegeben für {a['purpose']} am {a['at']} von {a['actor']}" for a in version["approvals"]]
        _print(args, {"version": version, "problems": problems, "newer": list(newer.values())}, lines)
    elif what == "problems":
        problems = collections.problems(args.slug, purpose=args.purpose, number=args.version)
        _print(args, problems, [f"Teil {p['position'] or '–'} ({p['article'] or '–'}): {p['problem']}"
                                for p in problems] or ["keine Hindernisse für die Freigabe"])
    elif what == "approval":
        approval = collections.approval(args.slug, args.version)
        _print(args, approval, [f"Fassung {approval['version']}: {approval['status']}; "
                                + ("gilt" if approval["holds"] else f"gerade nicht prüfbar: {approval['unasked']}"
                                   if approval["unasked"] else "gilt nicht")]
               + [f"  freigegeben für {a['purpose']} am {a['at']} von {a['actor']}: "
                  + ("gilt" if a["holds"] else "gerade nicht prüfbar" if approval["unasked"]
                     else f"gilt nicht ({len(a['problems'])} Hindernisse)")
                  for a in approval["approvals"]])
    elif what == "approve":
        version = collections.approve(args.slug, purpose=args.purpose, actor=args.actor, note=args.note,
                                      basis=args.basis_version)
        _print(args, version, [f"Fassung {version['number']} von {args.slug} freigegeben für {args.purpose}"])
    elif what == "withdraw":
        version = collections.withdraw(args.slug, note=args.note, actor=args.actor, basis=args.basis_version)
        _print(args, version, [f"Fassung {version['number']} von {args.slug} zurückgezogen"])
    elif what == "preflight":
        check = collections.preflight(args.slug, purpose=args.purpose, number=args.version)
        _print(args, {"obstacles": check["obstacles"], "version": check["version"]["number"],
                      "parts": len(check["version"]["parts"])},
               [f"Hindernis: {o}" for o in check["obstacles"]] or ["keine Hindernisse: freigegebener Export möglich"])
        return cli_common.OK if not check["obstacles"] else cli_common.PARTIAL
    elif what == "release":
        try:
            result = collections.export(args.slug, Path(args.out), purpose=args.purpose, actor=args.actor,
                                        number=args.version)
        except ExportError as error:
            _print(args, {"obstacles": error.obstacles}, ["kein Export:"] + [f"  {o}" for o in error.obstacles])
            return cli_common.FAILED
        _print(args, result, [f"Freigegebener Export {result['export']} der Sammlung (Fassung {result['version']}, "
                              f"{result['parts']} Teile, Zweck {result['purpose']}): {result['out_dir']}, "
                              f"{result['files']} Dateien, Manifest {result['manifest_sha256'][:16]}… – keine "
                              "Veröffentlichung"])
    else:
        rows = collections.exports(args.slug)
        _print(args, rows, [f"{r['id']}: {r['slug']} Fassung {r['number']}, {r['purpose']}, {r['at']}: "
                            + export_state(r) for r in rows]
               or ["keine Exporte"])
    return cli_common.OK


def _basis(ctx, store, action: str, args) -> int:
    """Bases of own claims. The rules are ``KnowledgeStore.add_basis``/``end_basis``/``bases``."""
    states = {"ended": "beendet, Entscheidung offen", "released": "beendet, Aussage gilt ohne sie",
              "inherited": "von der korrigierten Aussage übernommen, Entscheidung offen",
              "revoked": "Teilung widerrufen", "changed": "im Quellbereich geändert",
              "unavailable": "derzeit nicht verwendbar", "active": "gültig"}

    def line(b: dict) -> str:
        return (f"Grundlage {b['id'] or '–'}: Aussage {b['claim']} auf Teilung {b['share']}, "
                f"{'gültig' if b['holds'] else states[b['status']]}"
                + (f" ({b['ended_reason']})" if b["ended_at"] else ""))
    if action == "basis add":
        made = store.add_basis(args.claim, args.share, actor=args.actor)
        _print(args, made, [line(made), "Die Aussage hängt jetzt von dieser Teilung ab; belegt ist sie dadurch nicht."])
    elif action == "basis end":
        ended = store.end_basis(args.basis, reason=args.reason, actor=args.actor)
        _print(args, ended, ["beendet: " + line(ended), "Die Aussage ist damit nicht wieder verwendbar; das "
                             "entscheidet eine Person (knowledge basis release)."])
    elif action == "basis release":
        freed = store.release_from_bases(args.claim, reason=args.reason, actor=args.actor)
        _print(args, freed, [line(b) for b in freed] + ["Entscheidung vermerkt; Passagen, die die Aussage "
                                                        "zitieren, sind neu zu prüfen."])
    else:
        found = store.bases(args.claim)
        _print(args, found, [line(b) for b in found] or [f"Aussage {args.claim} hat keine Grundlage"])
    return cli_common.OK


def _research(ctx, args) -> int:
    """Releases and the research view. The rules are those of ``data.releases`` and ``knowledge.research``."""
    from open_intelligence.data.releases import ResearchReleases
    from open_intelligence.knowledge import research
    releases = ResearchReleases(args.store)
    names = {w.workspace_id: w.label for w in releases.registry.list()[0]}
    now = datetime.now(timezone.utc)

    def line(release) -> str:
        state = {"valid": "gültig", "expired": "abgelaufen", "revoked": "widerrufen"}[release.state(now)]
        return (f"{release.release_id[:12]}  {state:<10} bis {release.valid_until[:10]}  für {release.person}  "
                f"Bereiche: {', '.join(names.get(w, w[:8]) for w in release.workspaces)}  Zweck: {release.purpose}")
    if args.what == "release":
        from open_intelligence.knowledge import release_admin
        release, built = release_admin.create(
            ctx, cli_common.operator_authority(args.actor, READ_OPERATIONS),
            [w.strip() for w in args.workspaces.split(",") if w.strip()], purpose=args.purpose,
            valid_until=args.valid_until, actor=args.actor, person=args.person)
        _print(args, {**release.as_dict(), "claim_indexes": built},
               ["Recherchefreigabe angelegt: " + line(release),
                "Sie erlaubt nur die persönliche Rechercheansicht; nichts wird kopiert oder übernommen."])
        return cli_common.OK
    if args.what == "releases":
        found, invalid = releases.list()
        _print(args, {"releases": [r.as_dict() | {"state": r.state(now)} for r in found], "unreadable": invalid},
               [line(r) for r in found] + [f"NICHT LESBAR (gilt nicht): {name}" for name in invalid]
               or ["keine Recherchefreigaben"])
        return cli_common.OK if found else cli_common.NOTHING
    if args.what == "revoke":
        release = releases.revoke(args.release, actor=args.actor, reason=args.reason)
        _print(args, release.as_dict(), ["Recherchefreigabe widerrufen: " + line(release)])
        return cli_common.OK
    authority = cli_common.operator_authority(args.actor, set(READ_OPERATIONS) | {Operation.REFERENCE})
    if args.what == "documents":
        encoder = None
        if args.mode != "words":
            import os
            from open_intelligence.documents.embeddings import ENV_MODEL, Encoder
            encoder = (ENCODER or Encoder)(args.model_dir or os.environ.get(ENV_MODEL, ""))
        report = research.documents(ctx, authority, args.query, person=args.actor, mode=args.mode,
                                    phrase=args.phrase, encoder=encoder)
        lines = [f"{r['scope_label']}: {r['title']}" + (f" (S. {r['passages'][0]['pages']})"
                                                        if r["passages"][0]["pages"] else "")
                 + f"\n    {r['passages'][0]['snippet']}" for r in report["results"]]
    else:
        topic = args.topic if not args.topic or args.topic.startswith("thema:") else f"thema:{args.topic}"
        report = research.claims(ctx, authority, args.query, person=args.actor, topic=topic)
        lines = [f"{r['scope_label']}" + (f", Fall {r['case']}" if r["case"] else "") + f": A{r['number']} "
                 f"({r['kind']}, Prüfung {r['status']['support']}) {r['text']}"
                 + "".join(f"\n    Beleg: {e['title']}" + (f", S. {e['page']}" if e["page"] else "")
                           + (f": „{e['quote']}“" if e["quote"] else "") for e in r["evidence"])
                 for r in report["results"]]
    lines += [f"durchsucht: {p['label']} ({p['results']} Treffer)" + (f"; {p['problem']}" if p["problem"] else "")
              + "".join(f"; {note}" for note in p["notes"]) for p in report["parts"]]
    _print(args, report, lines)
    return cli_common.OK if report["results"] else cli_common.NOTHING


ENCODER = None  # replaced in tests: callable(model_dir) -> encoder


FILE_STATES = {"missing": "fehlt", "link": "ist ein Link, keine reguläre Datei",
               "mismatch": "stimmt nicht mit ihrem SHA-256 überein"}
FILE_WAS = {"missing": "fehlte", "link": "war ein Link, keine reguläre Datei",
            "mismatch": "stimmte nicht mit ihrem SHA-256 überein"}


def _file_note(state: str | None, version) -> str:
    """What is wrong with the file of a text version, and the order that writes it again; empty if nothing."""
    if state in (None, "ok"):
        return ""
    return (f"; ihre Textdatei {FILE_STATES.get(state, f'ist nicht lesbar ({state})')} "
            f"('knowledge text repair {version}')")


def _text_orders(ctx, store, action: str, args) -> int:
    """``text check``, ``text repair`` and ``text renew``: thin adapters over ``KnowledgeStore.check_texts``,
    ``repair_text`` and ``renew_text``. Nothing of a text is printed: ids, counts, tool versions, codes."""
    if action == "text check":
        if bool(args.sha256) == bool(args.all):
            raise KnowledgeError("name one original (its SHA-256) or --all")
        found = store.check_texts(None if args.all else args.sha256)
        lines = []
        for f in found:
            name = (f"T{f['text_version']}" if f["text_version"] else "keine Textfassung") + (
                f" (Original {f['original'][:12]}" + (f", Feld {f['pointer']}" if f["pointer"] else "") + ")"
                if f["original"] else "")     # a blocked one by its text version alone (Paket 8)
            if f["state"] == "identical":
                told = "heutige Gewinnung identisch"
            elif f["state"] == "differs":
                told = (f"heutige Gewinnung weicht ab – damals {f['chars']} Zeichen ({f['tool_version']}), heute "
                        f"{f['chars_now']} Zeichen ({f['tool_version_now']}); 'knowledge text renew {f['original']}"
                        + (f" --pointer {f['pointer']}" if f["pointer"] else "") + "' legt die heutige Textfassung an")
            elif f["state"] == "not_gained":
                told = f"heute kein Text zu gewinnen (Grund: {f['reason']})"
            elif f["state"] == "not_checked":
                told = "nicht geprüft (" + ("gesperrt" if f["reason"] == "blocked"
                                           else "Original hier nicht lesbar oder nicht erlaubt") + ")"
            else:
                told = ("keine Textfassung der heutigen Form gespeichert ('knowledge text prepare "
                        f"{f['original']}' legt sie an)")
            lines.append(f"{name}: {told}{_file_note(f['file'], f['text_version'])}")
        _print(args, found, lines or [f"keine Textfassungen in {ctx.label}"])
        return cli_common.OK if all(f["state"] == "identical" and f["file"] == "ok" for f in found) \
            else cli_common.PARTIAL
    if action == "text repair":
        try:
            done = store.repair_text(args.version, actor=args.actor)
        except TextNotRestorable as error:
            print(error.wording, file=sys.stderr)
            print(f"error: {error}", file=sys.stderr)
            return cli_common.FAILED
        # The store keeps no record of administrative acts: who repaired what and when is this output.
        _print(args, done, [
            f"Textdatei der Textfassung T{done['text_version']} (Original {done['original'][:12]}) wiederhergestellt: "
            f"Sie {FILE_WAS.get(done['found'], 'war nicht lesbar')}; der heute gewonnene Text hat den gespeicherten "
            f"SHA-256. Die Textfassung selbst ist unverändert. Ausgeführt von {done['by']}, {done['at']} (nur hier "
            "ausgegeben, nicht im Speicher festgehalten)."
            if done["state"] == "repaired" else
            f"Textdatei der Textfassung T{done['text_version']} ist unversehrt; nichts zu tun"])
        return cli_common.OK
    done = store.renew_text(args.sha256, actor=args.actor, pointer=args.pointer, confirmed=args.yes)
    then, now = done["then"], done["now"]
    lines = [f"Vorhanden: T{then['text_version']}, {then['representation']}, {then['tool']} {then['tool_version']}, "
             f"{then['chars']} Zeichen{_file_note(done['file'], then['text_version'])}",
             f"Heute: {now['representation']}, {now['tool']} {now['tool_version']}, {now['chars']} Zeichen"]
    if done["state"] == "nothing_to_do":
        lines.append("Der heutige Text ist der gespeicherte; nichts zu tun, nichts geschrieben.")
    elif done["state"] == "earlier":
        lines.append(f"Der heutige Text ist der der früheren Textfassung T{done['earlier']}. Sie wird nicht ein "
                     f"zweites Mal angelegt; maßgeblich bleibt die zuletzt angelegte, T{done['current']}. Nichts "
                     "geschrieben.")
    else:
        quotes = done["quotes"]
        lines.append(f"Aktive Zitate auf T{then['text_version']}: {quotes['active']}; davon stehen "
                     f"{quotes['verbatim_in_new']} wörtlich auch im heutigen Text. Sie bleiben in jedem Fall an "
                     f"T{then['text_version']} gebunden und dort prüfbar.")
        if done["state"] == "renewed":
            lines.append(f"Textfassung T{done['text_version']} angelegt. Für neue Zitate gilt ab jetzt sie (die "
                         f"zuletzt angelegte der heutigen Form); T{then['text_version']} bleibt unverändert.")
        else:
            lines.append("Nichts geschrieben. Mit --yes wird die heutige Textfassung angelegt.")
    _print(args, done, lines)
    return cli_common.OK if done["state"] != "earlier" else cli_common.PARTIAL


def _ref(value: str) -> tuple[str, str]:
    kind, _, ident = value.partition(":")
    if not ident:
        raise KnowledgeError(f"{value}: give kind:id, e.g. claim:3 or entry:lobbyregister:R000123")
    return kind, ident


def _doc(ctx, case: str, key: str) -> dict:
    order = CaseStore(ctx).order(case, workspace=None, need=())
    for role, prefix in (("sources", "S"), ("targets", "T")):
        for number, item in enumerate(order[role], 1):
            if f"{prefix}{number}" == key:
                return item
    raise KnowledgeError(f"case {case} has no confirmed document {key}")


def _load(path: str) -> dict:
    try:
        record = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise KnowledgeError(f"{path}: {error}") from None
    if not isinstance(record, dict) or record.get("format") != comparison.RESULT_FORMAT:
        raise KnowledgeError(f"{path} is no case compare result ({comparison.RESULT_FORMAT})")
    return record


def _quotes_of_source(change: dict) -> list[str]:
    """What ``Articles.diff`` says of the quotes on the line of a source, in words."""
    count = change.get("quotes") or {}
    return [f"Quelle {change['source']}, Zitate {word}: {count[key]}" for key, word in (("new", "dazu"), ("gone", "weg"))
            if count.get(key)]


def _print(args, data, lines):
    if args.json:
        print(json.dumps(data, indent=1, ensure_ascii=False, default=str))
    else:
        for line in lines:
            print(line)


def _status_line(status: dict) -> str:
    kind = status["kind"] if status["kind"] == status["effective_kind"] else f"{status['kind']} → hypothese"
    return (f"{kind}; Zitat {state_name(status['quote'])}; Verlaufsbefund {state_name(status['finding'])}; "
            f"Stützung {state_name(status['support'])}; "
            f"Bestätigung {state_name(status['corroboration'])}; Belegstand {status['state']}"
            + ("; verwendbar" if status["usable"] else "; nicht verwendbar")
            + ({"ok": "; Grundlage: geteilte Aussage, gültig", "affected": "; Grundlage nicht mehr verwendbar",
                "ended": "; Grundlage beendet, Entscheidung einer Person offen",
                "released": "; frühere Grundlage beendet, gilt nach Entscheidung ohne sie"}
               .get(status.get("basis"), ""))
            + (f"; ersetzt durch {', '.join(map(str, status['superseded_by']))}" if status["superseded_by"] else "")
            + (f"; {status['blocked']}" if status["blocked"] else ""))


def _show(store, args) -> None:
    verified = store.verify(args.claim, actor=args.actor) if args.verify else None
    claim = store.claim(args.claim)
    evidence = store.evidence(args.claim)
    places = store.places_hidden(args.claim)   # a quote at the place of a hidden one is not shown (#207, 2d)
    for item in evidence:
        if item["id"] in places:
            item.update(hidden=places[item["id"]], quote=None)
    data = {"claim": claim, "status": store.status(args.claim), "evidence": evidence, "states": store.states(args.claim),
            "assessments": store.assessments(args.claim), "links": store.links("claim", str(args.claim))}
    if verified is not None:
        data["verified"] = verified
    lines = [f"Aussage {claim['id']} ({claim['origin']}{', Fall ' + claim['case_name'] if claim['case_name'] else ''}): "
             f"{claim['text'] if claim['text'] is not None else HIDDEN}", "  " + _status_line(data["status"])]
    for item in evidence:
        state = "aktiv" if item["active"] else (item["hidden"] or (item["invalidated"] or {}).get("cause") or "ersetzt")
        check = item["last_check"]
        checked = f"; zuletzt geprüft: {check['result']} ({check['method']})" if check else ""
        if item["kind"] == "quote":
            where = f"Textfassung {item['text_version']}" + (f", Seite {item['page']}" if item["page"] else "")
            quote = HIDDEN if item["quote"] is None else f"„{item['quote']}“"
            lines.append(f"  Beleg {item['id']} ({item['direction']}, {state}): {quote} – "
                         f"{state_name(item['quote_status'])}, {where}{checked}")
            today = data["status"]["quote_today"].get(item["id"]) if item["active"] else None
            if today:
                lines.append(f"    {TODAY[today['state']]}" + ("" if today["detail"] is None   # hidden (Paket 8)
                                                           else f" ({today['detail']})"))
        else:
            ref = store.history_ref(item["history_ref"])
            finding = HIDDEN if ref["snapshot"] is None else (f"{ref['snapshot']['step'].get('state', '?')} in "
                                                              f"{ref['snapshot']['version']['label']}")
            label = HIDDEN if ref["label"] is None else ref["label"]   # None while hidden (Paket 8)
            lines.append(f"  Beleg {item['id']} ({item['direction']}, {state}): Verlauf {label}, {finding}, "
                         f"aus {'Neuberechnung' if ref['origin'] == 'recomputed' else 'Datei'}{checked}")
    for a in data["assessments"]:
        lines.append(f"  Prüfvermerk {a['id']}: {state_name(a['decision'])} ({a['stage']}, "
                     f"Belegstand {a['state_number']}) von {a['actor']} am {a['at']}: "
                     f"{a['note'] if a['note'] is not None else HIDDEN}")
    ends = store.supersession_ends(args.claim)
    if ends:    # who ended a replacement of this claim (or by it), when and why
        data["supersession_ends"] = ends
        lines += [f"  {supersession_end_line(end)}" for end in ends]
    for v in verified or []:
        detail = HIDDEN if v["detail"] is None else v["detail"]   # None while the evidence is hidden (Paket 8)
        lines.append(f"  Prüfung Beleg {v['evidence']}: {v['result']} ({v['method']}) – {detail}")
    _print(args, data, lines)


def _read_file(path: str) -> bytes:
    try:
        return Path(path).read_bytes()
    except OSError as error:
        raise KnowledgeError(f"{path}: {error.strerror or error}") from None


def _article(articles: Articles, what: str, args) -> int:
    actor = args.actor
    if what == "create":
        articles.create(args.slug, title=args.title, actor=actor, kind=args.kind)
        _print(args, articles.article(args.slug), [f"Artikel {args.slug} angelegt"])
    elif what in ("import", "save"):
        raw = _read_file(args.file)
        if what == "import":
            version = articles.import_markdown(raw, name=Path(args.file).name, slug=args.slug, actor=actor,
                                               tools=args.tools, kind=args.kind)
        else:
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                raise KnowledgeError(f"{args.file}: not UTF-8 text") from None
            meta, text = front_matter(text)
            version = articles.save(args.slug, text, actor=actor, tools=tools_given(args.tools or None, meta),
                                    source_name=Path(args.file).name, basis=args.basis_version)
        lines = [f"Version {version['number']} von {args.slug}" + (" (unverändert)" if version.get("unchanged") else "")]
        if version.get("unknown_labels"):
            lines.append(f"  unbekannte Kennzeichnungen: {', '.join(version['unknown_labels'])}")
        _print(args, {k: v for k, v in version.items() if k != "body"}, lines)
    elif what == "list":
        rows = articles.articles()
        _print(args, rows, [f"{a['slug']}: {a['title']} ({a['kind']}"
                            + (f", Version {a['latest']['number']}, {a['latest']['status']}" if a["latest"] else "")
                            + ")" for a in rows] or ["keine Artikel"])
    elif what == "show":
        version = articles.version(args.slug, args.version)
        if version is None:
            raise KnowledgeError(f"article {args.slug} has no version")
        _print(args, version, [f"{version['title']} – Version {version['number']}, {version['status']}, "
                               f"{version['origin']}, {version['created_at']} von {version['created_by']}",
                               "", version["body"] if version["body"] is not None
                               else f"{HIDDEN} ({version['protected']})"])
    elif what == "passages":
        valid = articles.reviews(args.slug, args.version)
        rows = [{**p, "review": valid.get(p["position"])} for p in articles.passages(args.slug, args.version)]
        _print(args, rows, [f"{p['position']:>3} {p['kind']} [{p['label'] or '–'}] "
                            f"{p['section'] + ': ' if p['section'] else ''}"
                            f"{(p['text'] or HIDDEN)[:110]} – "
                            + (f"geprüft {p['review']['result']} ({p['review']['actor']})" if p["review"] else "ungeprüft")
                            for p in rows])
    elif what == "problems":
        problems = articles.problems(args.slug, args.version)
        # notices are no obstacles (B-21: a cited text that may be incomplete); the JSON output stays the list
        # of obstacles, the notices are in the text output and in 'article preflight --json'
        notices = articles.notices(args.slug, args.version)
        _print(args, problems, ([f"Passage {p['position'] or '–'}: {p['problem']}" for p in problems]
                                or ["keine Hindernisse für die Freigabe"])
               + [f"Hinweis: Passage {n['position'] or '–'}: {n['note']}" for n in notices]
               + [f"Hinweis: Passage {n['position'] or '–'}: "
                  + (f"A{n['claim']} stützt sich" if n["claim"] is not None else f"die Quellenmarke {n['mark']} verweist")
                  + f" auf „{n['title']}“ (intern, keine öffentliche Adresse); die Weitergabe ist nicht geklärt, ein "
                  "Export wird abgelehnt" for n in articles.passing_on_notices(args.slug, args.version)])
    elif what == "comments":
        rows = articles.comments(args.slug, args.version)
        _print(args, rows, [f"{c['id']}: Version {c['number']}, Passage {c['position'] or '–'}, {c['actor']}: {c['text']}"
                            + (" (erledigt)" if c["resolved"] else "") for c in rows] or ["keine Kommentare"])
    elif what == "approval":
        approval = articles.approval(args.slug, args.version)
        _print(args, approval, [f"Version {approval['version']}: {approval['status']}; "
                                + ("gilt" if approval["holds"] else f"gerade nicht prüfbar: {approval['unasked']}"
                                   if approval["unasked"] else f"gilt nicht ({len(approval['problems'])} Hindernisse)")]
               + [f"  freigegeben für {a['purpose']} am {a['at']} von {a['actor']}" for a in approval["approvals"]])
    elif what == "proposals":
        rows = articles.proposals(args.slug)
        _print(args, rows, [f"{r['id']}: Version {r['number']}, Passage {r['position']}, {r['origin']}: "
                            f"{r['text'] if r['text'] is not None else HIDDEN} – {r['decision'] or 'offen'}"
                            for r in rows] or ["keine Vorschläge"])
    elif what == "review":
        result = articles.review(args.slug, args.position, asserts_fact=args.asserts_fact, basis=args.basis,
                                 result=args.result, actor=actor, note=args.note, seen=args.basis_version)
        _print(args, result, [f"Passage {args.position}: {result['result']}"
                              + (f" (Befund: {result['finding']})" if result["finding"] else "")])
    elif what == "status":
        version = articles.set_status(args.slug, args.to, actor=actor, note=args.note, purpose=args.purpose,
                                      case=args.case, basis=args.basis_version)
        _print(args, {k: v for k, v in version.items() if k != "body"},
               [f"Version {version['number']} von {args.slug}: {version['status']}"])
    elif what == "comment":
        comment = articles.comment(args.slug, args.text, actor=actor, position=args.position,
                                   number=args.basis_version or None, basis=args.basis_version)
        _print(args, {"comment": comment}, [f"Kommentar {comment} angelegt"])
    elif what == "resolve":
        articles.resolve(args.comment, actor=actor, note=args.note)
        _print(args, {"resolved": args.comment}, [f"Kommentar {args.comment} erledigt"])
    elif what == "diff":
        changes = articles.diff(args.slug, args.a, args.b)
        lines = []
        for c in changes:
            if c["op"] == "changed":
                lines.append(f"Passage {c['old']} → {c['new']}: " + "; ".join(
                    [f"{w['op']} „{w['old']}“ → „{w['new']}“" for w in c["words"]] + _quotes_of_source(c)))
            else:
                lines.append(f"{'neu' if c['op'] == 'added' else 'entfernt'}: {c['text'][:110]}"
                             + "".join(f"; {said}" for said in _quotes_of_source(c)))
        _print(args, changes, lines or ["keine Unterschiede"])
    elif what == "restore":
        version = articles.restore(args.slug, args.number, actor=actor, basis=args.basis_version)
        _print(args, {k: v for k, v in version.items() if k != "body"},
               [f"Version {args.number} als Version {version['number']} wiederhergestellt"])
    elif what == "export":
        articles.write_markdown(args.slug, Path(args.out), args.version, with_comments=args.with_comments)
        _print(args, {"out": args.out}, [f"geschrieben: {args.out}"])
    elif what == "propose":
        proposal = articles.propose(args.slug, args.position, args.text, actor=actor, basis=args.basis_version)
        _print(args, {"proposal": proposal}, [f"Vorschlag {proposal} für Passage {args.position}"])
    elif what == "preview":
        path = Exporter(articles).preview(args.slug, Path(args.out), number=args.version)
        _print(args, {"out": str(path)}, [f"Vorschau (nicht freigegeben) geschrieben: {path}"])
    elif what == "preflight":
        check = Exporter(articles).preflight(args.slug, purpose=args.purpose, number=args.version, case=args.case)
        _print(args, {"obstacles": check["obstacles"], "version": check["version"]["number"],
                      "claims": [c["id"] for c in check["claims"]], "marks": sorted(check["marks"]),
                      "sources": len(check["sources"]), "notices": check["notices"]},
               ([f"Hindernis: {o}" for o in check["obstacles"]] or ["keine Hindernisse: freigegebener Export möglich"])
               + [f"Hinweis: {n['note']}" for n in check["notices"]])
        return cli_common.OK if not check["obstacles"] else cli_common.PARTIAL
    elif what == "release":
        try:
            result = Exporter(articles).export(args.slug, Path(args.out), purpose=args.purpose, actor=actor,
                                               number=args.version, case=args.case)
        except ExportError as error:
            _print(args, {"obstacles": error.obstacles}, ["kein Export:"] + [f"  {o}" for o in error.obstacles])
            return cli_common.FAILED
        _print(args, result, [f"Freigegebener Export {result['export']} (Version {result['version']}, Zweck "
                              f"{result['purpose']}): {result['out_dir']}, {result['files']} Dateien, Manifest "
                              f"{result['manifest_sha256'][:16]}… – keine Veröffentlichung"])
    elif what == "exports":
        rows = Exporter(articles).exports(args.slug)
        _print(args, rows, [f"{r['id']}: {r['slug']} Version {r['number']}, {r['purpose']}, {r['at']}: "
                            + export_state(r) for r in rows]
               or ["keine Exporte"])
    elif what in ("adopt", "reject"):
        result = articles.decide(args.proposal, adopt=what == "adopt", actor=actor, basis=args.basis_version)
        _print(args, result, [f"Vorschlag {args.proposal}: {result['decision']}"
                              + (" (neue Version)" if result["version"] else "")])
    return cli_common.OK


def free_space_sentence() -> str:
    from open_intelligence.data.compaction import FREE_SPACE
    return FREE_SPACE


def compaction_code(report) -> int:
    """Refused before anything was written: 4; a database not compacted, compacted while another program wrote it
    and its row count differs (the count is then not comparable; a write that leaves the count as it was is not
    told apart, the database counts as compacted), or compacted but its check after could not run: 3; a count that
    differs without such a write, or a finding of the check after: 5."""
    from open_intelligence.data import compaction
    if report.refused:
        return cli_common.FAILED
    if any(d.state == compaction.REFUSED and d.detail.startswith("verdichtet, aber") for d in report.databases):
        return cli_common.INTEGRITY
    return cli_common.OK if report.complete else cli_common.PARTIAL


def main(argv=None) -> int:
    return cli_common.run(_main, argv)


def _main(argv) -> int:
    args = build_parser().parse_args(argv)
    try:
        operations = set(READ_OPERATIONS)
        if args.action in ("article", "collection") and getattr(args, "what", "") in ("preflight", "release",
                                                                                      "exports"):
            operations.add(Operation.REFERENCE)  # passing excerpts of sources on, in this run only
        authority = cli_common.operator_authority(args.actor, operations)
        ctx = cli_common.context(args.store, args.workspace)
        store = KnowledgeStore(ctx, authority)
        if args.action in ("share", "shared"):
            operations.add(Operation.REFERENCE)  # quotes are passed on to (or shown from) another workspace
            authority = cli_common.operator_authority(args.actor, operations)
            store = KnowledgeStore(ctx, authority)
        action = args.action if args.action not in ("entry", "claim", "evidence", "article", "text", "research",
                                                    "share", "basis", "collection") \
            else f"{args.action} {args.what}"
        if args.action == "research":
            return _research(ctx, args)
        if action in ("share add", "share list", "share revoke", "shared"):
            return _sharing(ctx, store, action, args)
        if action in ("basis add", "basis list", "basis end", "basis release"):
            return _basis(ctx, store, action, args)
        if action in ("text check", "text repair", "text renew"):
            return _text_orders(ctx, store, action, args)
        if action == "claim-index":
            meta = store.rebuild_claim_index()
            _print(args, meta, [f"{ctx.label}: Aussagenindex neu aufgebaut, {meta['claims']} verwendbare Aussagen"])
            return cli_common.OK
        if args.action == "article":
            return _article(Articles(store), action.split()[1], args)
        if args.action == "collection":
            return _collection(Collections(Articles(store)), action.split()[1], args)
        if action == "verify":
            report = store.verify_store(documents_index=args.documents_index)
            lines = [f"{ctx.label}: {report['erasures']} Bereinigungsvermerke, "
                     + ("keine Probleme" if not report["problems"] else "PROBLEME:")]
            lines += [f"  {p}" for p in report["problems"]]
            lines += [f"  Hinweis: {n}" for n in report["notes"] + report["not_checked"]]
            _print(args, report, lines)
            # a damaged database is 5; a database not checked (interrupted and not restored, or written by another
            # program now) or any other problem is 3; a restored write is a note only (owner decision 5, 19.12.2026)
            return cli_common.INTEGRITY if report["damaged"] else cli_common.PARTIAL if report["problems"] \
                else cli_common.OK
        if action == "compact":
            from open_intelligence.data import compaction
            from open_intelligence.knowledge.store import compact
            report = compact(ctx, authority)
            _print(args, report.as_dict(), [f"{ctx.label}: Verdichten"] + [f"  {line}" for line in
                                                                         compaction.lines(report)])
            return compaction_code(report)
        if action == "migrate":
            report = store.migrate()
            if not report["exists"]:
                lines = [f"{ctx.label}: keine Wissensdatenbank, nichts zu tun"]
            else:
                lines = [f"{ctx.label}: Schema {report['from']} → {report['to']}, {report['rows']} Zeilen, "
                         + ("nichts verloren, jede Zeile mit Kennung" if not report["problems"] else "PROBLEME:")]
                lines += [f"  {p}" for p in report["problems"]]
            _print(args, report, lines)
            return 1 if report["problems"] else 0
        if action == "entry add":
            entry = store.add_entry(kind=args.kind, identity=args.identity, title=args.title, actor=args.actor)
            _print(args, {"entry": entry}, [f"Wissenseintrag {entry} angelegt"])
        elif action == "entry list":
            entries = store.entries()
            _print(args, entries, [f"{e['id']}: {e['title'] or HIDDEN} ({e['kind']}, {e['identity'] or HIDDEN})"
                                   for e in entries]
                   or [f"keine Wissenseinträge in {ctx.label}"])
        elif action == "entry show":
            view = store.entry_view(args.entry)
            lines = [f"{view['entry']['title'] or HIDDEN} ({view['entry']['identity'] or HIDDEN}); "
                     f"Fälle: {', '.join(view['cases']) or '–'}"]
            lines += [f"  Aussage {c['id']}: {c['text'] if c['text'] is not None else HIDDEN} – "
                      f"{_status_line(c['status'])}" for c in view["claims"]]
            lines += [f"  Widerspruch: Aussage {a} ↔ Aussage {b}" for a, b in view["contradictions"]]
            _print(args, view, lines)
        elif action == "claim add":
            claim = store.add_claim(args.text, kind=args.kind, actor=args.actor, rendering=args.rendering,
                                    case=args.case, supersedes=args.supersedes)
            _print(args, {"claim": claim}, [f"Aussage {claim} angelegt (Belegstand 1, noch ohne Beleg)"]
                   + ([superseded_now(args.supersedes, claim)] if args.supersedes is not None else []))
        elif action == "claim end-supersession":
            ended = store.end_supersession(args.claim, args.successor, reason=args.reason, actor=args.actor)
            _print(args, ended, [supersession_ended(args.claim, args.successor, ended["state"])])
        elif action == "claim release":
            released = store.release_text(args.claim, actor=args.actor, note=args.note)
            _print(args, released, [f"Text von Aussage {args.claim} wieder sichtbar (Belege "
                                    f"{', '.join(map(str, released['evidence'])) or '–'} bleiben gesperrt)"])
        elif action in ("text list", "text prepare"):
            try:
                prepared = store.prepare_text(args.sha256, actor=args.actor, pointer=args.pointer) \
                    if action == "text prepare" else None
            except KnowledgeError as error:
                failure = getattr(error, "failure", None)
                if failure:     # the reason of a failed extraction, worded from its code
                    print(f"keine Textfassung: {texts.failure_note(failure)}"
                          + ("" if failure["recorded"] else " (Der Grund wurde nicht gespeichert.)"), file=sys.stderr)
                raise
            sha256 = prepared["original_sha256"] if prepared else \
                source_text.find_by_sha(ctx, authority, args.sha256)[1].sha256
            versions = store.text_versions_of(sha256)
            lines = [f"Textfassung T{prepared['id']} bereit ({prepared['representation']})"] if prepared else []
            # what the parser reported, for every text version in its own words (B-21): reported nothing (no
            # proof of completeness), reported something (possibly incomplete), or nothing recorded; then the
            # hint about its pages, counted from the stored text (text output only)
            lines += [f"  T{v['id']}: {v['chars']} Zeichen, {v['tool']} {v['tool_version']}"
                      + (" – frühere Aufbereitung; ihre Zitate bleiben gültig" if v["superseded"] else "")
                      + f" – {texts.diagnostics_note(v, every_state=True)}"
                      + f" – {texts.page_note(store.page_statistics(v['id']))}"
                      for v in versions] or [f"keine Textfassung von {sha256[:12]}"]
            # a text extraction that failed and was not followed by a text version: the stored reason
            lines += [f"  kein Text ({f['representation']}), letzter Versuch {f['at'][:10]}: {texts.failure_note(f)}"
                      for f in store.text_failures_of(sha256)]
            _print(args, {"prepared": prepared, "versions": versions} if prepared else versions, lines)
        elif action == "claim list":
            claims = store.claims(case=args.case)
            statuses = store.statuses([c["id"] for c in claims])
            claims = [{**c, "status": statuses[c["id"]]} for c in claims]
            _print(args, claims, [f"{c['id']}: {c['text'] if c['text'] is not None else HIDDEN} – "
                                  f"{_status_line(c['status'])}" for c in claims]
                   or [f"keine Aussagen in {ctx.label}"])
        elif action == "claim typed-sources":
            found = KnowledgeStore(ctx, authority, read_only=True).typed_sources()
            _print(args, found, [f"Aussage {r['claim']}: verborgen" if r["hidden"] else
                                 f"Aussage {r['claim']}" + (f" (Fall {r['case']})" if r["case"] else "")
                                 + f": gespeichert „{r['old']}“, neu „{r['new']}“" for r in found]
                   or [f"keine wörtlichen Aussagen in {ctx.label}, deren Quellenhinweis heute anders lautete"])
        elif action == "evidence add":
            sha256, pointer = args.sha256, args.pointer
            if args.doc:
                case = args.case or store.claim(args.claim)["case_name"]
                if not case:
                    raise KnowledgeError("--doc needs --case (the claim belongs to no case)")
                item = _doc(ctx, case, args.doc)
                sha256, pointer = item["sha256"], item.get("json_pointer", "")
            added = store.add_quote(args.claim, sha256=sha256, pointer=pointer, quote=args.quote, actor=args.actor, direction=args.direction, replaces=args.replaces)
            _print(args, added, [f"Beleg {added['evidence']}: Zitat {state_name(added['status'])}"
                                 + (f", Seite {added['page']}" if added.get("page") else "")
                                 + f" ({added['method']}); Belegstand jetzt {store.status(args.claim)['state']}"])
            return cli_common.OK if added["status"] == "verified" else cli_common.PARTIAL
        elif action == "evidence history":
            added = store.add_history(args.claim, record=_load(args.result) if args.result else None,
                                      designation=args.vorschrift, version=args.fassung, actor=args.actor,
                                      direction=args.direction, replaces=args.replaces)
            _print(args, added, [f"Beleg {added['evidence']}: {added['finding']}; "
                                 + ("aus Neuberechnung geprüft" if added["checked"]
                                    else "aus Datei, ungeprüft bis show --verify")
                                 + f"; Belegstand jetzt {store.status(args.claim)['state']}"])
        elif action == "assess":
            assessment = store.assess(args.claim, decision=args.decision, note=args.note, actor=args.actor,
                                      state=args.state, stage=args.stage, replacement=args.replacement)
            _print(args, {"assessment": assessment, "status": store.status(args.claim)},
                   [f"Prüfvermerk {assessment}: " + _status_line(store.status(args.claim))])
        elif action == "link":
            link = store.link(_ref(args.source), args.relation, _ref(args.target), actor=args.actor,
                              basis=args.basis, note=args.note)
            _print(args, {"link": link}, [f"Beziehung {link} angelegt"])
        elif action == "unlink":
            store.unlink(args.link, reason=args.reason, actor=args.actor)
            _print(args, {"removed": args.link}, [f"Beziehung {args.link} aufgehoben"])
        elif action == "show":
            _show(store, args)
        elif action == "block":
            result = store.block(args.kind, args.id, reason=args.reason, actor=args.actor, delete=args.delete)
            _print(args, result, [f"{args.kind} {args.id} {'gelöscht' if args.delete else 'gesperrt'} "
                                  f"({REASONS[args.reason]}); "
                                  f"erneut zu prüfen: Aussagen {', '.join(map(str, result['claims'])) or '–'}",
                                  ways_text(result["ways"])] + deletion_notes(result))
        elif action == "prune":
            found = store.prune(actor=args.actor, apply=args.apply)
            _print(args, found, [f"{f['kind']} {f['id']}: {f['reason']}" for f in found]
                   + [("gelöscht" if args.apply else "nur aufgelistet; mit --apply löschen") if found
                      else "nichts zu entfernen"]
                   + ([free_space_sentence()] if args.apply and found else []))
    except (KnowledgeError, CaseError, source_text.OriginalError, ScopeError, QueryError) as error:
        print(f"error: {error}", file=sys.stderr)
        return cli_common.USAGE
    except (StoreError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return cli_common.FAILED
    return cli_common.OK
