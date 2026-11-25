"""Preview and released export of articles (B4, ADR-068).

Four things are kept apart:

- the **internal working copy** (``Articles.export_markdown``): editable Markdown, never a release;
- the **preview** (``preview``): the page as it would look, marked "Vorschau – nicht freigegeben",
  written where the operator asks, not recorded and not checked against the case;
- the **released export** (``export``): static HTML in the KERN design with a manifest, for exactly
  one approved version and the purpose it was approved for, recorded in ``exports``;
- the **publication** (a later step, table ``publications``): an actual upload. Nothing here uploads,
  and an export never counts as published.

Before every released export the **preflight** checks again, at that moment: the approval for this
version and purpose holds (every passage validly reviewed, nothing hidden); every cited claim is
usable (evidence verified, support confirmed, nothing withdrawn); every original behind a claim or
a source mark may still be read and kept under its current restrictions; every source mark of the text (``[[S16]]``, ``[[S16 > "Zitat"]]``, ``[[MinStG § 87]]``)
resolves against the case documents and its quote stands in the document's text. Any obstacle and
nothing is written.

The export contains the article text with its labels, the claims it cites with their quotes and
sources, the sources with SHA-256, provider, retrieval date and link, and a manifest with the SHA-256
of every file. It contains no comments, review notes, proposals, status notes, names of reviewers or
full texts of sources. The HTML is the same for the same inputs (no export time in it); the manifest
records when and by whom the export was made.
"""

from __future__ import annotations

from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from open_intelligence.cases.report import Marks, ReportError, markdown_blocks, quote_pattern
from open_intelligence.cases.store import CaseError, CaseStore
from open_intelligence.comparison import pages, run as comparison
from open_intelligence.core.foundation import digest
from open_intelligence.data.original_store import StoreError
from open_intelligence.knowledge import history_refs, texts
from open_intelligence.knowledge.articles import CLAIM_MARK, HIDDEN, LABEL, Articles
from open_intelligence.knowledge.store import KnowledgeError, recompute_case

FORMAT = "open-intelligence/article-export/v1"
LABEL_NAMES = {"tatsache": "Tatsache", "quellenaussage": "Quellenaussage", "hypothese": "Hypothese",
               "meinung": "Meinung", "einordnung": "Einordnung", "ueberleitung": "Überleitung"}
KIND_NAMES = {"registerangabe": "Registerangabe (Selbstangabe)", "quellenaussage": "Quellenaussage",
              "tatsache": "Tatsache", "uebereinstimmung": "Übereinstimmung", "einordnung": "Einordnung",
              "hypothese": "Hypothese"}
_MARK = re.compile(r"\[\[(.+?)\]\]")
_TOKEN = re.compile(r"\[\[.+?\]\]|\[[^\]\n]+\]\([^)\s]+\)|`[^`\n]+`")
_QUOTE = re.compile(r'^(\w+)\s*>\s*["„“](.+?)["“”]$', re.S)
_DOC = re.compile(r"^[ST]\d+$")
_ENV = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"),
                   autoescape=select_autoescape(["html", "j2"]), keep_trailing_newline=True)


class ExportError(KnowledgeError):
    """The preflight found obstacles; nothing was written."""

    def __init__(self, obstacles: list[str]):
        super().__init__(f"no export: {len(obstacles)} obstacles, e.g. {obstacles[0]}")
        self.obstacles = obstacles


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _e(value) -> str:
    return html.escape("" if value is None else str(value))


def _date(iso: str) -> str:
    return f"{iso[8:10]}.{iso[5:7]}.{iso[:4]}" if iso and len(iso) >= 10 else iso or ""


def _link(url: str | None, label: str, page: int | None = None) -> str:
    return pages._link(url, label, page)


