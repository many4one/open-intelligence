"""Deterministic, structure-aware chunking of extracted blocks.

- A heading closes the current chunk and updates the heading ancestry; every chunk
  carries the ancestry of the section it belongs to.
- Paragraphs and list items are joined until the target size; a block larger than
  the maximum is split at sentence, then whitespace boundaries.
- A table is its own chunk (or several, split by rows with the header row repeated),
  preceded by its caption when the caption directly precedes it.
- Chunk ids hash the source SHA-256, the configuration digest, the position and the
  text, so the same original processed with the same configuration yields the same ids.

Docling's HybridChunker was considered: it needs a Hugging Face tokenizer, which would
be downloaded on first use. That conflicts with offline processing without automatic
downloads, so sizes here are measured in characters.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import re

from open_intelligence.documents.extract import Block

CHUNKER_VERSION = "documents-chunker/v2"   # v2: exact offsets, size limit for all table parts
_SENTENCE = re.compile(r"(?<=[.!?;:])\s+")


@dataclass(frozen=True)
class ChunkConfig:
    target_chars: int = 1500
    max_chars: int = 3000

    def __post_init__(self):
        if not 200 <= self.target_chars <= self.max_chars <= 20000:
            raise ValueError("chunk sizes: 200 <= target <= max <= 20000 characters")

    def describe(self) -> dict:
        return {"chunker": CHUNKER_VERSION, "target_chars": self.target_chars, "max_chars": self.max_chars}


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    sequence: int
    text: str
    headings: tuple[str, ...]
    pages: tuple[int, ...]
    kinds: tuple[str, ...]
    # Exact offsets in the document's extracted text (all block texts joined by "\n"):
    # extracted_text[text_start:text_end] == text. None when the chunk is not one contiguous
    # piece of that text (a table part with its repeated header row).
    text_start: int | None
    text_end: int | None
    # Original bytes of the block(s) the text comes from, mapped deterministically (HTML/XML/text only).
    # It covers the source blocks; it is not a verified location of this exact text.
    byte_range: tuple[int, int] | None


def digest(value) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def _split_spans(text: str, limit: int) -> list[tuple[int, int]]:
    """(start, end) spans of ``text`` of at most ``limit`` characters, cut at sentence
    boundaries if possible, else at whitespace, else hard. Each piece is exactly
    ``text[start:end]`` (no re-joined whitespace), so its offsets are exact."""
    sentences, cursor = [], 0
    for match in _SENTENCE.finditer(text):
        sentences.append((cursor, match.start()))
        cursor = match.end()
    sentences.append((cursor, len(text)))
    spans: list[tuple[int, int]] = []
    current: tuple[int, int] | None = None
    for s_start, s_end in sentences:
        while s_end - s_start > limit:                       # one sentence longer than the limit
            if current:
                spans.append(current)
                current = None
            cut = text.rfind(" ", s_start, s_start + limit)
            cut = cut if cut > s_start + limit // 2 else s_start + limit
            spans.append((s_start, cut))
            s_start = cut
            while s_start < s_end and text[s_start].isspace():
                s_start += 1
        if s_start >= s_end:
            continue
        if current and s_end - current[0] > limit:
            spans.append(current)
            current = (s_start, s_end)
        else:
            current = (current[0], s_end) if current else (s_start, s_end)
    if current:
        spans.append(current)
    return [(a, b) for a, b in spans if text[a:b].strip()]


def _table_parts(block: Block, config: ChunkConfig) -> list[tuple[str, tuple[int, int] | None]]:
    """(text, span in the table's text or None) per part, each at most ``max_chars``.
    Large tables are split by rows; the header row is repeated when it is short enough
    (then the part is not one contiguous span: None). Oversized rows or headers are split
    like long text."""
    limit = config.max_chars
    if len(block.text) <= limit:
        return [(block.text, (0, len(block.text)))]
    rows = block.rows or ()
    lines = [" | ".join(r) for r in rows]
    if len(lines) < 2 or "\n".join(lines) != block.text:
        return [(block.text[a:b], (a, b)) for a, b in _split_spans(block.text, limit)]
    spans, cursor = [], 0
    for line in lines:
        spans.append((cursor, cursor + len(line)))
        cursor += len(line) + 1
    header = lines[0]
    repeat = len(header) + 1 <= limit // 2
    room = limit - (len(header) + 1 if repeat else 0)       # characters left for rows in a repeated part
    parts: list[tuple[str, tuple[int, int] | None]] = []
    group: list[int] = [0]                                   # line indices; the first part starts with the header

    def close():
        if not group:
            return
        text = "\n".join(lines[i] for i in group)
        if group[0] == 0 or not repeat:
            parts.append((text, (spans[group[0]][0], spans[group[-1]][1])))
        else:
            parts.append((header + "\n" + text, None))
        group.clear()

    if len(header) > limit:                                  # a header longer than a whole chunk
        group.clear()
        parts.extend((block.text[a:b], (a, b)) for a, b in _split_spans(header, limit))

    def length(g: list[int]) -> int:
        size = sum(len(lines[i]) for i in g) + max(len(g) - 1, 0)
        return size + (len(header) + 1 if g and g[0] != 0 and repeat else 0)

    for index in range(1, len(lines)):
        line = lines[index]
        if len(line) > room:                                 # oversized row: split it on its own
            close()
            offset = spans[index][0]
            for a, b in _split_spans(line, room):
                parts.append(((header + "\n" if repeat else "") + line[a:b],
                              None if repeat else (offset + a, offset + b)))
            continue
        if group:
            grown = length(group) + 1 + len(line)
            # never above max_chars; above the target only to keep the header with one row
            if grown > limit or (grown > config.target_chars and group != [0]):
                close()
        group.append(index)
    close()
    return parts


def chunk(blocks: list[Block], *, source_sha256: str, config: ChunkConfig, processing_digest: str) -> list[Chunk]:
    chunks: list[Chunk] = []
    ancestry: list[tuple[int, str]] = []
    pending: list[tuple] = []   # (block, text, text_start, text_end); offsets None if not exact
    position = 0

    def emit(parts: list[tuple[Block, str, int, int]], text: str | None = None):
        if not parts:
            return
        body = text if text is not None else "\n".join(p[1] for p in parts)
        headings = tuple(h for _, h in ancestry)
        ranges = [p[0].byte_range for p in parts if p[0].byte_range]
        # exact offsets only if the parts are adjacent in the extracted text and the body is
        # exactly that text (so extracted_text[start:end] == body); otherwise no offsets
        exact = all(p[2] is not None for p in parts) and all(
            b[2] == a[3] + 1 for a, b in zip(parts, parts[1:])) and body == "\n".join(p[1] for p in parts)
        sequence = len(chunks)
        chunks.append(Chunk(
            digest([source_sha256, processing_digest, sequence, headings, body])[:40], sequence, body, headings,
            tuple(sorted({p[0].page for p in parts if p[0].page is not None})),
            tuple(dict.fromkeys(p[0].kind for p in parts)), parts[0][2] if exact else None,
            parts[-1][3] if exact else None,
            (min(r[0] for r in ranges), max(r[1] for r in ranges)) if ranges and len(ranges) == len(parts) else None))

    def flush():
        emit(pending)
        pending.clear()

    for block in blocks:
        start, end = position, position + len(block.text)
        position = end + 1
        if block.kind == "heading":
            flush()
            level = block.level or 1
            while ancestry and ancestry[-1][0] >= level:
                ancestry.pop()
            ancestry.append((level, block.text))
            continue
        if block.kind == "table":
            caption = pending.pop() if pending and pending[-1][0].kind == "caption" else None
            flush()
            parts = _table_parts(block, config)
            for number, (text, span) in enumerate(parts):
                part = (block, text, start + span[0], start + span[1]) if span else (block, text, None, None)
                # the caption belongs to the first part, and only if both fit into one chunk
                with_caption = caption is not None and number == 0 and \
                    len(caption[1]) + 1 + len(text) <= config.max_chars
                if caption is not None and number == 0 and not with_caption:
                    emit([caption])
                group = ([caption] if with_caption else []) + [part]
                emit(group, "\n".join(g[1] for g in group))
            if caption is not None and not parts:
                emit([caption])
            continue
        spans = [(0, len(block.text))] if len(block.text) <= config.max_chars else \
            _split_spans(block.text, config.max_chars)
        for a, b in spans:
            piece = block.text[a:b]
            size = sum(len(p[1]) + 1 for p in pending)
            if pending and size + len(piece) > config.target_chars:
                flush()
            pending.append((block, piece, start + a, start + b))
            if len(spans) > 1:   # parts of one long block are chunks of their own
                flush()
    flush()
    return chunks
