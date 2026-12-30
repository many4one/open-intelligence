"""``case package``: the web version of an Auswertungspaket (#120, slice 1).

A folder that can be handed to a named recipient for a named purpose (ADR-046) and opened
without the software: the case pages from ``case compare``, the official documents in full
with their originals, the statements of the Lobbyregister only as excerpt pages, a list of
sources and a release note with the SHA-256 of every document and every file.

What goes in follows from the provider of each stored original:

- Official documents (DIP, ministry draft bills; amtliche Werke) are included in full, as a
  full text page and as the stored original in ``originale/``.
- Everything else (in particular statements from the Lobbyregister, which may be protected by
  copyright) only as an excerpt page: the passages with shared wording plus some context, the
  checksum of the stored original and the link to the document in its source. With a
  permission (``full_text={"S3": "Erlaubnis …"}``) such a document gets its full text page and
  its text as a ``.txt`` file; the stored register entry itself is never copied.

Wording that is hidden at its place in a document (a blocked quote) is in none of these files: the package is
made from texts without it (``_Texts``), and an original such a quote rests on is not copied.

The local view of ``case compare`` is not affected.
"""

from datetime import UTC, datetime
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import re
import sqlite3

from open_intelligence import cli_common
from open_intelligence.cases import coverage, report as report_mod, versions
from open_intelligence.cases.store import CANDIDATE_SUFFIX, link_forms, read_forms
from open_intelligence.comparison import pages, run as comparison
from open_intelligence.core.foundation import Operation
from open_intelligence.data import output
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.protection import Output
from open_intelligence.documents import source_text

FORMAT = "open-intelligence/package-release/v1"
# What a package says of a document of which wording is hidden here (``_Texts``): that it is so, never what or why.
WITHHELD = ", ohne gesperrte Stellen"
WITHHELD_NOTE = ("Gesperrte Stellen sind ausgelassen („[gesperrt]“, bei kurzen Stellen abgeschnitten oder nur eine Lücke) "
                 "und werden nicht weitergegeben; ein Dokument mit solchen Stellen liegt nicht als Original bei. Die Vergleiche "
                 "sind ohne diese Stellen berechnet: Dort können Angaben wie „neu“, „geändert“ oder „gleich“ vom "
                 "Original abweichen.")
NOINDEX = '<meta name="robots" content="noindex,nofollow">'


class PackageError(ValueError):
    pass


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _suffix(content: bytes, content_type: str) -> str:
    if content.startswith(b"%PDF"):
        return ".pdf"
    kind = (content_type or "").split(";")[0].strip().lower()
    return {"application/json": ".json", "text/html": ".html", "application/xml": ".xml",
            "text/xml": ".xml"}.get(kind, ".txt")


def _software() -> str:
    try:
        return f"open-intelligence {metadata.version('open-intelligence')}"
    except metadata.PackageNotFoundError:
        return "open-intelligence (version unknown)"


class _Texts:
    """Where the comparison of a package takes its texts from (``comparison.run``, ``text``): the text of the stored
    original without the wording that is hidden at its place (``CaseStore.hidden_places``). Everything the package
    prints or counts is made from these texts: excerpts, pairs, full texts, Verlauf, ``ergebnis.json``, the check of
    the quotes of a report and so its pages, print versions and PDFs. ``read`` keeps what was hidden when, for the
    decision (``CaseSubject.made_from``)."""

    def __init__(self, store, authority, order: dict):
        self._store, self._authority, self._order = store, authority, order
        self.read: list[tuple] = []         # (SHA-256, representation, stored text, hidden places), in order

    def _named(self, sha256: str, pointer: str, *, whole: bool) -> str:
        """The key (S1, T1) of the document in the package and its member number, for ``case remove``; never its
        label. ``whole``: of every field of the record in the case, not only the one read."""
        def same(found, field):
            return found == sha256 and (whole or (field or "/text") == (pointer or "/text"))
        keys = [f"{prefix}{number}" for role, prefix in (("sources", "S"), ("targets", "T"))
                for number, item in enumerate(self._order[role], 1) if same(item["sha256"], item.get("json_pointer"))]
        members = [str(m.id) for m in self._store.compared(self._order["case"]) if same(m.sha256, m.pointer)]
        return f"{', '.join(keys)} (member {', '.join(members)})"

    def __call__(self, retrieval, content: bytes, pointer: str | None) -> tuple[str, str]:
        from open_intelligence.knowledge.store import KnowledgeError, without_places
        text, representation = source_text.text_of(retrieval, content, pointer)
        try:
            hidden = self._store.hidden_places(self._authority, retrieval.sha256, text, representation)
        except (KnowledgeError, sqlite3.Error) as error:
            said = str(error) if isinstance(error, KnowledgeError) else type(error).__name__
            if "schema version" in said:
                said += " ('knowledge migrate' brings it up to date)"
            named = self._named(retrieval.sha256, pointer or "", whole="was not found in its original" in said)
            raise PackageError("what is hidden of the documents of this case cannot be told now, so no package is "
                               f"made: {named}: {said}") from None
        self.read.append((retrieval.sha256, representation, text, hidden))
        return without_places(text, hidden.ranges), representation


