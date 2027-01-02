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

from contextlib import contextmanager
from datetime import datetime, timezone
import html
import json
import os
from pathlib import Path
import re

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from open_intelligence.acquisition.common import LOCAL_FILE
from open_intelligence.cases.report import inline_html, mark_place, markdown_blocks, token_kind
from open_intelligence.cases.store import CaseError
from open_intelligence.comparison import pages
from open_intelligence.core.foundation import Operation, digest
from open_intelligence.data import output, protection
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.protection import Output
from open_intelligence.data.scope import PROTECTION_LEVELS
from open_intelligence.knowledge import store as knowledge_store
from open_intelligence.knowledge import erasure, flowtext, marks as marks_module, texts
from open_intelligence.knowledge import shared
from open_intelligence.knowledge import articles as articles_module
from open_intelligence.knowledge.articles import FLOW_NO_EXPORT
from open_intelligence.knowledge.articles import (HIDDEN, LABEL, Articles, _together, claim_mark, claim_marks, field_obstacles,
                                                  malformed_marks, not_asked, share_mark, share_marks)
from open_intelligence.knowledge.store import BASIS_HOLDS, KnowledgeError, row_number

DISCLOSE = (Operation.READ, Operation.REFERENCE)  # what passing excerpts on needs (documents/service.py)

FORMAT = "open-intelligence/article-export/v2"  # v2: durable uids (ADR-070); v1 exports stay valid
NO_TOOLS = frozenset({"keine", "kein", "ohne", "nichts", "none", "-", "–", "keine angegeben"})  # "Hilfsmittel: keine" means none
LABEL_NAMES = {"tatsache": "Tatsache", "quellenaussage": "Quellenaussage", "hypothese": "Hypothese",
               "meinung": "Meinung", "einordnung": "Einordnung", "ueberleitung": "Überleitung"}
KIND_NAMES = {"registerangabe": "Registerangabe (Selbstangabe)", "quellenaussage": "Quellenaussage",
              "tatsache": "Tatsache", "uebereinstimmung": "Übereinstimmung", "einordnung": "Einordnung",
              "hypothese": "Hypothese"}
_ENV = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"),
                   autoescape=select_autoescape(["html", "j2"]), keep_trailing_newline=True)


def _bound(bases: list[dict]) -> list[dict]:
    """What an export records of the bases of a cited claim, and compares later: every basis the claim has or
    had, with its share, the shared evidence state, and whether it was ended and decided on."""
    return [{"basis": b["uid"], "share": b["share"], "state_uid": b["state_uid"], "ended": b["ended"],
             "released": b["released"]} for b in bases]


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


def _origin(source: dict) -> str:
    """How a cited source came into the store, for readers of the released page. A file the person uploaded was
    not retrieved by the program: its date is the day it was taken in, and the address beside it was stated at
    import and never checked (``acquisition.imports``). The internal provider code is not shown for it. („nicht
    überprüft“, not „nicht geprüft“: that note marks a source mark the preflight did not verify, #201.)"""
    when = _e(_date(source.get("retrieved_at", "")))
    if source.get("provider") == LOCAL_FILE:
        return f"als Datei aufgenommen am {when}; Adresse wie angegeben, nicht überprüft"
    return f"{_e(source.get('provider', ''))}, abgerufen {when}"


APPROVAL_LAPSED = "the approval for this purpose no longer holds"


def _verlauf_labels(ref: dict, wordings) -> tuple[str | None, str | None]:
    """The label and the Fassung of a stored Verlauf finding (``history_ref``) as a page and a manifest name them
    (Paket 9, plan step 6): as stored, or neutrally while one repeats hidden wording or this cannot be checked now
    (the unit key for the label; the kind of the Fassung or the beginning of its SHA-256). They were written into
    the snapshot when the finding was taken; the stored snapshot is never changed."""
    label, fassung = ref["label"], ((ref["snapshot"] or {}).get("version") or {}).get("label")

    def hidden(text) -> bool:
        return bool(field_obstacles({"it": text}, wordings, own=False))
    if hidden(label):
        label = ref.get("unit") or ref.get("key")
    if hidden(fassung):
        fassung = ref.get("version_kind") or f"Fassung {(ref.get('version_sha256') or '')[:12]}"
    return label, fassung


def _link(url: str | None, label: str, page: int | None = None) -> str:
    return pages._link(url, label, page)


def affected_by_deletion(causes: list[str]) -> str:
    """How an export whose record was erased is reported: affected by a deletion, with the deletion (its block)
    as the cause, not merely as a changed manifest."""
    return f"affected by a deletion: deleted wording was erased from its record (cause: {', '.join(causes)})"


