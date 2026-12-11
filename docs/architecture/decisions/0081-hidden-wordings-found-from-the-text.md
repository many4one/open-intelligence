# ADR-081: Hidden Wordings Are Found From the Text, by a Stored Mark

Status: Accepted

Decision context: the named exception at the acceptance of correction step K3a on 11 December 2026
([docs/audits/k3a-zurueckgestellt.md](../../audits/k3a-zurueckgestellt.md)) and issue #204. Accepted by the owner
on 11 December 2026 with four decisions: the mark is stored (schema step 17); export and approval get no second
full reading; an article request no longer reconciles every claim of the workspace as a side effect; the list
of articles and of dossiers shows pages.

Historical relationship: supplements [ADR-080](0080-traceable-erasure-and-content-contract.md) (the mark is
derived data of the content contract and goes with its wording) and leaves
[ADR-079](0079-one-decision-for-every-way-out-and-model-endpoint-classes.md) unchanged (what is hidden is decided
where it was decided before).

## Context

A text of the knowledge layer (an article, a passage, the report of a case package) must not repeat the wording
of a claim or quote that is hidden now. Until this step the answer was found by reading every claim and quote of
the workspace, reconciling each with its originals, and collecting the hidden wordings; the text was searched
afterwards. On a synthetic store of 100,000 claims one such reading took about 520 s, for every article page.
The holdings are expected to reach several hundred thousand documents.

## Decision

1. Every claim text and every quote has a row in the table `wording_marks`: the mark of the first
   `MIN_REUSE_CHARS` normalized characters (64 bit of their SHA-256), or the value for „too short to be
   repeated“. The mark is derived data: it is listed in the content contract, left out of the migration digests,
   and made anew from the texts whenever it is asked for.
2. Triggers of the database keep the table true: writing or changing a text sets its mark to „not computed“,
   emptying or deleting it removes the row. Code that does not know the rule cannot leave a stale mark. The
   transaction that wrote the text computes the mark before it commits.
3. To find hidden wording in a text, the marks of all windows of that length in the normalized text are
   computed; the claims and quotes with one of these marks are the candidates. Only the candidates are
   reconciled, asked for blocks and compared in full, by the unchanged rules. Nothing about whether a wording is
   hidden is ever taken from a mark.
4. The store records the procedure (algorithm, normalization, length, Unicode data). A mark that is not
   computed, or a recorded procedure that differs from the running one, refuses the question
   (`store_unavailable`); it never answers „nothing found“. Opening the workspace for writing, or
   `knowledge migrate`, completes or rebuilds the marks. `knowledge verify` recomputes every mark from its text
   and names each one that is missing, wrong or without a text.

## Consequences

- The cost of the check follows the length of the text, not the size of the holdings.
- The result is the same as before: a wording occurs in a text only if its beginning does. The earlier full
  reading stays in the code as the reference the tests compare with; no page uses it.
- An article request reconciles only the candidate claims. Claims that no text repeats are reconciled where they
  were before (their own pages, the review list, exports).
- Export and approval use the same search, anew at the moment they run; there is no second full reading.
- After the deletion of an original no mark of its wording is left: the erasure empties or rewrites the text,
  and the trigger removes or renews the mark in the same transaction.
- A mark can confirm a guessed beginning of a wording to someone who can read the database file. The wording
  itself is in the same file until it is erased, so nothing new is exposed.
- One schema step (17). A store that is only read refuses a database without complete marks until its workspace
  was opened once for writing.

## Alternatives

- One reading of all hidden wordings per request (K3a, step 3.3): built; still too slow.
- A table of the hidden wordings, updated at every block, share and deletion: fast, but stale as soon as a
  permission changes outside the workspace. Rejected.
- A full-text index over all wordings: finds a wording inside a text only by its words, not by its characters,
  and would weaken the rule (whitespace, case, parts of words). Rejected.