def _original(ctx, authority, doc: dict) -> tuple[bytes, str]:
    """The stored original of ``doc``, read through the store and checked against its SHA-256."""
    holder, retrieval = source_text.find_by_sha(ctx, authority, doc["sha256"])
    retrieval, content = holder.read(retrieval.retrieval_id, authority=authority)
    if _sha(content) != doc["sha256"]:
        raise PackageError(f"{doc['key']}: stored original does not match its SHA-256")
    return content, retrieval.content_type


def _sources_page(record: dict, entries: list[dict]) -> str:
    rows = []
    for entry in entries:
        doc = entry["doc"]
        named = "Text ohne gesperrte Stellen" if entry.get("passages_withheld") else "Original im Paket"
        where = (f'<a href="{pages._e(entry["file"])}">{named}</a>' if entry.get("file") else "nicht im Paket")
        rows.append(f"<tr><td>{pages._e(doc['key'])}</td><td>{pages._e(doc['label'])}</td>"
                    f"<td>{pages._e(doc.get('date') or '')}</td>"
                    f"<td>{pages._link(doc.get('link'), 'Quelle')}</td>"
                    f"<td>{pages._e(entry['included'])}"
                    f"{WITHHELD if entry.get('passages_withheld') else ''}"
                    f"{' (' + pages._e(entry['permission']) + ')' if entry.get('permission') else ''}</td>"
                    f"<td>{where}</td><td><code>{pages._e(doc['sha256'])}</code></td></tr>")
    body = ('<p><a href="index.html">← Übersicht</a> · <a href="freigabe.html">Freigabevermerk</a></p>'
            f"<h1>Quellen</h1><p>{pages._e(record['title'])}</p>"
            "<p>Amtliche Dokumente liegen vollständig im Paket. Stellungnahmen und andere Dokumente, die "
            "urheberrechtlich geschützt sein können, sind nur als Ausschnitte enthalten; vollständig stehen sie "
            "in der verlinkten Quelle. Die Prüfsumme (SHA-256) gehört zum gespeicherten Original; wer das "
            "Dokument aus der Quelle lädt, kann sie vergleichen.</p>"
            + (f"<p>{WITHHELD_NOTE}</p>" if any(entry.get("passages_withheld") for entry in entries) else "") +
            '<div class="scroll"><table><tr><th>Kürzel</th><th>Dokument</th><th>Datum</th><th>Quelle</th>'
            "<th>Im Paket</th><th>Datei</th><th>SHA-256</th></tr>" + "".join(rows) + "</table></div>")
    return pages._page("Quellen", body)


def _release_page(note: dict) -> str:
    e = pages._e
    docs = "".join(f"<li>{e(d['key'])} {e(d['label'])}: {e(d['included'])}"
                   f"{WITHHELD if d.get('passages_withheld') else ''}"
                   f"{' – Erlaubnis: ' + e(d['permission']) if d.get('permission') else ''}</li>"
                   for d in note["documents"])
    body = ('<p><a href="index.html">← Übersicht</a> · <a href="quellen.html">Quellen</a></p>'
            "<h1>Freigabevermerk</h1>"
            f"<p>Dieses Paket wurde von <strong>{e(note['actor'])}</strong> am {e(note['created_at'][:10])} "
            f"für <strong>{e(note['recipient'])}</strong> erstellt.</p>"
            f"<p><strong>Zweck:</strong> {e(note['purpose'])}</p>"
            + (f"<p><strong>Bereitgestellt über:</strong> {e(note['hosting'])}</p>" if note.get("hosting") else "")
            + "<p>Es ist eine Weitergabe an bestimmte Personen, keine Veröffentlichung. Weitergabe an Dritte "
            "oder Nutzung für andere Zwecke bitte nur nach Rücksprache. Jede Seite trägt einen Hinweis an "
            "Suchmaschinen, sie nicht aufzunehmen (noindex).</p>"
            f"<p class=muted>Fall {e(note['case'])} · {e(note['software'])} · Auftrag SHA-256 "
            f"<code>{e(note['order_sha256'])}</code></p>"
            + ("<h2>Berichte</h2><ul>" + "".join(
                f'<li><a href="{e(r["page"])}">{e(r["title"])}</a> – {e(r["facts"]["Autorin"])}, Stand '
                f'{e(r["facts"]["Stand"])}; {len(r["quotes"])} geprüfte Zitate'
                + (f' · <a href="{e(r["pdf"])}">PDF</a>' if r["pdf"] else "") + "</li>"
                for r in note["reports"]) + "</ul>" if note.get("reports") else "")
            + f"<h2>Enthaltene Dokumente</h2><ul>{docs}</ul>"
            + (f"<p>{WITHHELD_NOTE}</p>" if any(d.get("passages_withheld") for d in note["documents"]) else "")
            + ("<h2>Neuere Fassungen der Quellen</h2><ul>" + "".join(
                f"<li>{e(n['label'])}: " + (
                    f"Die neueste gespeicherte Fassung der Quelle (abgerufen am {e(n['retrieved_at'])}) enthält "
                    "dieses Dokument nicht mehr." if n["kind"] == versions.GONE else
                    f"Die Quelle hat eine neuere Fassung (abgerufen am {e(n['retrieved_at'])}).")
                + f" Dieses Paket verwendet die Fassung SHA-256 <code>{e(n['used_sha256'][:12])}</code>….</li>"
                for n in note["newer_versions"]) + "</ul>" if note.get("newer_versions") else "")
            + "<p>Die vollständige Liste aller Dateien mit Prüfsummen steht in <a href=\"freigabe.json\">freigabe.json</a>.</p>"
            "<h2>Grenzen</h2><p>Die Seiten zeigen gemeinsamen Wortlaut und die Reihenfolge der Dokumente, nicht "
            "die Ursache einer Änderung. Angaben aus dem Lobbyregister sind Selbstangaben der Eintragenden. "
            "Ob eine Passage eine Aussage inhaltlich trägt, hat ein Mensch zu beurteilen.</p>")
    return pages._page("Freigabevermerk", body)