class Exporter:
    """Preview and released export of the articles of one scope."""

    def __init__(self, articles: Articles):
        self.articles, self.k = articles, articles.k

    # -- source marks ---------------------------------------------------------------------------

    def _case_of(self, claims: list[int], case: str | None) -> str | None:
        if case:
            return case
        cases = {self.k.claim(c)["case_name"] for c in claims} - {""}
        return cases.pop() if len(cases) == 1 else None

    def _documents(self, case: str) -> dict[str, dict]:
        order = CaseStore(self.k.ctx).order(case, workspace=None, need=())
        docs = {}
        for role, prefix in (("sources", "S"), ("targets", "T")):
            for number, item in enumerate(order[role], 1):
                docs[f"{prefix}{number}"] = item
        return docs

    def _resolve_marks(self, body: str, case: str | None, obstacles: list[str]) -> dict[str, dict]:
        """Every source mark of the text resolved against the case: {spec: resolved}."""
        specs = [m.group(1).partition("|")[0].strip() for m in _MARK.finditer(body)]
        specs = list(dict.fromkeys(s for s in specs if not re.fullmatch(r"A\d+", s)))
        if not specs:
            return {}
        if not case:
            obstacles.append("the text has source marks but names no case (give --case)")
            return {}
        try:
            docs = self._documents(case)
        except CaseError as error:
            obstacles.append(f"case {case}: {error}")
            return {}
        resolved, texts_cache, record = {}, {}, None
        for spec in specs:
            quote = _QUOTE.match(spec)
            key = quote.group(1) if quote else spec if _DOC.match(spec) else None
            if key is not None:
                doc = docs.get(key)
                if doc is None:
                    obstacles.append(f"[[{spec}]]: case {case} has no confirmed document {key}")
                    continue
                entry = {"kind": "document", "key": key, "label": doc["label"], "sha256": doc["sha256"],
                         "pointer": doc.get("json_pointer", ""), "link": doc.get("link", "")}
                if quote:
                    if key not in texts_cache:
                        try:
                            retrieval, content = self.k._original(doc["sha256"])
                            texts_cache[key] = (retrieval, texts.extract(retrieval, content, entry["pointer"] or None))
                        except (comparison.OrderError, StoreError, ValueError, OSError) as error:
                            obstacles.append(f"[[{spec}]]: document {key} cannot be read now: {error}")
                            continue
                    retrieval, extracted = texts_cache[key]
                    wanted = " ".join(quote.group(2).split())
                    found = quote_pattern(wanted).search(extracted["text"])
                    if found is None:
                        obstacles.append(f"[[{spec}]]: the quote is not in the text of {key}")
                        continue
                    entry.update(kind="quote", quote=wanted, chars=list(found.span()),
                                 page=texts.page_of(extracted["text"], found.start()),
                                 text_sha256=digest(extracted["text"].encode("utf-8")),
                                 tool=extracted["tool"], tool_version=extracted["tool_version"])
                resolved[spec] = entry
            else:
                if record is None:
                    try:
                        record = recompute_case(self.k.ctx, case, self.k.authority.actor)
                    except (comparison.OrderError, CaseError, StoreError, OSError, ValueError) as error:
                        obstacles.append(f"[[{spec}]]: the Verlauf of case {case} cannot be computed: {error}")
                        record = {}
                        continue
                try:
                    target = Marks(record, []).resolve(spec, "article")
                except (ReportError, KeyError, TypeError) as error:
                    obstacles.append(f"[[{spec}]]: {error}")
                    continue
                if target.kind != "provision":
                    obstacles.append(f"[[{spec}]]: not a Vorschrift of case {case}")
                    continue
                resolved[spec] = {"kind": "provision", "label": target.label,
                                  "method": (record.get("history") or {}).get("method"),
                                  "result_sha256": digest(history_refs.canonical(record).encode())}
        return resolved

    # -- preflight ------------------------------------------------------------------------------

    def preflight(self, slug: str, *, purpose: str, number: int | None = None, case: str | None = None) -> dict:
        """Everything the export needs, checked now; ``obstacles`` lists what stands in the way."""
        obstacles = []
        raw = self.articles._raw_version(slug, number)
        if raw is None:
            raise KnowledgeError(f"article {slug} has no version")
        approval = self.articles.approval(slug, raw["number"])
        granted = next((a for a in approval["approvals"] if a["purpose"] == purpose), None)
        if granted is None:
            obstacles.append(f"version {raw['number']} is not approved for {purpose!r}"
                             + (f" (approved for: {', '.join(a['purpose'] for a in approval['approvals'])})"
                                if approval["approvals"] else ""))
        elif not granted["holds"]:
            obstacles.append(f"the approval of version {raw['number']} for {purpose!r} no longer holds")
        if granted and granted["version_sha256"] != raw["sha256"]:
            obstacles.append("the approval names another text than the stored version")
        obstacles += [f"passage {p['position'] or '–'}: {p['problem']}" for p in approval["problems"]]
        claims = sorted({int(c) for c in CLAIM_MARK.findall(raw["body"])})
        cited, sources = [], {}
        cache = {}
        for claim in claims:
            try:
                status = self.k.status(claim)
                row = self.k.claim(claim)
            except KnowledgeError as error:
                obstacles.append(f"claim A{claim}: {error}")
                continue
            if not status["usable"]:
                obstacles.append(f"claim A{claim} is not usable (support {status['support']}, quote "
                                 f"{status['quote']}, finding {status['finding']})")
                continue
            items = []
            for evidence in self.k.evidence(claim):
                if not evidence["active"] or evidence["direction"] != "supports":
                    continue
                if evidence["kind"] == "quote":
                    version = self.k.text_version(evidence["text_version"])
                    items.append({"kind": "quote", "evidence": evidence["id"], "quote": evidence["quote"],
                                  "page": evidence["page"], "chars": [evidence["char_start"], evidence["char_end"]],
                                  "original_sha256": version["original_sha256"], "text_sha256": version["sha256"],
                                  "tool": version["tool"], "tool_version": version["tool_version"]})
                    sources.setdefault(version["original_sha256"], set()).add(f"A{claim}")
                else:
                    ref = self.k.history_ref(evidence["history_ref"])
                    items.append({"kind": "history", "evidence": evidence["id"], "key": ref["key"],
                                  "label": ref["label"], "finding": (ref["snapshot"] or {}).get("step", {}).get("state"),
                                  "fassung": (ref["snapshot"] or {}).get("version", {}).get("label"),
                                  "version_sha256": ref["version_sha256"], "inputs_sha256": ref["inputs_sha256"],
                                  "processing": ref["processing"], "snapshot_sha256": ref["snapshot_sha256"]})
                    for item in ref["inputs"]:
                        sources.setdefault(item["sha256"], set()).add(f"A{claim}")
            cited.append({"id": claim, "kind": row["kind"], "text": row["text"], "state": status["state"],
                          "evidence": items})
        case_name = self._case_of(claims, case)
        marks = self._resolve_marks(raw["body"], case_name, obstacles)
        labels = {}  # the case's own label of each document, for the list of sources
        if case_name:
            try:
                labels = {d["sha256"]: d["label"] for d in self._documents(case_name).values()}
            except CaseError:
                labels = {}
        for spec, entry in marks.items():
            if entry.get("sha256"):
                sources.setdefault(entry["sha256"], set()).add(f"[[{spec}]]")
        described = []
        for sha in sorted(sources):
            outcome, detail = self.k._permission(sha, cache)
            if outcome != "ok":
                obstacles.append(f"original {sha[:12]}: {detail}")
                continue
            try:
                disclosure = self.k.ctx.disclosure(sha, authority=self.k.authority)
                holder, retrieval = comparison.find_by_sha(self.k.ctx, self.k.authority, sha)
            except (StoreError, comparison.OrderError) as error:
                obstacles.append(f"original {sha[:12]}: {error}")
                continue
            # The export holds excerpts only (quotes and references), never a full text; a source that may
            # not be passed on in full (``barred``) may still be quoted.
            described.append({"sha256": sha, "label": labels.get(sha, ""), "retrieval_id": retrieval.retrieval_id,
                              "provider": retrieval.provider,
                              "record_kind": retrieval.record_kind, "source_url": retrieval.source_url,
                              "retrieved_at": retrieval.retrieved_at, "full_text": False,
                              "full_text_permitted": disclosure.full, "full_text_barred": disclosure.barred,
                              "disclosure": disclosure.reason, "used_by": sorted(sources[sha])})
        return {"version": raw, "approval": granted, "claims": cited, "marks": marks, "sources": described,
                "obstacles": obstacles}

    # -- rendering ------------------------------------------------------------------------------

    def _page(self, raw: dict, shown: dict, check: dict, *, preview: bool) -> str:
        notes, numbers = [], {}
        sources = {s["sha256"]: s for s in check["sources"]}
        mark_docs = {e["sha256"]: e for e in check["marks"].values() if e.get("sha256")}

        def source_label(sha: str) -> str:
            doc = mark_docs.get(sha)
            source = sources.get(sha, {})
            label = (doc or {}).get("label") or source.get("label") or source.get("record_kind") or "Dokument"
            return (f"{_link(source.get('source_url') or (doc or {}).get('link'), label)} "
                    f'<span class="muted">({_e(source.get("provider", ""))}, abgerufen '
                    f"{_e(_date(source.get('retrieved_at', '')))}, SHA-256 {_e(sha[:16])}…)</span>")

        def note_for(key: str, make) -> int:
            if key not in numbers:
                notes.append(Markup(make()))
                numbers[key] = len(notes)
            return numbers[key]

        claims = {c["id"]: c for c in check["claims"]}

        def claim_note(claim_id: int) -> str:
            claim = claims.get(claim_id)
            if claim is None:
                status = self.k.claim(claim_id)
                text = status["text"] if status["text"] is not None else HIDDEN
                return f"Aussage A{claim_id}: {_e(text)} <strong>(nicht verwendbar)</strong>"
            parts = [f"<strong>{_e(KIND_NAMES.get(claim['kind'], claim['kind']))}:</strong> {_e(claim['text'])}"]
            for item in claim["evidence"]:
                if item["kind"] == "quote":
                    page = f", S. {item['page']}" if item["page"] else ""
                    parts.append(f'<br><span class="zitat">„{_e(item["quote"])}“</span>{_e(page)} – '
                                 + source_label(item["original_sha256"]))
                else:
                    parts.append(f"<br>Verlauf {_e(item['label'])}: {_e(item['finding'])} in {_e(item['fassung'])} "
                                 f'<span class="muted">(berechnet, Verfahren {_e(item["processing"].get("history"))})</span>')
            return "".join(parts)

        def mark_note(spec: str) -> str:
            entry = check["marks"].get(spec)
            if entry is None:
                return f"{_e(spec)} <strong>(nicht geprüft)</strong>"
            if entry["kind"] == "provision":
                return f"Vorschrift {_e(entry['label'])}: Verlauf im Fall (Verfahren {_e(entry['method'])})"
            if entry["kind"] == "quote":
                page = f", S. {entry['page']}" if entry["page"] else ""
                return f'<span class="zitat">„{_e(entry["quote"])}“</span>{_e(page)} – ' + source_label(entry["sha256"])
            return source_label(entry["sha256"])

        def token(text: str) -> str:
            if text.startswith("[["):
                spec, _, shown_text = text[2:-2].partition("|")
                spec = spec.strip()
                if re.fullmatch(r"A\d+", spec):
                    number = note_for(spec, lambda: claim_note(int(spec[1:])))
                    shown_label = _e(shown_text.strip()) if shown_text.strip() else ""
                else:
                    number = note_for(spec, lambda: mark_note(spec))
                    entry = check["marks"].get(spec, {})
                    quote = _QUOTE.match(spec)
                    shown_label = _e(shown_text.strip() or (f"„{' '.join(quote.group(2).split())}“" if quote
                                                            else entry.get("label", spec)))
                return f'{shown_label}<sup><a href="#beleg-{number}">[{number}]</a></sup>'
            if text.startswith("`"):
                return f"<code>{_e(text[1:-1])}</code>"
            label, url = re.match(r"\[([^\]]+)\]\(([^)]+)\)", text).groups()
            return _link(url, label) if url.startswith(("https://", "http://")) else _e(label)

        def inline(text: str) -> str:
            label = None
            if m := LABEL.search(text):
                label, text = m.group(1), text[:m.start()].rstrip()
            stash = []

            def keep(m):
                stash.append(token(m.group(0)))
                return f"\x00{len(stash) - 1}\x00"
            escaped = html.escape(_TOKEN.sub(keep, text), quote=False)
            escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
            escaped = re.sub(r"(?<![*\w])\*(?![\s*])(.+?)(?<![\s*])\*(?![*\w])", r"<em>\1</em>", escaped)
            escaped = re.sub(r"\x00(\d+)\x00", lambda m: stash[int(m.group(1))], escaped)
            if label:
                escaped += f' <span class="kennung kennung-{_e(label)}">{_e(LABEL_NAMES.get(label, label))}</span>'
            return escaped

        body = shown["body"] if shown["body"] is not None else ""
        blocks, first_title = [], True
        for block in markdown_blocks(body.split("\n"), 1):
            kind = block[0]
            if kind == "h":
                if block[1] == 1 and first_title:
                    first_title = False
                    continue
                level = max(block[1], 2)
                blocks.append(Markup(f"<h{level}>{inline(block[2])}</h{level}>"))
            elif kind == "p":
                blocks.append(Markup(f"<p>{inline(block[1])}</p>"))
            elif kind == "quote":
                blocks.append(Markup(f"<blockquote><p>{inline(block[1])}</p></blockquote>"))
            elif kind in ("ul", "ol"):
                items = "".join(f"<li>{inline(' '.join([t] + [s[0] for s in subs]))}</li>" for t, _, subs in block[1])
                blocks.append(Markup(f"<{kind}>{items}</{kind}>"))
            elif kind == "table":
                head = "".join(f"<th>{inline(c)}</th>" for c in block[1])
                rows = "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in cells) + "</tr>" for cells, _ in block[2])
                blocks.append(Markup(f'<div class="scroll"><table><tr>{head}</tr>{rows}</table></div>'))
            elif kind == "hr":
                blocks.append(Markup("<hr>"))
        title = shown["title"]
        title_label = ""
        if m := LABEL.search(title or ""):
            title = title[:m.start()].rstrip()
        def used(item: str) -> str:
            if item.startswith("A"):
                return f"Aussage {item}"
            return "Zitat im Text" if ">" in item else "Verweis im Text"
        listed = [Markup(f"{source_label(s['sha256'])}<br><span class=\"muted\">belegt: "
                         f"{_e(', '.join(dict.fromkeys(used(i) for i in s['used_by'])))}</span>")
                  for s in check["sources"]]
        approval = check.get("approval")
        facts = {"date": _date(raw["created_at"]), "version": raw["number"], "author": raw["created_by"],
                 "tools": raw["tools"] or "keine angegeben",
                 "approved": _date(approval["at"]) if approval and not preview else ""}
        origin = (f"Geschrieben von {raw['created_by']}" + (f" mit Hilfe von {raw['tools']}" if raw["tools"] else "")
                  + ". Jede Passage, auch Titel und Überschriften, wurde vor der Freigabe einzeln fachlich geprüft; "
                  "Zitate wurden automatisch gegen die gespeicherten Originale geprüft. "
                  + ("Diese Vorschau ist nicht freigegeben." if preview else
                     "Die Fassung ist für einen bestimmten Zweck freigegeben; das Manifest (manifest.json) nennt "
                     "die Prüfsummen aller Dateien und Quellen."))
        return _ENV.get_template("article.html.j2").render(
            title=title, title_label=Markup(title_label), style=Markup(pages.STYLE), preview=preview, facts=facts,
            blocks=blocks, notes=notes, sources=listed, origin=origin)

    # -- preview and export ---------------------------------------------------------------------

    def preview(self, slug: str, out: Path, *, number: int | None = None) -> Path:
        """The page of a version as it would look, marked as a preview; not recorded, not a release.
        Hidden passages show as ``[gesperrt]``; source marks are not checked."""
        raw = self.articles._raw_version(slug, number)
        if raw is None:
            raise KnowledgeError(f"article {slug} has no version")
        shown, _ = self.articles._shown(raw)
        if shown["body"] is None:
            raise KnowledgeError(f"version {raw['number']} {shown['protected']}; no preview")
        cited = []
        for claim in sorted({int(c) for c in CLAIM_MARK.findall(shown["body"])}):
            status = self.k.status(claim)
            if status["usable"]:
                row = self.k.claim(claim)
                cited.append({"id": claim, "kind": row["kind"], "text": row["text"], "state": status["state"],
                              "evidence": []})
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        pages.write_assets(out.parent)
        out.write_text(self._page(raw, shown, {"claims": cited, "marks": {}, "sources": [], "approval": None},
                                  preview=True), encoding="utf-8")
        return out

    def export(self, slug: str, out_dir: Path, *, purpose: str, actor: str, number: int | None = None,
               case: str | None = None) -> dict:
        """The released export of an approved version for ``purpose``, after the preflight; any obstacle
        and nothing is written. ``out_dir`` must be empty or new and lie outside the store."""
        out_dir = Path(out_dir).resolve()
        store_root = Path(self.k.ctx.root).resolve()
        if out_dir == store_root or store_root in out_dir.parents:
            raise KnowledgeError("the export folder must lie outside the store")
        if out_dir.exists() and (not out_dir.is_dir() or any(out_dir.iterdir())):
            raise KnowledgeError(f"{out_dir} exists and is not an empty folder")
        check = self.preflight(slug, purpose=purpose, number=number, case=case)
        if check["obstacles"]:
            raise ExportError(check["obstacles"])
        raw = check["version"]
        shown, _ = self.articles._shown(raw)
        page = self._page(raw, shown, check, preview=False)
        out_dir.mkdir(parents=True, exist_ok=True)
        pages.write_assets(out_dir)
        (out_dir / "index.html").write_text(page, encoding="utf-8")
        files = sorted(p for p in out_dir.rglob("*") if p.is_file())
        article = self.articles.article(slug)
        approval = check["approval"]
        manifest = {
            "format": FORMAT, "kind": "released export (not a publication)",
            "article": {"slug": slug, "title": raw["title"], "kind": article["kind"]},
            "version": {"number": raw["number"], "sha256": raw["sha256"], "created_at": raw["created_at"],
                        "author": raw["created_by"], "tools": raw["tools"], "parser": raw["parser"]},
            "approval": {"purpose": purpose, "at": approval["at"], "version_sha256": approval["version_sha256"],
                         "approved_by": approval["actor"] if approval["actor"] == raw["created_by"]
                         else "recorded internally"},
            "preflight": {"result": "no obstacles", "checks": [
                "approval for this version and purpose holds", "every passage validly reviewed, nothing hidden",
                "every cited claim usable", "every original permitted now (excerpts only, no full texts)",
                "every source mark resolved against the case"]},
            "claims": check["claims"], "marks": check["marks"], "sources": check["sources"],
            "files": [{"path": str(p.relative_to(out_dir)), "sha256": digest(p.read_bytes()), "bytes": p.stat().st_size}
                      for p in files],
            "exported_at": _now(), "exported_by": actor if actor == raw["created_by"] else "recorded internally",
            "software": texts.software_version(),
            "limits": "A source reporting something is not proof that it is true; quotes are excerpts, no full texts."}
        text = json.dumps(manifest, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
        (out_dir / "manifest.json").write_text(text, encoding="utf-8")
        manifest_sha = digest(text.encode("utf-8"))
        with self.k._transaction() as db:
            export_id = db.execute("INSERT INTO exports (article, version, purpose, out_dir, manifest_sha256, manifest, "
                                   "at, actor) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                                   (article["id"], raw["id"], purpose, str(out_dir), manifest_sha, text, manifest["exported_at"],
                                    actor)).lastrowid
        return {"export": export_id, "out_dir": str(out_dir), "manifest_sha256": manifest_sha,
                "files": len(files) + 1, "version": raw["number"], "purpose": purpose}

    # -- existing exports -----------------------------------------------------------------------

    def exports(self, slug: str | None = None) -> list[dict]:
        """Recorded exports with whether they still hold: the approval, the claims and the originals are
        checked again, and the files against the manifest. ``affected`` lists what changed; an export is
        never a publication."""
        with self.k._db() as db:
            rows = [dict(r) for r in db.execute(
                "SELECT e.*, a.slug, v.number FROM exports e JOIN articles a ON a.id = e.article "
                "JOIN article_versions v ON v.id = e.version" + (" WHERE a.slug = ?" if slug else "") + " ORDER BY e.id",
                (slug,) if slug else ())]
        for row in rows:
            manifest = json.loads(row.pop("manifest"))
            affected = []
            approval = self.articles.approval(row["slug"], row["number"])
            granted = next((a for a in approval["approvals"] if a["purpose"] == row["purpose"]), None)
            if not granted or not granted["holds"]:
                affected.append("the approval for this purpose no longer holds")
            for claim in manifest["claims"]:
                if not self.k.status(claim["id"])["usable"]:
                    affected.append(f"claim A{claim['id']} is no longer usable")
            cache = {}
            for source in manifest["sources"]:
                outcome, detail = self.k._permission(source["sha256"], cache)
                if outcome != "ok":
                    affected.append(f"original {source['sha256'][:12]}: {detail}")
            affected += verify_files(Path(row["out_dir"]), manifest)
            row["affected"] = affected
            row["holds"] = not affected
        return rows


def verify_files(out_dir: Path, manifest: dict) -> list[str]:
    """Differences between an export folder and its manifest (missing, changed or extra files)."""
    if not out_dir.is_dir():
        return [f"the export folder {out_dir} is gone"]
    problems, listed = [], {f["path"] for f in manifest["files"]}
    for entry in manifest["files"]:
        path = out_dir / entry["path"]
        if not path.is_file():
            problems.append(f"file missing: {entry['path']}")
        elif digest(path.read_bytes()) != entry["sha256"]:
            problems.append(f"file changed: {entry['path']}")
    for path in out_dir.rglob("*"):
        if path.is_file() and path.name != "manifest.json" and str(path.relative_to(out_dir)) not in listed:
            problems.append(f"file not in the manifest: {path.relative_to(out_dir)}")
    return problems
