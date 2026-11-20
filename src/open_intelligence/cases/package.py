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

The local view of ``case compare`` is not affected.
"""

from datetime import UTC, datetime
import hashlib
from importlib import metadata
import json
from pathlib import Path

from open_intelligence import cli_common
from open_intelligence.comparison import pages, run as comparison
from open_intelligence.core.foundation import Operation

FORMAT = "open-intelligence/package-release/v1"
OFFICIAL_PROVIDERS = frozenset({"dip", "ministry-draft-bill"})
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


def _original(ctx, authority, doc: dict) -> tuple[bytes, str]:
    """The stored original of ``doc``, read through the store and checked against its SHA-256."""
    holder, retrieval = comparison.find_by_sha(ctx, authority, doc["sha256"])
    retrieval, content = holder.read(retrieval.retrieval_id, authority=authority,
                                     current=cli_common.current_restrictions(retrieval))
    if _sha(content) != doc["sha256"]:
        raise PackageError(f"{doc['key']}: stored original does not match its SHA-256")
    return content, retrieval.content_type


def _sources_page(record: dict, entries: list[dict]) -> str:
    rows = []
    for entry in entries:
        doc = entry["doc"]
        where = (f'<a href="{pages._e(entry["file"])}">Original im Paket</a>' if entry.get("file") else "nicht im Paket")
        rows.append(f"<tr><td>{pages._e(doc['key'])}</td><td>{pages._e(doc['label'])}</td>"
                    f"<td>{pages._e(doc.get('date') or '')}</td>"
                    f"<td>{pages._link(doc.get('link'), 'Quelle')}</td>"
                    f"<td>{pages._e(entry['included'])}"
                    f"{' (' + pages._e(entry['permission']) + ')' if entry.get('permission') else ''}</td>"
                    f"<td>{where}</td><td><code>{pages._e(doc['sha256'])}</code></td></tr>")
    body = ('<p><a href="index.html">← Übersicht</a> · <a href="freigabe.html">Freigabevermerk</a></p>'
            f"<h1>Quellen</h1><p>{pages._e(record['title'])}</p>"
            "<p>Amtliche Dokumente liegen vollständig im Paket. Stellungnahmen und andere Dokumente, die "
            "urheberrechtlich geschützt sein können, sind nur als Ausschnitte enthalten; vollständig stehen sie "
            "in der verlinkten Quelle. Die Prüfsumme (SHA-256) gehört zum gespeicherten Original; wer das "
            "Dokument aus der Quelle lädt, kann sie vergleichen.</p>"
            '<div class="scroll"><table><tr><th>Kürzel</th><th>Dokument</th><th>Datum</th><th>Quelle</th>'
            "<th>Im Paket</th><th>Datei</th><th>SHA-256</th></tr>" + "".join(rows) + "</table></div>")
    return pages._page("Quellen", body)


def _release_page(note: dict) -> str:
    e = pages._e
    docs = "".join(f"<li>{e(d['key'])} {e(d['label'])}: {e(d['included'])}"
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
            f"<h2>Enthaltene Dokumente</h2><ul>{docs}</ul>"
            "<p>Die vollständige Liste aller Dateien mit Prüfsummen steht in <a href=\"freigabe.json\">freigabe.json</a>.</p>"
            "<h2>Grenzen</h2><p>Die Seiten zeigen gemeinsamen Wortlaut und die Reihenfolge der Dokumente, nicht "
            "die Ursache einer Änderung. Angaben aus dem Lobbyregister sind Selbstangaben der Eintragenden. "
            "Ob eine Passage eine Aussage inhaltlich trägt, hat ein Mensch zu beurteilen.</p>")
    return pages._page("Freigabevermerk", body)


def _noindex(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    if NOINDEX not in text:
        path.write_text(text.replace('<meta charset="utf-8">', '<meta charset="utf-8">' + NOINDEX, 1),
                        encoding="utf-8")


def build(store, name: str, out: Path, *, recipient: str, purpose: str, actor: str, store_root: str,
          workspace: str | None, full_text: dict[str, str] | None = None, hosting: str = "") -> dict:
    """Write the package for case ``name`` into the empty or missing folder ``out``, record the
    release in the case and return the release note."""
    recipient, purpose, full_text = recipient.strip(), purpose.strip(), dict(full_text or {})
    if not recipient or not purpose:
        raise PackageError("a package needs --recipient and --purpose")
    if any(not reason.strip() for reason in full_text.values()):
        raise PackageError("--full-text needs KEY=REASON (the permission, e.g. who allowed it and when)")
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise PackageError(f"{out} is not empty; a package is always written into a new folder")
    order_bytes = (json.dumps(store.order(name, workspace=workspace), indent=1, ensure_ascii=False) + "\n").encode()
    out.mkdir(parents=True, exist_ok=True)
    (out / "auftrag.json").write_bytes(order_bytes)
    try:
        order = comparison.load_order(out / "auftrag.json")
        record, documents = comparison.run(order, store=store_root, actor=actor, workspace=workspace)
    except BaseException:
        (out / "auftrag.json").unlink()
        raise
    keys = {d["key"] for d in documents}
    unknown = sorted(set(full_text) - keys)
    if unknown:
        raise PackageError(f"--full-text names unknown documents: {', '.join(unknown)} (known: {', '.join(sorted(keys))})")
    excerpts = frozenset(d["key"] for d in documents
                         if d["provider"] not in OFFICIAL_PROVIDERS and d["key"] not in full_text)
    for entry in record["documents"]:
        if entry["key"] in excerpts:
            entry["excerpt_only"] = True

    pages.render(record, documents, out, excerpts=excerpts)

    authority = cli_common.operator_authority(actor, {Operation.READ, Operation.PROCESS})
    ctx = cli_common.context(store_root, workspace)
    entries = []
    for doc in documents:
        entry = {"doc": doc}
        if doc["key"] in excerpts:
            entry["included"] = "Ausschnitte"
        elif doc["provider"] in OFFICIAL_PROVIDERS:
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
        entries.append(entry)
    (out / "quellen.html").write_text(_sources_page(record, entries), encoding="utf-8")

    note = {"format": FORMAT, "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "case": name, "title": record["title"], "recipient": recipient, "purpose": purpose, "actor": actor,
            "context": record["context"], "software": _software(), "method": record["method"],
            "order_sha256": order["_sha256"], **({"hosting": hosting.strip()} if hosting.strip() else {}),
            "documents": [{"key": e["doc"]["key"], "label": e["doc"]["label"], "provider": e["doc"]["provider"],
                           "sha256": e["doc"]["sha256"], "link": e["doc"].get("link"), "included": e["included"],
                           **({"file": e["file"]} if e.get("file") else {}),
                           **({"permission": e["permission"]} if e.get("permission") else {})}
                          for e in entries]}
    (out / "freigabe.html").write_text(_release_page(note), encoding="utf-8")
    index = out / "index.html"
    index.write_text(index.read_text(encoding="utf-8").replace(
        "<main>", f'<main><p class="note">Auswertungspaket für {pages._e(recipient)} · '
                  '<a href="quellen.html">Quellen und Originale</a> · <a href="freigabe.html">Freigabevermerk</a></p>', 1),
        encoding="utf-8")
    for page in out.glob("*.html"):
        _noindex(page)
    files = sorted(p for p in out.rglob("*") if p.is_file())
    note["files"] = [{"path": p.relative_to(out).as_posix(), "sha256": _sha(p.read_bytes())} for p in files]
    note["manifest_sha256"] = _sha(json.dumps(note["files"], sort_keys=True).encode())
    (out / "freigabe.json").write_text(json.dumps(note, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    store.record_release(name, note, actor=actor)
    return note