def _closing(note: dict, entries: list[dict], marks, facts: dict) -> str:
    e = pages._e
    full = sum(1 for x in entries if x["included"] == "vollständig")
    return ("<ul>"
            f"<li><strong>Grundlage:</strong> der Fall „{e(note['title'])}“ mit {len(entries)} Dokumenten, gespeichert "
            "über die amtlichen Schnittstellen (DIP, Lobbyregister) und von den Seiten der Ministerien; "
            f"{full} davon liegen der Webfassung vollständig bei, die übrigen als Ausschnitte."
            f"{' ' + WITHHELD_NOTE if any(x.get('passages_withheld') for x in entries) else ''}</li>"
            f"<li><strong>Werkzeug:</strong> {e(note['software'])}, Textvergleich {e(note['method'])}, ohne "
            "Sprachmodell. Er findet gemeinsamen Wortlaut und liest die Änderungen der Fassungen.</li>"
            f"<li><strong>Hilfsmittel beim Schreiben:</strong> {e(facts['Hilfsmittel'])}.</li>"
            f"<li><strong>Prüfschritte:</strong> {len(marks.quotes)} markierte wörtliche Zitate und {marks.count} Verweise "
            "wurden beim Bau des Pakets maschinell gegen die gespeicherten Texte geprüft; ein markiertes Zitat, das "
            "nicht wörtlich im Text steht, oder ein unbekannter Verweis hätte den Bau abgebrochen. Jedes Original ist "
            "mit seiner Prüfsumme (SHA-256) verzeichnet. "
            + (f"Ob die Zitate die Aussagen inhaltlich tragen, hat {e(facts['Geprüft durch'])} beurteilt.</li>"
               if report_mod.reviewed(facts) else
               "Ob die Zitate die Aussagen inhaltlich tragen, ist davon getrennt zu beurteilen und noch nicht geprüft.</li>")
            + "<li><strong>Grenzen:</strong> Die Auswertung zeigt Reihenfolge und Übereinstimmung, nicht Ursache. "
            "Gespräche, Anhörungen und Abstimmungen zwischen Ministerien sind nicht erfasst. Angaben aus dem "
            "Lobbyregister sind Selbstangaben. Texte aus PDF-Dateien wurden maschinell ausgelesen.</li></ul>")


def _appendix(note: dict, entries: list[dict]) -> str:
    """Sources and release for the print version: links only to the official sources (V3)."""
    e = pages._e
    rows = "".join(f"<li>{e(x['doc']['label'])}{', ' + e(x['doc']['date']) if x['doc'].get('date') else ''}: "
                   f"{pages._link(x['doc'].get('link'), 'Quelle')} <span class=muted>(SHA-256 "
                   f"{e(x['doc']['sha256'][:16])}…)</span></li>" for x in entries)
    return (f'<h2 id="quellen">Quellen</h2><ol>{rows}</ol>'
            f'<h2 id="freigabe">Freigabe</h2><p>Erstellt von {e(note["actor"])} am {e(note["created_at"][:10])} für '
            f'{e(note["recipient"])}. Zweck: {e(note["purpose"])}. Weitergabe an Dritte oder Nutzung für andere '
            "Zwecke bitte nur nach Rücksprache.</p>")


def _write_reports(out: Path, reports, marks: dict, record: dict, entries: list[dict], note: dict, pdf: bool) -> list:
    """The reports as pages (the first one is the start page; the case overview moves to
    ``uebersicht.html``), their print versions and PDFs."""
    (out / "index.html").rename(out / "uebersicht.html")
    for page in out.glob("*.html"):
        text = page.read_text(encoding="utf-8")
        if 'href="index.html"' in text:
            page.write_text(text.replace('href="index.html"', 'href="uebersicht.html"'), encoding="utf-8")
    done = []
    for number, item in enumerate(reports):
        closing = _closing(note, entries, marks[item.name], item.meta)
        printed = out / f"{item.name}-druck.html"
        printed.write_text(report_mod.page(item, marks[item.name], mode="print", nav="", closing=closing,
                                           appendix=_appendix(note, entries)), encoding="utf-8")
        # ``out`` is the content of a staging; the staging itself (its parent) is where Chrome works, and it
        # is removed with it: nothing of the browser's profile is part of the package
        made = pdf and report_mod.print_pdf(printed, out / f"{item.name}.pdf", scratch=out.parent / "chrome")
        done.append({"name": item.name, "title": item.title, "source": item.source, "source_sha256": _sha(item.raw),
                     "facts": item.meta, "page": "index.html" if number == 0 else f"{item.name}.html",
                     "print_page": printed.name, "pdf": f"{item.name}.pdf" if made else None,
                     "marks": marks[item.name].count, "quotes": marks[item.name].quotes})
    for item, entry in zip(reports, done):
        others = " · ".join(f'<a href="{pages._e(x["page"])}">{pages._e(x["title"])}</a>'
                            for x in done if x is not entry)
        nav = ('<p class="muted"><a href="uebersicht.html">Alle Seiten der Auswertung</a> · '
               '<a href="quellen.html">Quellen und Originale</a> · <a href="freigabe.html">Freigabevermerk</a>'
               + (f' · <a href="{pages._e(entry["pdf"])}">als PDF</a>' if entry["pdf"]
                  else f' · <a href="{pages._e(entry["print_page"])}">Druckfassung</a>')
               + (f" · {others}" if others else "") + "</p>")
        (out / entry["page"]).write_text(
            report_mod.page(item, marks[item.name], mode="web", nav=nav,
                            closing=_closing(note, entries, marks[item.name], item.meta)), encoding="utf-8")
    return done


