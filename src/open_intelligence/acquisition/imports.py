"""Importing a file a person chose into a private workspace: one import core for every entry point.

``import_original`` takes the file's bytes and name, where it came from, and the operator's choice about
external processing, and stores it through ``OriginalStore.put`` with its provenance and source rules. The
command line (``originals import``) and the Redaktion (C1.1) are adapters: they read the bytes (a path, an
upload) and show the answer; neither has storing logic of its own.

Rules (ADR-066/067, C1.0c):

- only into a private workspace, never the public area, and within the store's size limit;
- external model processing of an imported file is permitted **only with the operator's explicit opt-in**
  (``allow_external``), with or without a stated address (ADR-072, amending ADR-067). A stated public web
  address (``public_url``, recorded as stated, never verified) is provenance: it can only narrow, never
  grant. If its website forbids external processing, an opt-in is refused; its full-text ban applies;
- a workspace with the protection level ``keine_externe_ki`` refuses that opt-in;
- the content type is decided from the content (``documents.extract.detect_format``), never from the name.

A refusal is an ``ImportRefused`` with a short code; nothing is stored then.

The same file stored before (#207, Paket 6): the result names the earlier copies of the same bytes, looked up
only where this workspace reads (its own partition and the public area, ``ScopeContext.readable``), never in
another workspace; ``passing_on_change`` says whether the new copy changes what may be passed on (an internal
copy without a public origin bars passing on every copy, ``protection.internal_upload``). The new copy
is stored all the same: the rule stays, the person is told.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date as calendar_date, datetime, timezone
from pathlib import PurePath
import re
import sqlite3
import urllib.parse

from open_intelligence.acquisition.common import (LOCAL_FILE, external_ai_for_url, private_file_restrictions,
                                                  web_source_restrictions)
from open_intelligence.acquisition.sources import no_full_text_for_url
from open_intelligence.data import protection
from open_intelligence.data.original_store import OriginalRecord, StoreError
from open_intelligence.documents.extract import detect_format

# The content types the formats ``detect_format`` tells apart are stored as.
CONTENT_TYPES = {"pdf": "application/pdf", "json": "application/json", "html": "text/html",
                 "xml": "application/xml", "plain": "text/plain",
                 "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                 "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                 "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
MAX_NAME = 255
MAX_URL = 2048
MAX_DESCRIPTION = 300
# Formats whose text a quote can be verified in (``documents.source_text.text_of``: pdftotext, or the UTF-8
# text). A Word, PowerPoint or Excel file, JSON or XML is refused where only these are wanted (C1.1).
QUOTABLE = ("pdf", "html", "plain")
_DATE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")


class ImportRefused(ValueError):
    """The file is not stored; ``code`` says why (``public_area``, ``too_large``, ``protection``, ``name``,
    ``url``, ``url_credentials``, ``forbidden_by_site``, ``format``, ``description``, ``empty``)."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class EarlierCopy:
    """A copy of the same bytes stored before this import, in a partition this workspace reads: ``store`` and
    ``scope`` of that partition and the stored ``retrieval``."""
    store: object
    scope: str
    retrieval: object

    @property
    def internal(self) -> bool:
        return protection.internal_upload(self.retrieval)


@dataclass(frozen=True)
class ImportResult:
    retrieval: object
    external_permitted: bool
    source_url: str
    metadata: dict = field(default_factory=dict)
    earlier: tuple = ()     # EarlierCopy of the same bytes, oldest first, own partition before the public area

    @property
    def full_text_ban(self) -> dict | None:
        return self.metadata.get("full_text_ban")

    @property
    def passing_on_change(self) -> str | None:
        """What the new copy means for passing on documents with these bytes (the rule of
        ``protection._sources``; nothing here decides it): ``"now_barred"`` if this copy is an internal upload
        without a public origin and no earlier copy was, so what could be passed on before no longer can
        (outputs that cited it are affected); ``"still_barred"`` if this copy states a public origin but an
        earlier internal copy keeps barring it; None otherwise (also with no earlier copy)."""
        return passing_on_change(self.retrieval, self.earlier)


def passing_on_change(new, earlier) -> str | None:
    """See ``ImportResult.passing_on_change``: ``new`` is the stored retrieval, ``earlier`` its ``EarlierCopy``."""
    if not earlier:
        return None
    barred_before = any(copy.internal for copy in earlier)
    if protection.internal_upload(new):
        return None if barred_before else "now_barred"
    return "still_barred" if barred_before else None


def earlier_copies(ctx, authority, retrieval) -> tuple:
    """The other copies of ``retrieval``'s bytes where ``ctx`` reads: its own partition, then (for a workspace)
    the public area; never another workspace. Oldest first within a partition. A partition that cannot be read
    now is left out: this only informs (the file is stored already); every output decides anew."""
    found = []
    for store in ctx.readable():
        try:
            if store.exists():
                found += [EarlierCopy(store, store.scope, other)
                          for other in store.list(authority=authority, sha256=retrieval.sha256)
                          if other.retrieval_id != retrieval.retrieval_id]
        except (StoreError, OSError, sqlite3.Error):
            continue
    return tuple(found)


def content_type_of(content: bytes) -> str:
    """The content type of a file, decided from its bytes alone."""
    return CONTENT_TYPES.get(detect_format(content, None, None), "application/octet-stream")


