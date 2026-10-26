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

CHUNKER_VERSION = "documents-chunker/v1"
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
    text_start: int          # offsets in the document's extracted text (concatenated blocks)
    text_end: int
    # Original bytes of the block(s) the text comes from, mapped deterministically (HTML/XML/text only).
    # It covers the source blocks; it is not a verified location of this exact text.
    byte_range: tuple[int, int] | None


def digest(value) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def _split_long(text: str, limit: int) -> list[str]:
    """Pieces of at most ``limit`` characters, at sentence boundaries if possible."""
    pieces, current = [], ""
    for sentence in _SENTENCE.split(text):
        while len(sentence) > limit:
            cut = sentence.rfind(" ", 0, limit)
            cut = cut if cut > limit // 2 else limit
            if current:
                pieces.append(current)
                current = ""
            pieces.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        if current and len(current) + 1 + len(sentence) > limit:
            pieces.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        pieces.append(current)
    return [p for p in pieces if p]


def _table_parts(block: Block, config: ChunkConfig) -> list[str]:
    rows = block.rows or ((block.text,),)
    rendered = [" | ".join(r) for r in rows]
    if len(block.text) <= config.max_chars or len(rows) < 2:
        return _split_long(block.text, config.max_chars) if len(block.text) > config.max_chars else [block.text]
    header, parts, current = rendered[0], [], [rendered[0]]
    for line in rendered[1:]:
        if len("\n".join(current)) + 1 + len(line) > config.target_chars and len(current) > 1:
            parts.append("\n".join(current))
            current = [header]
        current.append(line)
    parts.append("\n".join(current))
    return parts


def chunk(blocks: list[Block], *, source_sha256: str, config: ChunkConfig, processing_digest: str) -> list[Chunk]:
    chunks: list[Chunk] = []
    ancestry: list[tuple[int, str]] = []
    pending: list[tuple[Block, str, int, int]] = []   # (block, text, text_start, text_end)
    position = 0

    def emit(parts: list[tuple[Block, str, int, int]], text: str | None = None):
        if not parts:
            return
        body = text if text is not None else "\n".join(p[1] for p in parts)
        headings = tuple(h for _, h in ancestry)
        ranges = [p[0].byte_range for p in parts if p[0].byte_range]
        sequence = len(chunks)
        chunks.append(Chunk(
            digest([source_sha256, processing_digest, sequence, headings, body])[:40], sequence, body, headings,
            tuple(sorted({p[0].page for p in parts if p[0].page is not None})),
            tuple(dict.fromkeys(p[0].kind for p in parts)), parts[0][2], parts[-1][3],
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
            for part in parts:
                group = ([caption] if caption else []) + [(block, part, start, end)]
                emit(group, "\n".join(g[1] for g in group))
            continue
        pieces = [block.text] if len(block.text) <= config.max_chars else _split_long(block.text, config.max_chars)
        for piece in pieces:
            size = sum(len(p[1]) + 1 for p in pending)
            if pending and size + len(piece) > config.target_chars:
                flush()
            pending.append((block, piece, start, end))
            if len(pieces) > 1:   # parts of one long block are chunks of their own
                flush()
    flush()
    return chunks
