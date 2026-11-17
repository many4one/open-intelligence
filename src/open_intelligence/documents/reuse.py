"""Deterministic text-reuse detection: which passages of one text reappear in another.

No language model. Both texts are split into word tokens (Unicode word characters, case-folded;
a word broken at a line end with a hyphen is joined, so ``Leerver-⏎kaufs`` equals
``Leerverkaufs``; punctuation and hyphens between words are ignored, so
``Kapitalertragsteuer-Anrechnungsanspruch`` equals ``Kapitalertragsteuer Anrechnungsanspruch``).
Every token keeps its exact character range in its text.

Matching, in the spirit of local alignment (Smith-Waterman) but linear in practice:

1. **Seeds:** every run of ``seed`` identical tokens that occurs in both texts. Runs that occur
   more than ``max_occurrences`` times in the target are boilerplate and ignored.
2. **Regions:** seeds that follow each other in both texts, with at most ``max_gap`` differing
   tokens in between, are chained into one region. A region therefore tolerates a changed word,
   a dropped word or an inserted word.
3. **Report:** regions with at least ``min_tokens`` tokens on the source side, with their exact
   character ranges in both texts, the number of identical tokens and every difference
   (replaced, inserted, deleted words) from a token alignment of the region.

A match shows that wording is shared. It does not show who copied from whom, why, or that the
shared wording had any effect: those are questions for a person reading both places.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from difflib import SequenceMatcher
import re

VERSION = "text-reuse/v1"
SEED = 6
MIN_TOKENS = 12
MAX_GAP = 4
MAX_OCCURRENCES = 50
_TOKEN = re.compile(r"\w+(?:-[ \t]*\r?\n[ \t]*(?=[a-zäöüß])\w+)*")
_BREAK = re.compile(r"-[ \t]*\r?\n[ \t]*")


@dataclass(frozen=True)
class Token:
    norm: str
    start: int          # character offsets in the text, end exclusive
    end: int


def tokens(text: str) -> list[Token]:
    return [Token(_BREAK.sub("", m.group()).casefold(), m.start(), m.end()) for m in _TOKEN.finditer(text or "")]


@dataclass
class Match:
    source_start: int   # character range in the source text
    source_end: int
    target_start: int   # character range in the target text
    target_end: int
    source_tokens: int
    target_tokens: int
    equal_tokens: int
    differences: list = field(default_factory=list)   # (operation, source words, target words)

    @property
    def share_equal(self) -> float:
        """Identical tokens relative to the longer side of the region."""
        return round(self.equal_tokens / max(self.source_tokens, self.target_tokens), 3)

    def as_dict(self) -> dict:
        return {"source": [self.source_start, self.source_end], "target": [self.target_start, self.target_end],
                "source_tokens": self.source_tokens, "target_tokens": self.target_tokens,
                "equal_tokens": self.equal_tokens, "share_equal": self.share_equal,
                "differences": [list(d) for d in self.differences]}


def _seeds(source: list[Token], target: list[Token], seed: int, max_occurrences: int) -> list[tuple[int, int]]:
    index: dict[tuple, list[int]] = defaultdict(list)
    for j in range(len(target) - seed + 1):
        index[tuple(t.norm for t in target[j:j + seed])].append(j)
    pairs = []
    for i in range(len(source) - seed + 1):
        found = index.get(tuple(t.norm for t in source[i:i + seed]))
        if found and len(found) <= max_occurrences:
            pairs.extend((i, j) for j in found)
    return pairs


def _chain(pairs: list[tuple[int, int]], seed: int, max_gap: int) -> list[list[tuple[int, int]]]:
    """Chains of seeds that advance together in both texts (``max_gap`` tokens of slack)."""
    regions: list[list[tuple[int, int]]] = []
    open_by_end: dict[int, list[int]] = defaultdict(list)     # last source index -> region numbers
    for i, j in sorted(pairs):
        best, best_skew = None, None
        for last_i in range(i - 1, max(-1, i - seed - max_gap - 1), -1):
            for r in open_by_end.get(last_i, ()):
                li, lj = regions[r][-1]
                di, dj = i - li, j - lj
                if 0 < dj <= seed + max_gap and abs(dj - di) <= max_gap:
                    skew = abs(dj - di)
                    if best is None or skew < best_skew:
                        best, best_skew = r, skew
        if best is None:
            regions.append([(i, j)])
            open_by_end[i].append(len(regions) - 1)
        else:
            open_by_end[regions[best][-1][0]].remove(best)
            regions[best].append((i, j))
            open_by_end[i].append(best)
    return regions


CONFIRM = 3          # identical tokens needed after a skipped gap when extending a region


def _extend(a: list[str], b: list[str], i: int, j: int, step: int, max_gap: int) -> tuple[int, int]:
    """Move the boundary (i, j) outwards (step +1: right, -1: left) over identical tokens and over
    gaps of at most ``max_gap`` tokens that are followed by ``CONFIRM`` identical tokens."""
    def same(x, y):
        return 0 <= x < len(a) and 0 <= y < len(b) and a[x] == b[y]
    while True:
        x, y = (i, j) if step > 0 else (i - 1, j - 1)
        if same(x, y):
            i, j = i + step, j + step
            continue
        moved = False
        for gap_a in range(max_gap + 1):
            for gap_b in range(max_gap + 1):
                if gap_a == gap_b == 0:
                    continue
                if all(same(x + step * (gap_a + k), y + step * (gap_b + k)) for k in range(CONFIRM)):
                    i, j = i + step * gap_a, j + step * gap_b
                    moved = True
                    break
            if moved:
                break
        if not moved:
            return i, j


def find(source_text: str, target_text: str, *, seed: int = SEED, min_tokens: int = MIN_TOKENS,
         max_gap: int = MAX_GAP, max_occurrences: int = MAX_OCCURRENCES) -> list[Match]:
    """All passages of ``source_text`` that reappear (exactly or nearly) in ``target_text``,
    in source order. Deterministic for the same input and parameters."""
    source, target = tokens(source_text), tokens(target_text)
    a_all, b_all = [t.norm for t in source], [t.norm for t in target]
    matches, seen = [], set()
    for chain in _chain(_seeds(source, target, seed, max_occurrences), seed, max_gap):
        si, ti = _extend(a_all, b_all, chain[0][0], chain[0][1], -1, max_gap)
        se, te = _extend(a_all, b_all, chain[-1][0] + seed, chain[-1][1] + seed, +1, max_gap)
        if (si, se, ti, te) in seen:
            continue
        seen.add((si, se, ti, te))
        if se - si < min_tokens:
            continue
        a, b = [t.norm for t in source[si:se]], [t.norm for t in target[ti:te]]
        aligner = SequenceMatcher(None, a, b, autojunk=False)
        equal, differences = 0, []
        for op, a0, a1, b0, b1 in aligner.get_opcodes():
            if op == "equal":
                equal += a1 - a0
            else:
                differences.append((op, source_text[source[si + a0].start:source[si + a1 - 1].end] if a1 > a0 else "",
                                    target_text[target[ti + b0].start:target[ti + b1 - 1].end] if b1 > b0 else ""))
        matches.append(Match(source[si].start, source[se - 1].end, target[ti].start, target[te - 1].end,
                             se - si, te - ti, equal, differences))
    return sorted(matches, key=lambda m: (m.source_start, m.target_start))


def byte_offset(text: str, char_index: int) -> int:
    """UTF-8 byte offset of a character offset (for evidence locations)."""
    return len(text[:char_index].encode("utf-8"))