def _finish(path: Path, note: str = "") -> None:
    """What every page of the package carries: the hint to search engines, and ``note`` where the page does not say
    it yet."""
    text = done = path.read_text(encoding="utf-8")
    if NOINDEX not in done:
        done = done.replace('<meta charset="utf-8">', '<meta charset="utf-8">' + NOINDEX, 1)
    if note not in done:
        done = done.replace("<main>", f'<main><p class="note">{note}</p>', 1)
    if done != text:
        path.write_text(done, encoding="utf-8")


def build(store, name: str, out: Path, *, recipient: str, purpose: str, actor: str, store_root: str,
          workspace: str | None, full_text: dict[str, str] | None = None, hosting: str = "",
          reports: list[Path] = (), pdf: bool = True, keep_names_from: Path | None = None,
          reports_confirmed: bool = False) -> dict:
    """Write the package for case ``name`` into the empty or missing folder ``out``, record the
    release in the case and return the release note. With ``reports`` (Markdown files) the first
    report becomes the start page and every report is also printed as a PDF (unless ``pdf`` is
    false or no Chrome is installed). With ``keep_names_from`` (the ``ergebnis.json`` of a package
    already handed out) every Vorschrift keeps the page name it had there, so links already sent
    still lead to the same Vorschrift (see ``keep_page_names``). Nothing is left in ``out`` when a
    step fails."""
    recipient, purpose, full_text = recipient.strip(), purpose.strip(), dict(full_text or {})
    if not recipient or not purpose:
        raise PackageError("a package needs --recipient and --purpose")
    if any(not reason.strip() or len(reason) > 500 or any(ord(c) < 32 for c in reason)
           for reason in full_text.values()):
        raise PackageError("--full-text needs KEY=REASON (the permission, e.g. who allowed it and when; one line "
                           "of at most 500 characters)")
    out = Path(out)
    # checked before any folder is made (datenschicht-2): a target in the store leaves nothing there
    if output.in_store(out.resolve(), store.ctx.root):
        raise PackageError("the folder of a package must lie outside the store")
    if out.exists() and not out.is_dir():
        raise PackageError("the target of a package is a file, it is not a folder; a package is always written "
                           "into a new folder")
    if out.exists() and any(out.iterdir()):
        raise PackageError(f"{out} is not empty; a package is always written into a new folder")
    # the operator's command, with recipient and purpose, is the consent to hand the package on (REFERENCE)
    authority = cli_common.operator_authority(actor, {Operation.READ, Operation.REFERENCE, Operation.PROCESS})
    # What the package carries beside the documents, and what was typed into the case, follows the one rule of
    # typed fields (Paket 9, owner decision 7): asked before anything is built, and once more by the decision
    # inside the transaction that records the release (``CaseSubject.facts``), before anything is recorded.
    fields = package_fields(recipient, purpose, hosting, full_text)
    _refuse_fields(store, name, authority, fields)
    if reports and not reports_confirmed:
        # A report is a text from outside the store. The operator says expressly where it comes from and that
        # it may be passed on; the statement is recorded in the release note. No check here can replace it.
        raise PackageError("a package with reports needs the operator's confirmation (--confirm-report-origin): "
                           + REPORT_CONFIRMATION)
    parsed = []
    for number, path in enumerate(reports):
        raw = _report_bytes(store.ctx, authority, Path(path))
        item = report_mod.parse(raw, Path(path).name)
        item.name = item.name or ("auswertung" if number == 0 else f"auswertung-{number + 1}")
        parsed.append(item)
    if len({r.name for r in parsed}) != len(parsed):
        raise PackageError("two reports have the same Kurzname")
    previous = _earlier_names(Path(keep_names_from)) if keep_names_from else None
    # The subject is made before anything of the case is read: it is bound to the case as it is now, and the
    # decision refuses if a document leaves the case, or is exchanged, while the package is made.
    out.parent.mkdir(parents=True, exist_ok=True)
    # Made in a staging inside the store (ADR-079): nothing lies in ``out`` before the decision. The staging comes
    # before anything of the case is read (E-3), the subject right after it, bound to the case as it is then.
    with output.staging(store.ctx) as stage:
        from open_intelligence.knowledge import store as knowledge_store   # the marks of the wordings
        # every database it reads is whole, before anything is read (#207 Paket 12)
        stage.check_whole(also=knowledge_store.passing_on_marks)
        subject = store.output_subject(name)
        # made from the subject's reading of the case only (``CaseSubject.store``, Paket 9, owner decision 3)
        order_bytes = (json.dumps(subject.store.order(name, workspace=workspace), indent=1, ensure_ascii=False)
                       + "\n").encode()
        note, full, permitted, texts, carried = _build(
            subject.store, name, stage.path, order_bytes, recipient=recipient, purpose=purpose, actor=actor,
            store_root=store_root, workspace=workspace, full_text=full_text, hosting=hosting, reports=parsed, pdf=pdf,
            previous=previous, confirmation={"by": actor, "statement": REPORT_CONFIRMATION} if parsed else None)
        # every member counts (the coverage page reads them all); every document that goes out in full is named
        # so, with the permission the operator recorded where the source itself does not allow it
        subject.made_from(full_text=full, permissions=permitted, fields=fields, texts=texts,
                          carried=carried)
        if parsed:
            # Checked once more, right before the decision: what was blocked, withdrawn or shared while the
            # package was built counts (the same check as before the build, on the bytes that were built in).
            for item in parsed:
                _report_obstacles(store.ctx, authority, item.source, item.raw.decode("utf-8"))
        try:
            # In the transaction that records the release: the decision for exactly these files, their move
            # into ``out``, then the commit. A refusal records nothing and moves nothing.
            # the locks of the release first, then the transaction of the case database (#192, 5.3)
            # recorded with every member the decision checks, for ``CaseStore.released``; ``freigabe.json`` in the
            # folder stays as written (Paket 10)
            recorded = {**note, "checked_originals": list(subject.originals())}
            with stage.locked(out), store.recording_release(name, recorded, actor=actor):
                stage.release(authority, subject, Output.THIRD_PARTY, f"package for {recipient}: {purpose}", out)
        except BaseException as error:
            # No release was recorded. Whatever of the package reached ``out`` is taken back by the writer (only
            # what it placed itself); if that is not possible, the error says where it lies.
            output.undo(stage, error)
            raise
    return note


