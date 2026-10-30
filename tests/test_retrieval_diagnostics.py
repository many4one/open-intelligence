"""The rules of scripts/retrieval_diagnostics.py: structural, no gold ids, same text budget."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("retrieval_diagnostics", ROOT / "scripts/retrieval_diagnostics.py")
diag = importlib.util.module_from_spec(spec)
spec.loader.exec_module(diag)


def test_field_listings_and_near_duplicates_are_recognised_by_structure_only():
    assert diag.is_field_listing("id: 1\ndrucksachetyp: Antwort\nvorgangsbezug[0].titel: Cum-Cum\nText")
    assert not diag.is_field_listing("Die Bundesregierung: Es wurden 205 Mio. Euro zurückgefordert.\nZweiter Satz.")
    a = diag.shingles("Die BaFin hat im November 2021 eine erneute Anfrage zu Cum-Cum-Geschäften versandt und ausgewertet.")
    b = diag.shingles("Die BaFin hat im November 2021 eine erneute Anfrage zu Cum-Cum-Geschäften versandt und ausgewertet, so")
    c = diag.shingles("Fonds und Versicherungen waren nicht Adressaten dieser Umfrage der Aufsicht im Jahr 2021.")
    assert diag.near_duplicate(a, b) and not diag.near_duplicate(a, c)


def test_neighbours_stay_within_the_text_budget_and_read_each_chunk_once():
    data = {"chunks": {c: {"text": "x" * 10, "sha256": "d", "sequence": i} for i, c in enumerate("abcde")},
            "order": {"d": list("abcde")}}
    assert diag.neighbours(["c", "d"], data, 30) == ["b", "c", "d"]
    assert diag.neighbours(["c", "d"], data, 50) == ["b", "c", "d", "e"]
    assert diag.refill(list("abcde"), lambda c, seen: c != "b", 3) == ["a", "c", "d"]
