# Bench data: test corpus and reference set

Used by `open-intelligence bench` ([docs/modellvergleich.md](../../docs/modellvergleich.md)).

| path | content |
| --- | --- |
| `corpus/bt-cum-8-v1/corpus.json` | the eight Bundestag documents of E7a: SHA-256 of each PDF and text file, byte and character range and SHA-256 of each of the 61 pages |
| `corpus/bt-cum-8-v1/text/*.txt` | text representation `poppler-layout-pages/v1` (`pdftotext 24.02.0 -layout`, pages joined with U+000C, UTF-8). Byte offsets of quotations refer to these files |
| `reference-v1/reference.jsonl` | 62 reference statements from `eval/gold/v2-draft/aussagenkatalog.jsonl`, every quotation resolved to a byte range with surrounding text; status `unreviewed` |
| `reference-v1/LIMITATIONS.md` | why v1 is frozen and what it lacks (bundled statements, gaps, interpretations); corrections go into a new version |
| `reference-v1/reference.json` | counts and the digests of corpus and catalogue the set was built from |

Rebuild and check:

```sh
uv run open-intelligence bench corpus --pdf-dir PDF_DIR
uv run open-intelligence bench build-reference --to NEW_DIR
```

A corpus version is never overwritten; a changed text gets a new directory and id.

Source: Deutscher Bundestag/Bundesrat – DIP, BT-Drs. 20/12988, 20/14011, 20/14669, 21/226,
21/2720, 21/548, 21/7322, 21/915. The documents are official works (§ 5 UrhG). The text
files are machine-made derivations of the unaltered PDFs of release
`e7a-pdf-extraction-41468708703`; the PDFs themselves are not stored in the repository.