def package_fields(recipient: str, purpose: str, hosting: str, full_text: dict[str, str]) -> dict[str, str]:
    """The fields a package carries beside its documents, by the name a message gives them (never their wording)."""
    return {"the recipient": recipient, "the purpose": purpose, "the hosting": hosting,
            **{f"the reason for the full text of {key}": reason for key, reason in full_text.items()}}


def _carried(documents: list[dict], reports) -> dict[str, str]:
    """What a package holds that nobody typed as a field, by the name a message gives it: the address of each
    document (of a member without a link the one it was fetched from), its record id (the file name of an original
    imported by hand), and each report as written and as its page shows it, with its file name (the
    Kurzname stands in the text)."""
    from open_intelligence.knowledge.articles import APART       # the knowledge layer imports cases
    return {**{f"the link of {d['key']}": link_forms(d["link"]) for d in documents if d.get("link")},
            **{f"the file name or record id of {d['key']}": _name_forms(d["record_id"]) for d in documents
               if d.get("record_id")},
            **{f"the text of report {n}": APART.join([r.raw.decode("utf-8"), *r.shown])
               for n, r in enumerate(reports, 1)},
            **{f"the file name of report {n}": _name_forms(r.source) for n, r in enumerate(reports, 1)}}


def _name_forms(name: str) -> str:
    """A file name as it is written, without its ending, and with its words told apart (``read_forms``)."""
    from open_intelligence.knowledge.articles import APART       # the knowledge layer imports cases
    return APART.join(form for given in (name, Path(name).stem) for form in read_forms(given))


def _refuse_fields(store, name: str, authority, fields: dict) -> None:
    refusal = store.fields_refusal(name, authority, fields, "package")
    if refusal:
        raise PackageError(refusal)


_CHAIN_ID = re.compile(r"[VA][1-9][0-9]{0,5}")
REPORT_CONFIRMATION = ("the reports are texts of the operator or of persons who allowed their use; they hold no "
                       "content of another workspace and nothing that may not be passed on to the recipient")


def _report_bytes(ctx, authority, path: Path) -> bytes:
    """A Markdown report the operator hands in (ADR-079, review of checkpoint 2, B4). It is a file from outside
    the store, written by a person; its marks and quotes are checked against the case when the package is
    built (``report.check``). Checked here, before anything is built, is where it comes from and that it does
    not carry protected content of this workspace past the checks of the knowledge layer:

    - a file inside the store is no report (an analysis record, a staging, a stored original);
    - a working copy of an article, a text that cites claims or shares, and a text that repeats hidden or
      shared wording are refused (``knowledge.articles.foreign_text_obstacles``).

    The limit: what a person wrote in their own words about protected content is not recognized."""
    if output.in_store(path, ctx.root):     # also another spelling of the store (#207 Paket 13)
        raise PackageError(f"--report {path.name}: a file inside the store is no report")
    # the release note names the file; a refusal must not repeat the name
    if _foreign(ctx, authority, _name_forms(path.name)):
        raise PackageError("the file name of a report repeats hidden or shared wording, or cannot be checked now")
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw                      # ``report.parse`` refuses it with its own message
    _report_obstacles(ctx, authority, path.name, text)
    return raw


def _report_obstacles(ctx, authority, name: str, text: str) -> None:
    """Refuse a report that carries protected content of this workspace, as far as that can be recognized:
    by its own statement, by its marks, and by wording that is hidden here or shared with this workspace.

    **What this does not recognize:** content of another workspace that was never shared with this one (this
    workspace cannot read it, so it cannot compare), a paraphrase, a translation, a summary, numbers or names
    taken from protected content. That is why the operator confirms the origin of every report."""
    obstacles = _foreign(ctx, authority, text)
    if obstacles:
        raise PackageError(f"--report {name}: {obstacles[0]}"
                           + (f" (and {len(obstacles) - 1} more)" if len(obstacles) > 1 else ""))


