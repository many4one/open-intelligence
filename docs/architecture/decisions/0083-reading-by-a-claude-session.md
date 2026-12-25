# ADR-083: Reading by a Claude Session, Handed Out and Recorded

Status: Accepted

Decision context: the owner decided on 25 December 2026 that large evaluations run in a Claude session (three
readings, then a checker) and accepted, with „Ja, Schritte 1 bis 3“, that a session may read permitted documents
under the weaker proof named below. Basis: her measurements of 23 to 25 December 2026.

Historical relationship: applies ADR-039, ADR-067, ADR-072 and ADR-079 to a reader that asks for text instead of
being sent it. Changes none of them. Independent of the writer and checker of ADR-082.

## Decision

1. **One way.** What a session reads comes from `knowledge/lesung.py` (commands `redaktion/lesung_cli.py`). Every
   output is decided like a request to an external model (`protection.decide_model_request`): the workspace's
   level, the operator's consent for this call, the permission of every stored copy of every original, blocks. It
   is bound to exactly the bytes given and recorded as a run **before** it is returned, as of *unknown
   transmission*. No record, no output. A deletion or a newly hidden quote since the first read refuses it. A
   search without a hit, the answer of the check and both reports are such outputs too; only the merging of
   entries prints nothing but what it was given.
2. **Left out, not masked by name.** A document that is blocked or may not go to an external model is counted, never
   named. Hidden wording is covered in every text before it is read, searched or checked, wherever it stands in its
   original, and in labels; wording hidden in the public area counts in a workspace too.
3. **Three readings and a checker** return entries (rule, position, step, comparison, gap), not prose. Code checks
   each: the quote stands at its place, a speaker said to be named is named, references hold, the first version of
   a rule is shown by a quote from it that stands in no earlier version, each quote is unique in its document (a
   mark leads to the first place) and begins and ends between words, a rule of the law is quoted from the last version, and no other field holds quotation marks. Whether a demand came before the rule is computed from the dates.
4. **Two reports** for the existing package of a case. The Detailauswertung is made by code from the checked
   entries, by time, by result and by party. The Lesefassung is written by the session and gets its quotes from the
   entries; quotation marks of its own are refused. Code adds to both how many entries a checker read, and what is
   not proved. Both name what was not read and say that agreement shows no cause.
5. **The three checks stay separate:** quotes by code; support read by a checker model, not by a person;
   corroboration not assessed. Both reports say so.

## Consequences

- **Weaker than an API request:** the program proves what it handed out, for which originals and when. It does not
  prove which model received it, nor that the session read nothing past this way. That is a working rule
  (`docs/agents/lesung.md`), no technical barrier. The record says "possibly transmitted" for that reason.
- The entries and reports lie in a folder of the operator outside the store. A later block or erasure does not
  reach them there; making a report again refuses if a quote may no longer be shown.
- A document without a stored text version is counted as unreadable; no text is gained during a reading.
- Hidden wording in a text is recognised in its own original only, as everywhere else. What a session puts in
  its own words, or quotes without quotation marks, cannot be recognised as a quote.
- Which version of the law is the last must be known: with an undated version nothing is said of the law; if a later
  one could not be read, both reports say so. A rule quoted together with a new neighbouring sentence can still pass
  as new; the check points it out and the checker decides.
- No schema step, no new kind of subject, no change of the protection decision.
