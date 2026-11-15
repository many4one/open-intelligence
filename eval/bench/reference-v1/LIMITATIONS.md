# reference-v1: frozen, known limitations

`reference.jsonl` is the frozen comparison basis for all bench runs (SHA-256
`2f31110952b718882f9d024502c7ff0a6957be09fe210a20fd624958352ff114`, pinned in
`tests/test_bench.py`). It is not edited. Corrections go into a new version
(`bench build-reference --to eval/bench/reference-v2`), so runs scored against v1 stay
comparable. The reference is used only to score runs afterwards. It is never part of an
analysis prompt.

Status: `unreviewed`. The weaknesses below come from checking 21/7322 line by line against
its text (2026-11-15). The other seven documents have not been checked this way yet.

## Weaknesses of the set as a whole

- **Bundled statements.** One reference statement often combines several facts, for example
  S33: 54 institutes, the 21/16/17 split, 18 insurers and 3 reports of the securities
  supervision. A correct atomic model statement then counts only as `evidence_only`. Scoring
  now also reports `covered_jointly`, but the bundling stays in v1.
- **Incomplete.** The set lists what its authors chose. It is not every essential statement
  of a document, so `missed` measures distance to this choice and `outside_reference` can be
  a correct addition. For 21/7322 the following are missing:
  - what the BaFin asked about persons in office (management, supervisory board, key
    functions) and investigation or criminal proceedings (answer 4c);
  - that the BaFin is bound by confidentiality, shares results with other authorities on
    request and did so with the 2021 survey (answer 6a/b);
  - that the comparison with 2021 is only partly valid because of mergers and market exits
    (this is part of S33's text, but not a statement of its own with its own evidence);
  - the questions of the Kleine Anfrage as context of each answer.
- **Knowledge from other documents.** Some statements carry facts from other documents. For
  example, S33 cites 20/14011 ("54 Kreditinstitute" for 2021). That is right for cross-document
  work, but no model can state it from one document alone.
- **Interpretation added by the authors.** S45 dates the provisions to the survey
  "2025/26". The text says only "Bafin-Abfrage". S44 says the survey covered transactions
  from 2010 on, but the evidence passages listed for S44 do not contain this. It is in answer
  4/4a.
- **Numbers are compared as digit strings.** "4,8" and "48" are the same token, units and
  scale (Mio./Mrd.) are not compared, and month names in dates are not compared.
- **Caveats are flags, not links.** `needs_uncertainty` says that a caveat exists, not which
  sentence it is. Scoring can check only that the model marked *some* uncertainty, not that
  it attached the right caveat (for example "keine fiskalische Bewertung" and "Doppelzählungen"
  for the 4.8 bn euro in S41).
- **Coverage is a proxy.** A model statement with the right passage and the right numbers but
  a wrong claim (a lost negation, a wrong subject) still counts as covered. Only the manual
  rating decides factual correctness.