def _foreign(ctx, authority, text: str) -> list[str]:
    from open_intelligence.knowledge.articles import foreign_text_obstacles   # the knowledge layer imports cases
    from open_intelligence.knowledge.store import READ_OPERATIONS
    reader = cli_common.operator_authority(authority.actor, set(READ_OPERATIONS) | {Operation.REFERENCE})
    return foreign_text_obstacles(ctx, reader, text)


def _earlier_names(path: Path) -> dict:
    """The ``ergebnis.json`` of a package already handed out, for the page names only. It is a file from
    outside the store; of what it holds, only the ids of its Vorschriften reach the new package (as page names
    and in the release note), so each must have the form of such an id."""
    try:
        previous = json.loads(path.read_bytes())
    except (OSError, ValueError):
        raise PackageError("--keep-page-names: not a readable ergebnis.json") from None
    history = previous.get("history") if isinstance(previous, dict) else None
    if not isinstance(history, dict):
        raise PackageError("--keep-page-names: the file holds no Verlauf (not the ergebnis.json of a package)")
    for part in (history, history.get("amended") or {}):
        chains = part.get("chains", []) if isinstance(part, dict) else None
        if not isinstance(chains, list) or any(
                not isinstance(chain, dict) or not isinstance(chain.get("id"), str)
                or not _CHAIN_ID.fullmatch(chain["id"]) for chain in chains):
            raise PackageError("--keep-page-names: a Vorschrift there has a page name that is none (V1, A2, …)")
    return previous


def _chain_key(chain: dict, versions: list[str]) -> str:
    """What a chain is about, stable across runs: the amended unit ("MinStG|§ 18"), or the
    Artikel and number of a Vorschrift in its latest version together with the version it first
    appears in. A number can be used twice (§ 1 struck, later a new § 1); the first version
    keeps the two apart."""
    if "unit" in chain:
        return chain["unit"]
    numbered = [(v, s) for v, s in enumerate(chain["steps"]) if s and "number" in s]
    (first, _), (_, last) = numbered[0], numbered[-1]
    since = versions[first] if first < len(versions) else str(first)
    return f"{last.get('article') or ''}/{last['number']}@{since}"


def _keyed(chains: list[dict], versions: list[str]) -> list[tuple[str, int]]:
    """A key per chain that no other chain of the list has: chains that still share a key are
    told apart by their order."""
    seen: dict[str, int] = {}
    keys = []
    for chain in chains:
        key = _chain_key(chain, versions)
        keys.append((key, seen.get(key, 0)))
        seen[key] = seen.get(key, 0) + 1
    return keys


def _spans(chain: dict) -> list[tuple[int, int, int]]:
    return [(index, i["start"], i["end"]) for index, step in enumerate(chain["steps"]) if step
            for i in step.get("instructions", [])]


def keep_page_names(record: dict, previous: dict) -> dict:
    """Give every chain of ``record`` the id (and so the page name) it had in ``previous``, the
    result of an earlier package; chains that are new get the next free ids. A chain of ``previous``
    that no longer exists is ``moved`` to the chain that now holds its instructions (the same text
    spans in the same version), or to none. Every old id goes to at most one chain.
    Returns {"kept", "new", "moved": {old id: new id or None}}."""
    history, old_history = record.get("history") or {}, previous.get("history") or {}
    summary = {"kept": 0, "new": 0, "moved": {}}
    for part, prefix in ((None, "V"), ("amended", "A")):
        here, before = ((h.get(part) or {}) if part else h for h in (history, old_history))
        chains, old = here.get("chains", []), before.get("chains", [])
        old_ids = dict(zip(_keyed(old, before.get("versions", [])), (c["id"] for c in old)))
        if len(set(old_ids.values())) != len(old):
            raise PackageError("the earlier package gives one page name to two Vorschriften")
        free = max([int(i[1:]) for i in old_ids.values()] or [0]) + 1
        given = set()
        for chain, key in zip(chains, _keyed(chains, here.get("versions", []))):
            if key in old_ids:
                chain["id"] = old_ids[key]
                given.add(chain["id"])
                summary["kept"] += 1
            else:
                chain["id"], free = f"{prefix}{free}", free + 1
                summary["new"] += 1
        for gone in (c for c in old if c["id"] not in given):
            spans = set(_spans(gone))
            heir = next((c for c in chains if any(
                v == w and s < f and t < e for v, s, e in spans for w, t, f in _spans(c))), None)
            summary["moved"][gone["id"]] = heir["id"] if heir else None
    return summary


def _chain_ids(record: dict) -> list[str]:
    history = record.get("history") or {}
    return [c["id"] for c in [*history.get("chains", []), *(history.get("amended") or {}).get("chains", [])]]