def _name(name: str) -> str:
    """The file's own name, without any folder a client may have sent along."""
    base = PurePath(str(name or "").replace("\\", "/")).name.strip()
    if not base or base in (".", "..") or len(base) > MAX_NAME or any(ord(ch) < 32 for ch in base):
        raise ImportRefused("name", f"a file needs a name of at most {MAX_NAME} printable characters")
    return base


def _public_url(url: str) -> str:
    url = url.strip()
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or len(url) > MAX_URL:
        raise ImportRefused("url", f"a public address is an http(s) address with a host name (at most {MAX_URL} "
                                   "characters)")
    if parts.username or parts.password:
        raise ImportRefused("url_credentials", "a public address must not contain a user name or password; a public "
                                               "page needs none")
    return url


def _calendar(date: str) -> bool:
    """A year, a month of a year or a day that exists (no month 13, no 30 February)."""
    if not _DATE.match(date):
        return False
    year, month, day = (date.split("-") + ["01", "01"])[:3]
    try:
        calendar_date(int(year), int(month), int(day))
    except ValueError:
        return False
    return True


def _described(title: str, author: str, date: str) -> dict:
    """Title, author and date as the person gives them (recorded as stated, not verified)."""
    given = {}
    for key, value in (("title", title), ("author", author)):
        value = " ".join(str(value or "").split())
        if len(value) > MAX_DESCRIPTION:
            raise ImportRefused("description", f"{key} has more than {MAX_DESCRIPTION} characters")
        if value:
            given[key] = value
    date = str(date or "").strip()
    if date and not _calendar(date):
        raise ImportRefused("description", "the date is a real calendar date: YYYY, YYYY-MM or YYYY-MM-DD")
    if date:
        given["date"] = date
    return given


def import_original(ctx, authority, *, content: bytes, name: str, public_url: str | None = None,
                    allow_external: bool = False, imported_by: str = "local operator file selection",
                    title: str = "", author: str = "", date: str = "",
                    formats: tuple[str, ...] | None = None) -> ImportResult:
    """Store ``content`` as an original of the private workspace ``ctx``. See the module for the rules.
    ``title``, ``author`` and ``date`` are stored as stated; ``formats`` (e.g. ``QUOTABLE``) refuses any other
    format, decided from the content."""
    if not ctx.is_private:
        raise ImportRefused("public_area", "files are imported only into a workspace: private files are never "
                                           "stored in the public area")
    store = ctx.originals()
    if not content:   # e.g. a failed download or an empty export: nothing to cite, so nothing is stored
        raise ImportRefused("empty", "the file is empty (0 bytes); nothing was stored")
    if len(content) > store.max_bytes:
        raise ImportRefused("too_large", f"file exceeds the store limit of {store.max_bytes:,} bytes")
    # asked of the one table of levels (ADR-079, B-08): a known level that excludes external endpoints
    if allow_external and ctx.protection in protection.LEVELS \
            and not protection.allows(ctx.protection, protection.Endpoint.EXTERNAL):
        raise ImportRefused("protection", f"{ctx.label} excludes external model processing (protection level "
                                          f"{ctx.protection})")
    name = _name(name)
    found = detect_format(content, None, None)
    if formats is not None and found not in formats:
        raise ImportRefused("format", f"a file of this kind ({found}) is not accepted here; accepted: "
                                      f"{', '.join(formats)} (decided from the content, not the name)")
    metadata = {"original_filename": name, "imported_by": imported_by, **_described(title, author, date),
                "workspace_protection": ctx.protection or "unknown"}
    if public_url:
        source_url = _public_url(public_url)
        decision = external_ai_for_url(source_url)
        if allow_external and not decision["permitted"]:
            raise ImportRefused("forbidden_by_site", f"{decision['site']} forbids external model processing "
                                                     f"({decision['reason']}); it cannot be permitted for this file")
        # A stated address is never verified, so it never grants external processing by itself (ADR-072): only
        # the operator's explicit opt-in does, and the website's rule can still forbid it.
        permitted = bool(allow_external)
        metadata.update({"public_url": source_url, "origin": "downloaded by the operator from a public web address "
                                                             "(stated at import, not verified)",
                         "external_ai": {**decision, "permitted": permitted, "opt_in": permitted, "rule": "ADR-072",
                                         "website_permits": decision["permitted"],
                                         "reason": ("explicit opt-in at import; the website forbids nothing known"
                                                    if permitted else decision["reason"] if not decision["permitted"]
                                                    else "a stated address alone does not permit it; not "
                                                    "permitted without an explicit opt-in")}})
        ban = no_full_text_for_url(source_url)
        if ban:  # the source's terms forbid passing such documents on in full
            metadata.update({"full_text_disclosure": False, "full_text_ban": {"source": ban[0], "reason": ban[1]}})
        restrictions = web_source_restrictions(permitted)
    else:
        permitted = bool(allow_external)
        metadata.update({"origin": "internal file (no public web address stated)",
                         "external_ai": {"permitted": permitted, "opt_in": permitted, "rule": "ADR-067",
                                         "reason": "internal file: explicit opt-in at import" if permitted
                                         else "internal file: not permitted without an explicit opt-in"}})
        restrictions = private_file_restrictions(permitted)
        source_url = f"local-file:{name}"
    record = OriginalRecord(content, LOCAL_FILE, "file", name, source_url, source_url,
                            datetime.now(timezone.utc).isoformat(), content_type_of(content), None, metadata)
    retrieval = store.put(record, restrictions=restrictions, authority=authority).retrieval
    return ImportResult(retrieval, permitted, source_url, metadata, earlier_copies(ctx, authority, retrieval))