class Exporter:
    """Preview and released export of the articles of one scope."""

    flowing = False         # a flowing text goes out as the package of ``flowexport.Packages`` only (ADR-082)

    def __init__(self, articles: Articles):
        self.articles, self.k = articles, articles.k

    # -- preflight ------------------------------------------------------------------------------

    @contextmanager
    def _one_computation(self):
        """Within one preflight every case is computed at most once (claims and marks share it)."""
        original, cache = self.k.compute, {}

        def compute(case, actor):
            if case not in cache:
                cache[case] = original(case, actor)
            return cache[case]
        self.k.compute = compute
        try:
            yield
        finally:
            self.k.compute = original

    def _passable(self, sha: str) -> tuple[str | None, dict | None]:
        """(obstacle, description) for passing excerpts of an original on (ADR-046, ADR-067): every stored
        copy must still permit reading and referencing under its stored and current restrictions, the
        current restrictions of its source must be known, and it must not be an internal upload without a
        public origin. A source that may not be passed on in full may still be quoted."""
        outcome, detail = self.k._permission(sha)
        if outcome != "ok":
            return f"original {sha[:12]}: {detail}", None
        copies = []
        try:
            for holder in self.k.ctx.readable():
                if holder.exists():
                    copies += [(holder, r) for r in holder.list(authority=self.k.authority, sha256=sha)]
            for holder, retrieval in copies:
                for operation in DISCLOSE:
                    holder.check(retrieval, operation, authority=self.k.authority, configured=True)
                if protection.internal_upload(retrieval):
                    return (f"original {sha[:12]} is an internal upload without a public origin; passing it on "
                            "is not settled"), None
            disclosure = self.k.ctx.disclosure(sha, authority=self.k.authority)
        except (StoreError, OSError) as error:
            return f"original {sha[:12]} may not be passed on: {error}", None
        if not copies:
            return f"original {sha[:12]} is no longer stored here", None
        retrieval = max((r for _, r in copies), key=lambda r: r.retrieved_at)
        return None, {"sha256": sha, "retrieval_id": retrieval.retrieval_id, "provider": retrieval.provider,
                      "record_kind": retrieval.record_kind, "source_url": retrieval.source_url,
                      "retrieved_at": retrieval.retrieved_at, "full_text": False,
                      "full_text_permitted": disclosure.full, "full_text_barred": disclosure.barred,
                      "disclosure": disclosure.reason}

    def preflight(self, slug: str, *, purpose: str, number: int | None = None, case: str | None = None,
                  progress=None) -> dict:
        """Everything the export needs, checked now; ``obstacles`` lists what stands in the way. The
        evidence of every cited claim is verified again (quotes in their stored text versions, findings
        by computing the case again; a changed finding invalidates the evidence, so the claim and the
        passage need a new review), the source marks are resolved again and compared with what they
        meant at approval, and every contributing original must still permit passing excerpts on.
        ``progress(step, done, total)``, if given, is told how far the check has come.

        ``notices`` lists what is no obstacle and is recorded with the export all the same: a cited claim whose
        quote rests on a text version that may be incomplete (``KnowledgeStore.text_notices``, finding B-21).
        A verified quote shows that the stored text holds it, never that the stored text is the whole source."""
        report = progress or (lambda step, done, total: None)
        obstacles, notices = [], []
        raw = self.articles._raw_version(slug, number)
        if raw is None:
            raise KnowledgeError(f"article {slug} has no version")
        if flowtext.form_of(raw["parser"]) and not self.flowing:
            # Fail closed (ADR-082): nothing is checked, verified or recorded for an export that cannot be made.
            return {"version": raw, "approval": None, "claims": [], "marks": {}, "sources": [], "shares": [],
                    "notices": [], "obstacles": [FLOW_NO_EXPORT]}
        try:
            self.k.authority.require(Operation.REFERENCE)
        except StoreError:
            obstacles.append("the operator did not allow passing sources on (REFERENCE) for this run")
        try:  # the workspace's protection level decides first (C1.0c); the output itself is decided at the end
            protection.require_level(self.k.ctx, Output.THIRD_PARTY)
        except StoreError as error:
            if error.code == "protection":
                # Nothing may leave this workspace: stop at once, without the costly verification of evidence
                # (which also records checks); there is nothing an export could be built on.
                return {"version": raw, "approval": None, "claims": [], "marks": {}, "sources": [], "shares": [],
                        "notices": [], "obstacles": list(dict.fromkeys(obstacles + [error.detail]))}
        # The fields that go out beside the text (Paket 9): the purpose first, so no message below repeats a purpose
        # that repeats hidden wording; read only, as the last check reads them.
        # Against the hidden wordings and the wording of the shares the version cites or rests on (``Articles.
        # field_obstacles``), as at approval.
        wordings = self.articles._hidden_texts(record=False)
        field_shares = self.articles._shares_of(self.articles._raw_passages(raw))
        compared = self.articles.share_wordings(field_shares)
        fields, own = {"the purpose": purpose}, {"the purpose"}
        purpose_obstacles = field_obstacles(fields, wordings, compared, own=own)
        obstacles += purpose_obstacles
        named = purpose if not purpose_obstacles else HIDDEN    # how the purpose is named in the messages below
        claims = sorted({row_number(c) for c in claim_marks(raw["body"])})
        with self._one_computation():
            for done, claim in enumerate(claims):  # verify first: a changed finding must reach the approval check
                report(f"Belege von A{claim} prüfen", done, len(claims))
                try:
                    for outcome in self.k.verify(claim, actor=self.k.authority.actor):
                        if outcome["result"] != "ok":   # no detail while the evidence is hidden (Paket 8)
                            obstacles.append(f"claim A{claim}: evidence {outcome['evidence']} {outcome['result']}"
                                             + (f" ({outcome['detail']})" if outcome["detail"] is not None else ""))
                except KnowledgeError as error:
                    obstacles.append(f"claim A{claim}: {error}")
            report("Freigabe, Quellenmarken und Weitergaberechte prüfen", len(claims), len(claims))
            approval = self.articles.approval(slug, raw["number"])
            granted = next((a for a in approval["approvals"] if a["purpose"] == purpose), None)
            unasked = granted is None and approval["unasked"]   # the purposes cannot be told now, so no approval is found
            if unasked:
                obstacles.append(f"the text {unasked}")
            elif granted is None:
                obstacles.append(f"version {raw['number']} is not approved for {named!r}"
                                 + (f" (approved for: {', '.join(a['purpose'] for a in approval['approvals'])})"
                                    if approval["approvals"] else ""))
            elif not granted["holds"]:
                obstacles.append(f"the approval of version {raw['number']} for {named!r} no longer holds")
            if granted and granted["version_sha256"] != raw["sha256"]:
                obstacles.append("the approval names another text than the stored version")
            obstacles += [f"passage {p['position'] or '–'}: {p['problem']}" for p in approval["problems"]]
            cited, sources = [], {}
            for claim in claims:
                try:
                    status, row = self.k.status(claim), self.k.claim(claim)
                except KnowledgeError as error:
                    obstacles.append(f"claim A{claim}: {error}")
                    continue
                if not status["usable"]:
                    obstacles.append(f"claim A{claim} is not usable (support {status['support']}, quote "
                                     f"{status['quote']}, finding {status['finding']})")
                    continue
                notices += self.k.text_notices(claim)
                items = []
                for evidence in self.k.evidence(claim):
                    if not evidence["active"] or evidence["direction"] != "supports":
                        continue
                    if evidence["kind"] == "quote":
                        version = self.k.text_version(evidence["text_version"])
                        items.append({"kind": "quote", "evidence": evidence["id"], "evidence_uid": evidence["uid"],
                                      "text_version_uid": version["uid"], "quote": evidence["quote"],
                                      "page": evidence["page"], "chars": [evidence["char_start"], evidence["char_end"]],
                                      "original_sha256": version["original_sha256"], "text_sha256": version["sha256"],
                                      "tool": version["tool"], "tool_version": version["tool_version"],
                                      # true: the parser reported something; false: it reported nothing (no
                                      # proof of completeness); null: nothing is recorded (B-21)
                                      "possibly_incomplete": texts.diagnostics_of(version)["possibly_incomplete"]})
                        sources.setdefault(version["original_sha256"], set()).add(f"A{claim}")
                    else:
                        ref = self.k.history_ref(evidence["history_ref"])
                        label, fassung = _verlauf_labels(ref, wordings)
                        fields[f"the label of Verlauf finding {evidence['id']} of claim A{claim}"] = label
                        fields[f"the Fassung of Verlauf finding {evidence['id']} of claim A{claim}"] = fassung
                        items.append({"kind": "history", "evidence": evidence["id"], "evidence_uid": evidence["uid"],
                                      "history_ref_uid": ref["uid"], "key": ref["key"],
                                      "label": label,
                                      "finding": (ref["snapshot"] or {}).get("step", {}).get("state"),
                                      "fassung": fassung,
                                      "version_sha256": ref["version_sha256"], "inputs_sha256": ref["inputs_sha256"],
                                      "processing": ref["processing"], "snapshot_sha256": ref["snapshot_sha256"]})
                        for item in ref["inputs"]:
                            sources.setdefault(item["sha256"], set()).add(f"A{claim}")
                cited.append({"id": claim, "uid": row["uid"], "kind": row["kind"], "text": row["text"],
                              "state": status["state"], "state_uid": status["state_uid"],
                              # the shares this claim rests on (ADR-077): which, and in which evidence state
                              "bases": _bound(status["bases"]),
                              "rendering": status["rendering"] or "unknown",
                              # how its content was checked (C1.0d): a verbatim claim's wording by the machine,
                              # everything else by a person's decision on this evidence state
                              "checked": "wording technically verified (verbatim, no interpretation)"
                              if status["wording"] == "technisch_geprueft" and status["support"] != "confirmed"
                              else "confirmed by a person", "evidence": items})
            bound = (granted or {}).get("binding") or {}
            resolved = {}
            if marks_module.specs(raw["body"]):
                bound_case = bound.get("case")
                if unasked:
                    pass        # named above; what the approval is bound to is not known now
                elif not bound_case:
                    obstacles.append("the source marks were not bound to a case at approval; approve again")
                elif case and case != bound_case:
                    obstacles.append(f"the approval is bound to case {bound_case}, not {case}")
                elif not _same_case(self.k.ctx, bound_case, bound.get("incarnation", 0)):
                    # An approval written before the incarnation was bound counts as one of the case's first
                    # incarnation: it holds only while no case of the name was ever deleted (N21, #192).
                    obstacles.append(f"case {bound_case} was deleted and made again since the approval; the source "
                                     "marks belong to the earlier case; approve again")
                else:
                    resolved, found = marks_module.resolve(self.k, raw["body"], bound_case)
                    obstacles += found + marks_module.hidden_places(self.k, resolved)
                    obstacles += [f"{d}; review the approval again"
                                  for d in marks_module.differences(bound.get("marks"), resolved)]
        for spec, entry in resolved.items():
            for sha in [entry["sha256"]] if entry.get("sha256") else entry.get("inputs", []):
                sources.setdefault(sha, set()).add(f"[[{spec}]]")
        labels, keys, by_person = {}, {}, set()  # the case's own label of each document, for the list of sources
        label_case = bound.get("case") or self.articles.case_of(raw["body"], case)
        if label_case:
            try:
                docs = marks_module.documents(self.k.ctx, label_case)
                labels = {d["sha256"]: d["label"] for d in docs.values()}
                keys = {d["sha256"]: key for key, d in docs.items()}
                by_person = marks_module.labels_by_a_person(self.k.ctx, label_case)
            except CaseError:
                labels = {}
        described = []
        for sha in sorted(sources):
            obstacle, description = self._passable(sha)
            if obstacle:
                obstacles.append(obstacle)
                continue
            described.append({**description, "label": labels.get(sha, ""), "used_by": sorted(sources[sha])})
        # The labels the page and the manifest name (Paket 9, plan step 6): the case's label of every source listed
        # and of every document a mark names, and the label of a Vorschrift a mark names. One a person typed (``case
        # correct``) is held to every rule of a field; one a source gave, to the hidden and shared wordings. A label
        # that repeats hidden wording holds the export until it is corrected with ``case correct``.
        for source in described:
            if source["label"]:
                where = keys.get(source["sha256"]) or source["sha256"][:12]
                fields[f"the label of case document {where}"] = source["label"]
                if source["sha256"] in by_person:
                    own.add(f"the label of case document {where}")
        # (a document a mark names is among the sources listed, under the same label)
        for spec, entry in resolved.items():
            if entry["kind"] == "provision":     # by the mark that names it: several Vorschriften, several labels
                name, count = f"the label of the Vorschrift {mark_place(spec)}", 1
                while name in fields:            # two marks named alike in a message (``[[…]]``) keep two fields
                    count += 1
                    name = f"the label of the Vorschrift {mark_place(spec)} ({count})"
                fields[name] = entry["label"]
        obstacles += [f"{o}; correct it with 'case correct'" if o.startswith("the label of case document ")
                      and " cannot be checked " not in o else o     # nothing is known to be wrong with it then
                      for o in field_obstacles({k: v for k, v in fields.items() if k != "the purpose"}, wordings,
                                               compared, own=own)]
        # The shares the version cites, read last (ADR-077): each must be usable here now. What is recorded of
        # a share is that it was cited and in which evidence state, never the shared claim or its quotes: the
        # export carries the author's own words and no content of another workspace.
        shares = []
        standing = self.articles._standing(share_marks(raw["body"]))
        for uid in sorted(standing):
            state = standing[uid]
            if state["status"] != shared.ACTIVE:
                obstacles.append(f"share {uid} may not be used here now ({state['status']})")
                continue
            shares.append({"share": uid, "claim_uid": state["claim_uid"], "state_uid": state["state_uid"],
                           "protection": state["protection"]})
        return {"version": raw, "approval": granted, "claims": cited, "marks": resolved, "sources": described,
                "shares": shares, "notices": notices, "obstacles": list(dict.fromkeys(obstacles)),
                # the fields beside the text this export carries, asked again by the last check (``_final_check``)
                "fields": fields, "own_fields": sorted(own), "field_shares": field_shares}

    # -- rendering ------------------------------------------------------------------------------

    def _page(self, raw: dict, shown: dict, check: dict, *, preview: bool, assets: str = "kern/") -> str:
        notes, numbers = [], {}
        sources = {s["sha256"]: s for s in check["sources"]}
        mark_docs = {e["sha256"]: e for e in check["marks"].values() if e.get("sha256")}

        def source_label(sha: str) -> str:
            doc = mark_docs.get(sha)
            source = sources.get(sha, {})
            label = (doc or {}).get("label") or source.get("label") or source.get("record_kind") or "Dokument"
            return (f"{_link(source.get('source_url') or (doc or {}).get('link'), label)} "
                    f'<span class="muted">({_origin(source)}, SHA-256 {_e(sha[:16])}…)</span>')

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
                # not usable (the preview of a draft): asked as a usable one is (``_preview_page``)
                text = status["text"] if status["text"] is not None and not self.articles.claim_repeats_hidden(
                    claim_id, status["text"], self.articles._hidden_texts(record=False)) else HIDDEN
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

        rendered = {"claims": set(), "shares": set(), "marks": set(), "malformed": 0}   # what this page refers to (#201)

        def token(text: str) -> str:
            # What a token is, the pages decide as the checks do (``malformed_marks``, ``claim_mark``,
            # ``share_mark``, ``token_kind``): a mark the checks would not read alike stays text and refers to
            # nothing. Saving refuses it; only a version stored before the correction holds one, and it has a
            # problem, so only its preview shows it.
            if malformed_marks(text):
                return f"{_e(text)} <strong>(fehlerhafte Marke, nicht geprüft)</strong>"
            if token_kind(text) == "mark":
                _, _, shown_text = text[2:-2].partition("|")
                claim, share = claim_mark(text), share_mark(text)
                # a source mark is read by the function the checks read it with (``marks.source_mark``)
                spec = f"A{claim}" if claim is not None else f"G:{share}" if share is not None \
                    else marks_module.source_mark(text)
                if spec is None:   # claim-like or share-like and not exact: ``malformed_marks`` refused it above
                    return f"{_e(text)} <strong>(fehlerhafte Marke, nicht geprüft)</strong>"
                if claim is not None:
                    rendered["claims"].add(row_number(claim))
                    number = note_for(spec, lambda: claim_note(row_number(claim)))
                    shown_label = _e(shown_text.strip()) if shown_text.strip() else ""
                elif share is not None:
                    rendered["shares"].add(share)
                    # a shared claim: the note names the share, never the claim's words or its quotes
                    # (a share the preflight did not find usable is never on a released page: the last guard below)
                    number = note_for(spec, lambda: (
                        f"Gestützt auf eine geteilte Aussage eines anderen Arbeitsbereichs (Teilung "
                        f"{_e(spec[2:])}). Wortlaut und Belege liegen dort und werden hier nicht wiedergegeben."))
                    shown_label = _e(shown_text.strip()) if shown_text.strip() else ""
                else:
                    rendered["marks"].add(spec)
                    number = note_for(spec, lambda: mark_note(spec))
                    entry = check["marks"].get(spec, {})
                    quote = marks_module.QUOTE.match(spec)
                    shown_label = _e(shown_text.strip() or (f"„{' '.join(quote.group(2).split())}“" if quote
                                                            else entry.get("label", spec)))
                return f'{shown_label}<sup><a href="#beleg-{number}">[{number}]</a></sup>'
            if text.startswith("`"):
                return f"<code>{_e(text[1:-1])}</code>"
            label, url = re.match(r"\[([^\]]+)\]\(([^)]+)\)", text).groups()
            return _link(url, label) if url.startswith(("https://", "http://")) else _e(label)

        def inline(text: str, block_quote: bool = False) -> str:
            label = None
            if m := LABEL.search(text):
                label, text = m.group(1), text[:m.start()].rstrip()
            # counted for the last guard of a released page (Paket 9); a block quote is read as quoted
            if (malformed_marks(text, True) if block_quote else malformed_marks(text)):
                rendered["malformed"] += 1
            escaped = inline_html(text, token)   # the one renderer of formatted text (``cases.report``)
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
                blocks.append(Markup(f"<blockquote><p>{inline(block[1], block_quote=True)}</p></blockquote>"))
            elif kind in ("ul", "ol"):
                items = "".join(f"<li>{inline(' '.join([t] + [s[0] for s in subs]))}</li>" for t, _, subs in block[1])
                blocks.append(Markup(f"<{kind}>{items}</{kind}>"))
            elif kind == "table":
                head = "".join(f"<th>{inline(c)}</th>" for c in block[1])
                rows = "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in cells) + "</tr>" for cells, _ in block[2])
                blocks.append(Markup(f'<div class="scroll"><table><tr>{head}</tr>{rows}</table></div>'))
            elif kind == "hr":
                blocks.append(Markup("<hr>"))
        if not preview:
            # The last guard of a released page: it refers to no claim and no share the preflight did not check.
            unchecked = sorted(f"A{c}" for c in rendered["claims"] - {c["id"] for c in check["claims"]})
            unchecked += sorted(f"share {u}" for u in rendered["shares"]
                                - {s["share"] for s in check.get("shares", [])})
            if unchecked:
                raise ExportError([f"the page would show {', '.join(unchecked)}, not checked by the preflight"])
            # Nor a source mark that was not verified: the whole mark counts (the document's key and the wording
            # of its quote), so a verified mark of the same document covers no other. Counted, not named: a mark
            # holds the wording of its quote.
            unverified = rendered["marks"] - set(check["marks"])
            if unverified:
                raise ExportError([f"the page would show {len(unverified)} source mark(s) not checked by the "
                                   "preflight (a quote or a document that was not verified)"])
            # Nor a part the checks would read otherwise than the page (``malformed_marks``: ``[[`` kept apart by
            # invisible characters or in the label of a link, a shown text in quotation marks outside the quote of
            # its mark …): saving refuses it and a stored version holding one has a problem; this guard does not
            # rest on that (Paket 9). Counted, never named.
            if rendered["malformed"]:
                raise ExportError([f"the page would show {rendered['malformed']} part(s) with a malformed mark, "
                                   "which the checks do not read as the page shows it"])
        title = shown["title"]
        if not preview and articles_module.title_marks(title):
            # the title is plain text outside the tokens above: no released page with a source mark in it
            raise ExportError([f"the page would show {articles_module.TITLE_MARK}"])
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
        # the tools entry as the subject shows it: ``[gesperrt]`` while it repeats hidden wording (Paket 9)
        given = shown["tools"]
        facts = {"date": _date(raw["created_at"]), "version": raw["number"], "author": raw["created_by"],
                 "tools": given or "keine angegeben",
                 "approved": _date(approval["at"]) if approval and not preview else ""}
        tools = given.strip() if given and given.strip().lower() not in NO_TOOLS else ""
        written = f"Geschrieben von {raw['created_by']}" + (f" mit Hilfe von {tools}" if tools else " ohne Hilfsmittel")
        if preview:
            # The preview says what is reviewed now, never more.
            state = check["review_state"]
            origin = (f"{written}. Prüfstand dieser Vorschau: {state['valid']} von {state['total']} Passagen gültig "
                      f"fachlich geprüft, {state['open']} offen; Belegmarken und Quellen sind hier nicht geprüft. "
                      "Diese Vorschau ist nicht freigegeben.")
        elif articles_module.read(raw["body"])[0] is not None:
            origin = (f"{written}. Jede Passage, auch Titel und Überschriften, wurde vor der Freigabe einzeln fachlich "
                      "geprüft; Zitate und berechnete Befunde wurden unmittelbar vor diesem Export erneut gegen die "
                      "gespeicherten Originale geprüft. Die Fassung ist für einen bestimmten Zweck freigegeben; das "
                      "Manifest (manifest.json) nennt die Prüfsummen aller Dateien und Quellen.")
        else:
            # The title is no passage of the text (given beside it; owner decision 17): it was checked for hidden
            # wording, not reviewed as a passage, and the page does not claim more.
            origin = (f"{written}. Jede Passage, auch die Überschriften, wurde vor der Freigabe einzeln fachlich "
                      "geprüft; der Titel steht neben dem Text und wurde auf gesperrten Wortlaut geprüft, nicht als "
                      "Passage. Zitate und berechnete Befunde wurden unmittelbar vor diesem Export erneut gegen die "
                      "gespeicherten Originale geprüft. Die Fassung ist für einen bestimmten Zweck freigegeben; das "
                      "Manifest (manifest.json) nennt die Prüfsummen aller Dateien und Quellen.")
        return _ENV.get_template("article.html.j2").render(
            title=title, style=Markup(pages.STYLE), preview=preview, facts=facts,
            blocks=blocks, notes=notes, sources=listed, origin=origin, assets=assets)

    # -- preview and export ---------------------------------------------------------------------

    def preview(self, slug: str, out: Path, *, number: int | None = None) -> Path:
        """The page of a version as it would look, marked as a preview, written to the new file ``out`` with
        the KERN files next to it; not recorded, not a release. An internal working output (ADR-079): decided
        for the workspace's level and its blocks, and put out by the writer, which overwrites nothing."""
        out = Path(out)
        folder = out.parent.resolve()
        if output.in_store(folder, self.k.ctx.root):   # before any folder is made (datenschicht-2)
            raise KnowledgeError("no preview: the target of an output must lie outside the store")
        if out.name.casefold() == "kern":   # the KERN files go into kern/ beside the page (p13-befunde-C.md 3)
            raise KnowledgeError("no preview: a page named kern would stand where its KERN files belong "
                                 "(choose another name)")
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except (FileExistsError, NotADirectoryError):   # a file where the folder of the page belongs: it stays
            raise KnowledgeError("no preview: the folder of the page is a file; a preview overwrites nothing "
                                 "(choose a new folder)") from None
        try:
            # the KERN files beside the page are this software's, never anything of the person's: refused
            # before the page is made if something else stands at their place (ADR-079: nothing is overwritten)
            with pages.assets_beside(folder) as add_assets:
                with output.staging(self.k.ctx) as stage:   # before the first read of what goes out (E-3)
                    subject = self.articles.output_subject(slug, number)
                    page = self._preview_page(subject, slug, number, "kern/")
                    (stage.path / out.name).write_text(page, encoding="utf-8")
                    stage.release(self.k.authority, subject, Output.INTERNAL, "preview (not released)", out,
                                  single=out.name)
                try:
                    add_assets()   # the stylesheet and fonts of the software, no content of the workspace
                except pages.AssetsInTheWay as error:
                    raise KnowledgeError(f"the preview was written to {out.name}, but its KERN files were not: "
                                         f"{error}; nothing there was overwritten") from None
        except pages.AssetsInTheWay as error:
            raise KnowledgeError(f"no preview: {error}; a preview overwrites nothing "
                                 "(choose a new folder)") from None
        except StoreError as error:
            if error.code != "protection":
                raise
            raise KnowledgeError(f"no preview: {error.detail or error}") from None
        return out

    def preview_html(self, slug: str, *, number: int | None = None, assets: str = "kern/") -> str:
        """The preview page itself (``assets``: where the KERN files are served), decided as an internal
        working output for exactly the bytes returned (``preview_response``)."""
        return self.preview_response(slug, number=number, assets=assets).decode("utf-8")

    def preview_response(self, slug: str, *, number: int | None = None, assets: str = "kern/") -> bytes:
        """The preview page as the bytes of a response to the operator's browser. The decision is made for
        these bytes, after the page was built: a block or a stricter level set while it was built refuses."""
        try:
            since = output.begin(self.k.ctx)       # before the first read of what goes out (E-3)
            subject = self.articles.output_subject(slug, number)
            body = self._preview_page(subject, slug, number, assets).encode("utf-8")
            return output.respond(self.k.ctx, self.k.authority, subject, Output.INTERNAL, "preview (not released)",
                                  body, since=since)[0]
        except StoreError as error:
            if error.code != "protection":
                raise
            raise KnowledgeError(f"no preview: {error.detail or error}") from None

    def _preview_page(self, subject, slug: str, number: int | None, assets: str) -> str:
        """Hidden passages show as ``[gesperrt]``; source marks are not checked; the review is stated as it
        stands. Made from what the subject shows, so the decision checks what was shown."""
        raw = self.articles._raw_version(slug, number)
        if raw is None:
            raise KnowledgeError(f"article {slug} has no version")
        if flowtext.form_of(raw["parser"]):     # the page states the review of single passages (ADR-082)
            raise KnowledgeError(f"no preview: {FLOW_NO_EXPORT}")
        shown, _ = subject.shown()
        if shown["body"] is None:
            raise KnowledgeError(f"version {raw['number']} {shown['protected']}; no preview")
        cited, texts = [], self.articles._hidden_texts(record=False)
        for claim in sorted({row_number(c) for c in claim_marks(shown["body"])}):
            status = self.k.status(claim)
            if status["usable"]:
                row = self.k.claim(claim)
                # a claim that hands on hidden wording holds the release (``problems``); its wording is not shown
                shown_text = HIDDEN if self.articles.claim_repeats_hidden(claim, row["text"], texts) else row["text"]
                cited.append({"id": claim, "kind": row["kind"], "text": shown_text, "state": status["state"],
                              "evidence": []})
        valid = self.articles.reviews(slug, raw["number"])
        state = {"total": len(valid), "valid": sum(1 for r in valid.values() if r and r["result"] == "ok")}
        state["open"] = state["total"] - state["valid"]
        return self._page(raw, shown, {"claims": cited, "marks": {}, "sources": [], "approval": None,
                                       "review_state": state}, preview=True, assets=assets)

    def export(self, slug: str, out_dir: Path, *, purpose: str, actor: str, number: int | None = None,
               case: str | None = None, progress=None) -> dict:
        """The released export of an approved version for ``purpose``, after the preflight; any obstacle
        and nothing is written. ``out_dir`` must be empty or new and lie outside the store.

        The files are made in a staging inside the store. Inside the transaction that records the export, in
        this order: the last checks, then the protection decision for exactly these files and their move into
        ``out_dir`` (``data/output``), then the commit. A refusal moves nothing; a commit that fails after the
        move removes the folder again."""
        out_dir = Path(out_dir).resolve()
        if output.in_store(out_dir, self.k.ctx.root):
            raise KnowledgeError("the export folder must lie outside the store")
        if out_dir.exists() and (not out_dir.is_dir() or any(out_dir.iterdir())):
            raise KnowledgeError(f"{out_dir} exists and is not an empty folder")
        out_dir.parent.mkdir(parents=True, exist_ok=True)
        # The staging comes first, before the preflight reads anything (E-3): an original deleted from here on
        # refuses the release; one deleted before is gone from everything read. A failure leaves neither a
        # folder nor a record.
        with output.staging(self.k.ctx) as stage:
            # every database it reads is whole, before anything is read (#207 Paket 12)
            stage.check_whole(also=knowledge_store.passing_on_marks)
            if wanting := articles_module.public_marks_obstacles(self.k.ctx, self.k.authority, "the text"):
                raise ExportError(wanting)
            check = self.preflight(slug, purpose=purpose, number=number, case=case, progress=progress)
            if check["obstacles"]:
                raise ExportError(check["obstacles"])
            if progress:
                progress("Dateien schreiben", 1, 1)
            raw = check["version"]
            subject = self._subject(slug, raw["number"], purpose, check)
            shown, _ = subject.shown()
            return self._write(stage, subject, out_dir, slug, raw, shown, check, purpose, actor)

    def _subject(self, slug: str, number: int, purpose: str, check: dict):
        return self.articles.output_subject(slug, number, purpose=purpose)

    def _contents(self, stage, slug: str, raw: dict, shown: dict, check: dict) -> None:
        """Write what the export consists of into the staging, all but the manifest."""
        page = self._page(raw, shown, check, preview=False)  # assets in the folder's own kern/
        pages.write_assets(stage.path)
        (stage.path / "index.html").write_text(page, encoding="utf-8")

    def _write(self, stage, subject, out_dir: Path, slug: str, raw: dict, shown: dict, check: dict, purpose: str,
               actor: str) -> dict:
        staging = stage.path
        self._contents(stage, slug, raw, shown, check)
        files = sorted(p for p in staging.rglob("*") if p.is_file())
        article = self.articles.article(slug)
        manifest = {
            **self._described(slug, raw, check, purpose),
            "files": [{"path": str(p.relative_to(staging)), "sha256": digest(p.read_bytes()), "bytes": p.stat().st_size}
                      for p in files],
            "exported_at": _now(), "exported_by": actor if actor == raw["created_by"] else "recorded internally",
            "software": texts.software_version(),
            "limits": "A source reporting something is not proof that it is true; quotes are excerpts, no full texts."}
        return self._record(stage, subject, out_dir, files, manifest, article, raw, check, purpose, actor)

    def _described(self, slug: str, raw: dict, check: dict, purpose: str) -> dict:
        """What a manifest says about one exported article version: the version, its approval for the purpose,
        what the preflight checked, and the claims, marks, sources and shares it found (``check``). Also the
        part of a collection export's manifest for each of its parts (``knowledge.collections``)."""
        article = self.articles.article(slug)
        approval = check["approval"]
        return {
            "format": FORMAT, "kind": "released export (not a publication)",
            # the title as it may be shown now: never a hidden wording (the decision refuses such a version anyway)
            "article": {"slug": slug, "uid": article["uid"], "title": self.articles.shown_title(raw["title"]),
                        "kind": article["kind"]},
            "version": {"number": raw["number"], "uid": raw["uid"], "sha256": raw["sha256"], "created_at": raw["created_at"],
                        "author": raw["created_by"], "tools": raw["tools"], "parser": raw["parser"]},
            "approval": {"purpose": purpose, "uid": approval["uid"], "at": approval["at"],
                         "version_sha256": approval["version_sha256"],
                         "approved_by": approval["actor"] if approval["actor"] == raw["created_by"]
                         else "recorded internally"},
            "preflight": {"result": "no obstacles", "checks": [
                "approval for this version and purpose holds", "every passage validly reviewed, nothing hidden",
                "evidence of every cited claim verified again (quotes in their stored texts, findings recomputed)",
                "every cited claim usable",
                "every contributing original stored, permitted to be read and referenced now, its current rules "
                "known, no internal upload (excerpts only, no full texts)",
                "every source mark resolved against the case and unchanged since approval",
                "every cited share usable in this workspace now (not revoked, same evidence state, its claim "
                "usable where it lies); the export adds no content of a cited share, and the text was compared "
                "with the claim wording of the shares it cites, directly or through a cited claim's basis (a copy "
                "of a share's wording in a text that cites no share is not recognized)"],
                "bound_case": ((check["approval"] or {}).get("binding") or {}).get("case"),
                # no obstacles, and recorded so that nobody reads the checks above as more than they are (B-21)
                "notices": [{key: notice[key] for key in ("code", "claim_uid", "evidence_uid", "text_version_uid",
                                                           "diagnostics", "problem")}
                            for notice in check.get("notices", [])],
                "notices_mean": "The checks above verify quotes in the stored text versions. They are no proof "
                                "that a stored text is the complete text of its original: a notice names a text "
                                "version whose parser reported problems (it may be incomplete, by an unknown "
                                "extent); no notice does not mean complete."},
            "claims": check["claims"], "marks": check["marks"], "sources": check["sources"],
            "shares": check["shares"],
            # the level this version is handed on under; compared again whenever the export is looked at
            "protection": self.articles.protection(slug, raw["number"])}

    def _record(self, stage, subject, out_dir: Path, files: list, manifest: dict, article: dict, raw: dict,
                check: dict, purpose: str, actor: str) -> dict:
        text = json.dumps(manifest, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
        (stage.path / "manifest.json").write_text(text, encoding="utf-8")
        manifest_sha = digest(text.encode("utf-8"))
        try:
            # The locks of the release first (target, then the shared deletion lock), then the transaction that
            # records the export: no lock of a lower rank is waited for while the database is held (#192, 5.3).
            # The record is written under the shared deletion lock, after the identity is compared (N5).
            with stage.locked(out_dir), self.k.pages_kept_until_commit(), self.k._transaction() as db:
                export_id = db.execute("INSERT INTO exports (article, version, purpose, out_dir, manifest_sha256, "
                                       "manifest, at, actor) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                                       (article["id"], raw["id"], purpose, str(out_dir), manifest_sha, text,
                                        manifest["exported_at"], actor)).lastrowid
                self._final_check(check, article["slug"], manifest.get("protection"))
                release(stage, self.k.authority, subject, purpose, out_dir)  # decided now, then moved
        except BaseException as error:
            # The export was not recorded. Whatever of it reached the target is taken back by the writer (only
            # what it placed itself); if that is not possible, the error says where it lies.
            not_recorded(stage, error)
            raise
        return {"export": export_id, "out_dir": str(out_dir), "manifest_sha256": manifest_sha,
                "files": len(files) + 1, "version": raw["number"], "purpose": purpose}

    def _final_check(self, check: dict, slug: str, recorded: str | None) -> None:
        """The last check of an export, inside the write transaction that records it (it reads, nothing is
        written); an ``ExportError`` stops the export. Also run for every part of a collection export.
        ``recorded``: the protection level the manifest states for this article version."""
        # The final release: the protection level is read again right now, so a level made stricter
        # (or removed) while a long preflight or a background job ran stops the export here.
        try:
            protection.require_level(self.k.ctx, Output.THIRD_PARTY)
        except StoreError as error:
            raise ExportError([error.detail or str(error)]) from None
        # And the shares the version cites, once more: each still usable, in the evidence state the
        # preflight saw. A share revoked or changed during the preflight stops the export here.
        now = self.articles._standing([s["share"] for s in check["shares"]])
        ended = [s["share"] for s in check["shares"] if now[s["share"]]["status"] != shared.ACTIVE
                 or now[s["share"]]["state_uid"] != s["state_uid"]]
        for claim in check["claims"]:  # and the bases of the cited claims, as the preflight saw them
            basis = self.k._basis_now(claim["id"])
            bound = _bound(basis["bases"])
            if basis["state"] not in BASIS_HOLDS or bound != claim.get("bases", []):
                ended += [f"that is the basis of claim A{claim['id']} (or its basis changed)"]
        if ended:
            raise ExportError([f"share {uid} may not be used here now" for uid in ended])
        # The texts of the cited claims, as the page and the manifest carry them, against the hidden wordings read
        # now (#207, Paket 2a): a block set while a long preflight ran stops the export here.
        try:
            texts = self.articles._hidden_texts(record=False)
            repeats = [(claim["id"], what) for claim in check["claims"]
                       for what in [self.articles.claim_repeats_hidden(claim["id"], claim["text"], texts)] if what]
        except StoreError as error:
            raise ExportError([error.detail or str(error)]) from None
        if repeats:
            raise ExportError([f"the cited claim A{claim} hands on hidden wording: {what}" for claim, what in repeats])
        # And the quote marks, once more (#207, Paket 2d): a block set on their place while the preflight ran.
        hidden_marks = marks_module.hidden_places(self.k, check["marks"])
        if hidden_marks:
            raise ExportError(hidden_marks)
        # And the fields that go out beside the text (Paket 9): the purpose and the labels the page and the manifest
        # name, against the hidden wordings and the wording of the shares the version cites or rests on, read now.
        # What cannot be checked now refuses.
        fields = field_obstacles(check.get("fields") or {}, self.articles._hidden_texts(record=False),
                                 self.articles.share_wordings(check.get("field_shares")),
                                 own=set(check.get("own_fields") or ()))
        if fields:
            raise ExportError(fields)
        # The level the manifest states was read when the manifest was written. Read once more now: if it is
        # another one (made stricter meanwhile, here or where a cited share comes from), the manifest would
        # hand the version on under a level that does not hold. Nothing is exported; the person exports again.
        try:
            level = self.articles.protection(slug, check["version"]["number"])
        except KnowledgeError:
            level = None
        if level != recorded or level not in PROTECTION_LEVELS:
            raise ExportError([f"the protection level changed while the export was made (now {level or 'none'}, "
                               f"in the manifest {recorded or 'none'}); export again"])

    # -- existing exports -----------------------------------------------------------------------

    def _affected_passages(self, slug: str, number: int, claims: set[int], marks: set[str],
                           shares: set[str] = frozenset()) -> list[dict]:
        if not claims and not marks and not shares:
            return []
        try:
            raw = self.articles._raw_version(slug, number)
            return _passages_hit(self.articles.passages(slug, number), claims, marks, shares,
                                 articles_module.passage_parts(raw["body"]) if raw and raw["body"] else None)
        except KnowledgeError:
            return []

    def exports(self, slug: str | None = None, number: int | None = None) -> list[dict]:
        """Recorded exports with whether they still hold: the approval, the claims and the originals are
        checked again, and the files against the manifest. ``affected`` lists what changed; an export is
        never a publication. ``number``: only those of this version of the article; no other is checked."""
        return self._checked(slug, number)

    def exports_page(self, *, page: int, size: int) -> dict:
        """One page of ``exports()``: ``rows`` are its rows at the places ``(page - 1) * size`` to
        ``page * size``, each checked again as there; ``total`` is the number of recorded exports, ``page`` the
        page shown (the last one if there are fewer) and ``pages`` their number. An export the page does not
        show is not checked (#198 4.6)."""
        with self.k._db() as db:
            total = db.execute("SELECT COUNT(*) FROM exports e JOIN articles a ON a.id = e.article "
                               "JOIN article_versions v ON v.id = e.version").fetchone()[0]
        pages = max(1, -(-total // size))
        page = min(max(page, 1), pages)
        return {"rows": self._checked(None, limit=size, offset=(page - 1) * size), "total": total, "page": page,
                "pages": pages}

    def releases(self, slug: str) -> dict[int, str | None]:
        """{recorded export of an article: uid of the approval it was made under}, as its manifest in the store says."""
        with self.k._db() as db:
            return {number: (json.loads(manifest).get("approval") or {}).get("uid") for number, manifest in db.execute(
                "SELECT e.id, e.manifest FROM exports e JOIN articles a ON a.id = e.article WHERE a.slug = ?", (slug,))}

    @_together
    def _checked(self, slug: str | None, number: int | None = None, *, limit: int = -1, offset: int = 0) -> list[dict]:
        where = [(sql, value) for sql, value in (("a.slug = ?", slug), ("v.number = ?", number)) if value]
        with self.k._db() as db:
            rows = [dict(r) for r in db.execute(
                "SELECT e.*, a.slug, v.number FROM exports e JOIN articles a ON a.id = e.article "
                "JOIN article_versions v ON v.id = e.version" + (" WHERE " if where else "")
                + " AND ".join(sql for sql, _ in where) + " ORDER BY e.id LIMIT ? OFFSET ?",
                (*(value for _, value in where), limit, offset))]
            for row in rows:   # an export whose record a deletion erased (K2, ADR-080 section 3)
                row["erased_by"] = erasure.erased_since(db, [("exports", row["uid"])], "")
        for row in rows:
            manifest = json.loads(row.pop("manifest"))
            affected, row["passages"] = self._affected(manifest, row["slug"], row["number"], row["purpose"])
            if row["erased_by"]:
                affected.insert(0, affected_by_deletion(row["erased_by"]))
            # a folder that is not found (moved, or not reachable now) is not checked: neither "gilt" nor, for its files
            # alone, "betroffen" (Paket 10, owner decision 8 of 19.12.2026, B-12); only then the row says so, so a
            # row with its folder in place stays as it was
            found = folder_found(row["out_dir"])
            if found:
                damaged = verify_files(Path(row["out_dir"]), manifest, row["manifest_sha256"])
                affected += damaged
                if manifest.get("places") is not None and not damaged:      # a package (``flowexport``)
                    from open_intelligence.knowledge.flowexport import content_affected
                    affected += content_affected(self.articles, Path(row["out_dir"]))
            else:
                row["folder_not_found"] = True
            row["affected"] = affected
            row["holds"] = not affected and found
            # the purpose as it may be shown now (Paket 9): ``[gesperrt]`` while it repeats hidden wording or this
            # cannot be checked. Its approval no longer holds then, so only such an export is asked (and read anew).
            if APPROVAL_LAPSED in affected or any(not_asked(a.removeprefix("the text ")) for a in affected):
                row["purpose"] = self.articles.shown_field(row["purpose"])
        return rows

    def _affected(self, manifest: dict, slug: str, number: int, purpose: str) -> tuple[list[str], list[dict]]:
        """What changed for one exported article version since ``manifest`` was written, read now: (reasons,
        the passages they hit). The approval, every claim, every contributing original and every share are
        checked again, and the protection level that holds for the version now is compared with the one the
        export was made under (``Articles.protection``, the one answer for every way out). Also asked for
        every part of a collection export."""
        affected, claims_hit, marks_hit, shares_hit = [], set(), set(), set()
        approval = self.articles.approval_shown(slug, number)
        granted = next((a for a in approval["approvals"] if a["purpose"] == purpose), None)
        if approval["unasked"]:     # whether it holds cannot be told now, which is no ended approval
            affected.append(f"the text {approval['unasked']}")
        elif not granted or not granted["holds"]:
            affected.append(APPROVAL_LAPSED)
        # The level the export was handed on under, against the level that holds now. Stricter now (this
        # workspace's level, or one that goes with a cited share or the basis of a cited claim), or no level
        # at all: what was handed on is out under a level that no longer holds.
        try:
            level = self.articles.protection(slug, number)
        except KnowledgeError:
            level = None
        recorded = manifest.get("protection")  # exports made before C2.3 record none
        if level not in PROTECTION_LEVELS:
            affected.append("nothing of this version may leave now (no protection level, or a share it rests on "
                            "may not be used)")
        elif recorded in PROTECTION_LEVELS and PROTECTION_LEVELS.index(level) > PROTECTION_LEVELS.index(recorded):
            affected.append(f"the protection level is stricter now ({level}) than at export ({recorded})")
        for claim in manifest["claims"]:
            status = self.k.status(claim["id"])
            if not status["usable"]:
                affected.append(f"claim A{claim['id']} is no longer usable")
                claims_hit.add(claim["id"])
            if status["state"] != claim["state"]:
                # A claim confirmed again on other evidence does not make an old export valid again.
                affected.append(f"claim A{claim['id']}: evidence state {claim['state']} at export, now "
                                f"{status['state']}")
                claims_hit.add(claim["id"])
            bound = _bound(status["bases"])
            if status["basis"] not in BASIS_HOLDS or bound != (claim.get("bases") or []):
                # the shares the claim rested on at export: ended, or not the same ones any more
                affected.append(f"claim A{claim['id']}: the shares it rests on are not those of the export "
                                "or may no longer be used")
                claims_hit.add(claim["id"])
        for source in manifest["sources"]:  # every contributing original, also those of a Verlauf
            obstacle, _ = self._passable(source["sha256"])
            if obstacle:
                affected.append(obstacle)
                for user in source.get("used_by") or []:
                    if re.fullmatch(r"A\d+", user):
                        claims_hit.add(int(user[1:]))
                    else:
                        marks_hit.add(user)
        if manifest.get("places") is not None:      # a package: its notes and quotes are no claims (``flowexport``)
            from open_intelligence.knowledge.flowexport import package_affected
            affected += package_affected(self.k, manifest)
        recorded = manifest.get("shares") or []  # exports made before C2.2 cite none
        now = self.articles._standing([s["share"] for s in recorded])
        for item in recorded:
            state = now[item["share"]]
            if state["status"] != shared.ACTIVE:
                affected.append(f"share {item['share']} may no longer be used here ({state['status']})")
                shares_hit.add(item["share"])
            elif state["state_uid"] != item["state_uid"]:
                affected.append(f"share {item['share']}: another evidence state than at export")
                shares_hit.add(item["share"])
            elif item.get("protection") in PROTECTION_LEVELS and (
                    state["protection"] not in PROTECTION_LEVELS or PROTECTION_LEVELS.index(state["protection"])
                    > PROTECTION_LEVELS.index(item["protection"])):
                # the level that goes with this share was made stricter after the export
                affected.append(f"share {item['share']}: a stricter protection level than at export "
                                f"({state['protection']}, then {item['protection']})")
                shares_hit.add(item["share"])
        return affected, self._affected_passages(slug, number, claims_hit, marks_hit, shares_hit)


def _same_case(ctx, name: str, incarnation) -> bool:
    """Whether the case ``name`` exists now as the incarnation an approval was bound to."""
    from open_intelligence.cases.store import CaseStore
    try:
        return isinstance(incarnation, int) and CaseStore(ctx).incarnation(name) == incarnation
    except CaseError:
        return False


def release(stage, authority, subject, purpose: str, out_dir: Path) -> dict:
    """The last step of a released export, inside the transaction that records it: the protection decision
    for exactly the staged files and their move into ``out_dir`` (``data/output``). A refusal is an
    ``ExportError`` and moves nothing; what became of the output is said in the message."""
    try:
        return stage.release(authority, subject, Output.THIRD_PARTY, purpose, out_dir)
    except StoreError as error:
        if error.code != "protection":
            raise
        refusal = ExportError([error.detail or str(error)])
        refusal.output = getattr(error, "output", None)     # what became of the output stays with the error
        raise refusal from None


def not_recorded(stage, error: BaseException) -> None:
    """An export whose record was not committed: its output is taken back through the writer
    (``data/output.undo``). If it cannot be taken back, an ``ExportError`` says so and where it lies, with
    ``error`` as its cause; it is never left behind unmentioned."""
    try:
        output.undo(stage, error)
    except StoreError as left:
        refusal = ExportError([f"the export was NOT recorded, and its files could not be removed again: "
                               f"{left.detail or left}"])
        refusal.output = getattr(left, "output", None)
        raise refusal from error


def _passages_hit(passages: list[dict], claims: set[int], marks: set[str], shares=frozenset(),
                  parts: list[list[str]] | None = None) -> list[dict]:
    """The passages of an exported version that cite an affected claim or share or carry an affected source
    mark. ``marks`` are written as the manifest names them (``[[S1]]``, ``[[S1 > "…"]]``). A passage carries one
    when its text holds it as written, or when one of its parts (``parts``: ``articles.passage_parts`` of the
    version's body, a table line cell by cell) holds a source mark that reads the same up to white space:
    ``[[S1|das Papier]]``, ``[[ S1 ]]`` or a quote with doubled spaces. A passage whose text is hidden is never
    read."""
    found = []
    wanted: dict[str, set[str]] = {}
    for m in marks:
        wanted.setdefault(" ".join(m.split()), set()).add(m)
    for p in passages:
        cited = sorted(c for c in p["claims"] if c in claims)
        carried = {m for m in marks if p["text"] is not None and m in p["text"]}
        index = p["position"] - 1
        if p["text"] is not None and parts is not None and 0 <= index < len(parts):
            for part in parts[index]:
                for spec in marks_module.specs_in(part):
                    carried |= wanted.get(" ".join(f"[[{spec}]]".split()), set())
        carried = sorted(carried)
        shared_ = sorted(s for s in p.get("shares", []) if s in shares)
        if cited or carried or shared_:
            found.append({"position": p["position"], "claims": cited, "marks": carried, "shares": shared_})
    return found


# What a list of exports says of one whose folder is not found where it was written (Paket 10, owner decision 8 of
# 19.12.2026, B-12): its files are not checked, so it neither holds nor is it affected by them.
FOLDER_NOT_FOUND = "Ordner nicht gefunden oder nicht erreichbar (verschoben?) – Dateien nicht geprüft"


def folder_found(out_dir) -> bool:
    """Whether the folder an export was written to is there and can be read now, so its files can be checked."""
    try:
        path = Path(out_dir)
        return path.is_dir() and os.access(path, os.R_OK | os.X_OK)
    except (OSError, ValueError):
        return False


def export_state(row: dict) -> str:
    """The one line of a list of exports (articles and collections) on whether a recorded export still holds:
    ``gilt``; ``betroffen – <reasons>``; and, where the folder is not found, ``FOLDER_NOT_FOUND`` (alone, or after
    the reasons the content gives; ``folder_not_found`` is set only on such a row)."""
    if row["holds"]:
        return "gilt"
    said = ["betroffen – " + "; ".join(row["affected"])] if row["affected"] else []
    if row.get("folder_not_found"):
        said.append(FOLDER_NOT_FOUND)
    return "; ".join(said)


# macOS Finder writes this file into a folder a person looks at; it is no part of an export and changes none of its files.
FINDER_FILE = ".DS_Store"


def verify_files(out_dir: Path, manifest: dict, manifest_sha256: str | None = None) -> list[str]:
    """Differences between an export folder and its manifest: the manifest file itself against the
    SHA-256 recorded with the export, and every file it lists (missing, changed or extra files; ``FINDER_FILE`` is no
    extra file). Asked only for a folder that is found (``folder_found``); one gone meanwhile is named without its path."""
    if not out_dir.is_dir():
        return ["the export folder is gone"]
    problems, listed = [], {f["path"] for f in manifest["files"]}
    written = out_dir / "manifest.json"
    if manifest_sha256 is not None:
        if not written.is_file():
            problems.append("manifest.json is missing")
        elif digest(written.read_bytes()) != manifest_sha256:
            problems.append("manifest.json differs from the manifest recorded with the export")
    for entry in manifest["files"]:
        path = out_dir / entry["path"]
        if not path.is_file():
            problems.append(f"file missing: {entry['path']}")
        elif digest(path.read_bytes()) != entry["sha256"]:
            problems.append(f"file changed: {entry['path']}")
    for path in out_dir.rglob("*"):
        if path.name == FINDER_FILE and path.is_file() and not path.is_symlink():
            continue
        if path.is_file() and path.name != "manifest.json" and str(path.relative_to(out_dir)) not in listed:
            problems.append(f"file not in the manifest: {path.relative_to(out_dir)}")
    return problems