def _write_moved_pages(out: Path, record: dict, moved: dict) -> None:
    """A page under each old name that no longer has a Vorschrift of its own, pointing to the
    Vorschrift that now holds its content (or to the overview)."""
    from open_intelligence.comparison import history_pages
    chains = {c["id"]: c for c in (record.get("history") or {}).get("chains", [])}
    chains |= {c["id"]: c for c in ((record.get("history") or {}).get("amended") or {}).get("chains", [])}
    e = pages._e
    for old_id, new_id in moved.items():
        name = f"geaendert-{old_id}.html" if old_id.startswith("A") else f"vorschrift-{old_id}.html"
        heir = chains.get(new_id)
        if heir:
            target = history_pages.page_name(heir["id"])
            label = heir.get("label") or target
            body = (f'<p><a href="verlauf.html">← Verlauf</a></p><h1>Diese Seite ist umgezogen</h1>'
                    f'<p>Der Inhalt wird jetzt unter <a href="{e(target)}">{e(label)}</a> geführt.</p>')
            head = f'<meta http-equiv="refresh" content="0; url={e(target)}">'
        else:
            body = ('<p><a href="verlauf.html">← Verlauf</a></p><h1>Diese Seite gibt es nicht mehr</h1>'
                    '<p>Die Vorschrift wird in dieser Fassung des Pakets nicht mehr gesondert geführt; siehe '
                    '<a href="verlauf.html">Verlauf</a>.</p>')
            head = ""
        page = pages._page("Seite umgezogen", body)
        (out / name).write_text(page.replace('<meta charset="utf-8">', '<meta charset="utf-8">' + head, 1),
                                encoding="utf-8")


