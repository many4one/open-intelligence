"""The case of the audit finding neue-fehler-2 as it was found (#207, Paket 3 point 1): an article whose manifest is
larger than one megabyte is exported, with SQLite's normal page cache. About a minute: in ``HEAVY``. The quick
form of the same is ``test_large_export_not_locked.py``."""

from __future__ import annotations

from test_export import AUTHORITY, PURPOSE, FoundBy, no_network, review_and_approve, root, rules, setup, \
    store_original  # noqa: F401 (fixtures)


def test_an_article_with_a_manifest_larger_than_one_megabyte_is_exported(setup, tmp_path):
    """The case of the audit, with the normal page cache: 220 verbatim claims with quotes of about 1,900
    characters (the limit is 2,000), cited by one article."""
    s = setup
    k, articles = s["knowledge"], s["articles"]
    words = "Verband Forderung Deckel Kosten Regel Anlage Beitrag Fonds Aufsicht Prüfung Bericht Markt".split()

    def sentence(i):
        text, j = f"Satz {i} der Stellungnahme", 0
        while len(text) < 1900:
            text += " " + words[(i * 7 + j * 5 + j * j) % len(words)] + str((i * 31 + j) % 97)
            j += 1
        return text + "."
    sentences = [sentence(i) for i in range(220)]
    document = store_original(s["ctx"], "\n\n".join(sentences), "lang.txt")
    s["cases"].add("f", document.sha256, role="source", label="Lange Stellungnahme", authority=AUTHORITY,
                   actor="jutta", found_by=FoundBy.of("manual"))
    ids = [k.add_verbatim_claim(sha256=document.sha256, quote=x, actor="jutta")["claim"] for x in sentences]
    articles.create("gross", title="Groß", actor="jutta")
    body = "# Groß\n\n" + "\n\n".join(
        "Der Verband äußert sich dazu " + " ".join(f"[[A{c}]]" for c in ids[i:i + 25])
        + f" Abschnitt {i}. {{: .quellenaussage}}" for i in range(0, len(ids), 25)) + "\n"
    articles.save("gross", body, actor="jutta")
    review_and_approve(s, slug="gross")
    s["exporter"].export("gross", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert (tmp_path / "out" / "manifest.json").stat().st_size > 1_000_000