def _build(store, name, out, order_bytes, *, recipient, purpose, actor, store_root, workspace, full_text,
           hosting, reports, pdf, previous=None, confirmation=None) -> tuple[dict, list[str], dict[str, str], list[tuple],
                                                                                dict[str, str]]:
    """Write the package into the staging ``out``; (release note, SHA-256 of every document that goes out in
    full, for those among them that go out on a recorded permission: SHA-256 -> the permission, the stored
    texts it was made from with what was hidden of them: ``_Texts.read``, and what else it holds: ``_carried``)."""
    (out / "auftrag.json").write_bytes(order_bytes)
    order = comparison.load_order(out / "auftrag.json")
    # the context is the case store's, handed in by the adapter (B-16), not one made here from names
    ctx = store.ctx
    reader = cli_common.operator_authority(actor, {Operation.READ, Operation.PROCESS})
    texts = _Texts(store, reader, order)
    try:
        result = comparison.run(order, actor=actor, ctx=ctx, authority=reader, text=texts)
    except (source_text.OriginalError, StoreError, OSError) as error:
        # what a message may say of it is ``comparison.refusal``'s rule, as for ``compare``: an original that may not
        # be shown here now is named by its key (S1, T1) and its state alone (Paket 8); the kind of error stays
        said = comparison.refusal(ctx, reader, error)
        if said == str(error):
            raise
        if isinstance(error, StoreError):
            raise StoreError(error.code, said) from None
        raise (source_text.OriginalError if isinstance(error, source_text.OriginalError) else OSError)(said) from None
    record, documents = result.record, result.documents
    withheld = set()                        # keys of the documents a hidden quote rests on
    for doc, (*_, hidden) in zip(documents, texts.read, strict=True):
        doc["hidden_ranges"] = hidden.ranges        # of the documents with their text, not of the record
        if hidden.quotes:
            withheld.add(doc["key"])
    keys = {d["key"] for d in documents}
    unknown = sorted(set(full_text) - keys)
    if unknown:
        raise PackageError(f"--full-text names unknown documents: {', '.join(unknown)} (known: {', '.join(sorted(keys))})")
    disclosure = {d["key"]: ctx.disclosure(d["sha256"], authority=reader) for d in documents}
    for key in sorted(full_text):
        if disclosure[key].barred:
            raise PackageError(f"--full-text {key}: not allowed for this source ({disclosure[key].reason}); "
                               "the package shows excerpts and quotes only")
    # Excerpts: every document that may not be passed on in full (not an official source, or a ban of its
    # source or of any stored copy), unless the operator recorded a permission for it.
    excerpts = frozenset(key for key, decided in disclosure.items() if not decided.full and key not in full_text)
    for entry in record["documents"]:
        if entry["key"] in excerpts:
            entry["excerpt_only"] = True

    ids = _chain_ids(record)
    kept = keep_page_names(record, previous) if previous else None
    result = result.renamed(dict(zip(ids, _chain_ids(record))))
    marks, cited = {}, {}
    for item in reports:
        marks[item.name] = report_mod.Marks(record, documents)
        report_mod.check(item, marks[item.name])
        for key, ranges in marks[item.name].cited.items():
            cited.setdefault(key, []).extend(ranges)
    pages.render(result, out, excerpts=excerpts, cited=cited)
    if kept:
        _write_moved_pages(out, record, kept["moved"])

    authority = reader
    entries = []
    for doc in documents:
        entry = {"doc": doc}
        if doc["key"] in excerpts:
            entry["included"] = "Ausschnitte"
        elif disclosure[doc["key"]].full and doc["key"] in withheld:
            # the page shows the text without the hidden places; the file cannot be given without them
            entry["included"] = "vollständig"
        elif disclosure[doc["key"]].full:
            content, content_type = _original(ctx, authority, doc)
            entry |= {"included": "vollständig",
                      "file": f"originale/{doc['key']}-{doc['sha256'][:12]}{_suffix(content, content_type)}"}
            (out / entry["file"]).parent.mkdir(exist_ok=True)
            (out / entry["file"]).write_bytes(content)
        else:  # permission given: the compared text, never the stored register entry
            entry |= {"included": "vollständig", "permission": full_text[doc["key"]].strip(),
                      "file": f"originale/{doc['key']}-{doc['sha256'][:12]}.txt"}
            (out / entry["file"]).parent.mkdir(exist_ok=True)
            (out / entry["file"]).write_text(doc["text"], encoding="utf-8")
        if doc["key"] in withheld:
            entry["passages_withheld"] = True
        entries.append(entry)
    (out / "quellen.html").write_text(_sources_page(record, entries), encoding="utf-8")
    cov = coverage.build(store, name, authority)
    (out / "abdeckung.html").write_text(coverage.page(cov), encoding="utf-8")

    note = {"format": FORMAT, "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "case": name, "title": record["title"], "recipient": recipient, "purpose": purpose, "actor": actor,
            "context": record["context"], "software": _software(), "method": record["method"],
            "order_sha256": order["_sha256"], "coverage": {"organisations": cov["counts"],
                                                           "searches": len(cov["searches"]),
                                                           "cut_off": len(cov["cut_off"])}, **({"page_names_kept": kept} if kept else {}), **({"hosting": hosting.strip()} if hosting.strip() else {}),
            "documents": [{"key": e["doc"]["key"], "label": e["doc"]["label"], "provider": e["doc"]["provider"],
                           "sha256": e["doc"]["sha256"], "link": e["doc"].get("link"), "included": e["included"],
                           **({"file": e["file"]} if e.get("file") else {}),
                           **({"permission": e["permission"]} if e.get("permission") else {}),
                           **({"passages_withheld": True} if e.get("passages_withheld") else {})}
                          for e in entries]}
    index = out / "index.html"
    index.write_text(index.read_text(encoding="utf-8").replace(
        "<main>", f'<main><p class="note">Auswertungspaket für {pages._e(recipient)} · '
                  '<a href="quellen.html">Quellen und Originale</a> · <a href="abdeckung.html">Quellenabdeckung</a> · '
                  '<a href="freigabe.html">Freigabevermerk</a></p>', 1),
        encoding="utf-8")
    # A compared document whose source has a newer stored version is named in the release note (r4-faelle-1):
    # the package keeps the version the case uses, never silently.
    # A member whose original may not be shown here now is named by none (versions.newer_shown; Paket 8).
    shown = store.members_shown(name, authority=reader, members=store.compared(name))
    newer = list(versions.newer_shown(store, shown, authority=reader).values())
    if newer:
        note["newer_versions"] = [{"label": n.member.label.removesuffix(CANDIDATE_SUFFIX), "kind": n.kind,
                                   "used_sha256": n.member.sha256, "retrieved_at": n.retrieved_at[:10]}
                                  for n in newer]
    if reports:
        note["reports_confirmation"] = confirmation   # the operator's statement on origin and passing on
        note["reports"] = _write_reports(out, reports, marks, record, entries, note, pdf)
    (out / "freigabe.html").write_text(_release_page(note), encoding="utf-8")
    for page in out.glob("*.html"):
        # comparisons are made from texts without the hidden places, so every page says it
        _finish(page, WITHHELD_NOTE if withheld else "")
    files = sorted(p for p in out.rglob("*") if p.is_file())
    note["files"] = [{"path": p.relative_to(out).as_posix(), "sha256": _sha(p.read_bytes())} for p in files]
    note["manifest_sha256"] = _sha(json.dumps(note["files"], sort_keys=True).encode())
    (out / "freigabe.json").write_text(json.dumps(note, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    whole = [e for e in entries if e["included"] == "vollständig"]
    return (note, [e["doc"]["sha256"] for e in whole],
            {e["doc"]["sha256"]: e["permission"] for e in whole if e.get("permission")}, texts.read,
            _carried(documents, reports))


def put_out_order(store, name: str, out, *, workspace: str | None, authority) -> dict:
    """The comparison order of a case as the new file ``out``: an output to third parties (it names the
    case's documents, their labels, notes and links), decided and put out by the writer."""
    out = Path(out)
    with output.staging(store.ctx) as stage:     # before anything of the case is read (E-3)
        from open_intelligence.knowledge import store as knowledge_store   # the marks of the wordings
        # every database it reads is whole, before anything is read (#207 Paket 12)
        stage.check_whole(also=knowledge_store.passing_on_marks)
        subject = store.output_subject(name)     # before the order is read: bound to the case as it is now
        # made from the subject's reading of the case only (Paket 9, owner decision 3); refuses a hidden original
        # what was typed into the case follows the one rule of typed fields, for the whole case as for a package
        # (Paket 10, owner decision 3 of 19.12.2026): asked here, on the reading, and once more by the decision
        # (``made_from(fields={})``)
        refusal = subject.store.fields_refusal(name, authority, {}, "order file")
        if refusal:
            raise PackageError(refusal)
        order = subject.store.shown_order(name, workspace=workspace, authority=authority)
        text = json.dumps(order, indent=1, ensure_ascii=False) + "\n"
        subject.made_from([item["sha256"] for role in ("sources", "targets") for item in order[role]], fields={})
        (stage.path / out.name).write_text(text, encoding="utf-8")
        return stage.release(authority, subject, Output.THIRD_PARTY, f"comparison order of case {name}", out,
                             single=out.name)
