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
6. **Orders and results in the Redaktion** (approved 25 December 2026, „weiter mit Schritt 4“). A person puts an
   order into a tray, a folder beside the store (`rechercheauftraege/<workspace>/`, `knowledge/lesung_ablage.py`).
   Nothing starts by itself: a session fetches the orders, says how far it is and delivers entries and Lesefassung, which
   are kept only if every entry holds; that answer is recorded like every other output. The tray keeps the **places** of the quotes, never their words. The page
   (`knowledge/lesung_ansicht.py`) reads each quote again in the stored original. An entry whose place, statement or
   party may not be shown now is not shown at all and only counted (hidden wording counts at any length, also from
   documents taken out of the case since); a paragraph of the Lesefassung goes with it. From
   the Lesefassung a person can make a flowing text (ADR-082): its quotes become verbatim claims, checked anew, and stay
   locked; the rest is theirs to change. Beside every quote a button puts it into such a text at a place the person
   chooses (asked for on 26 December 2026): the same claim, the same checks, saved as a new version.
7. **Two buttons that ask a model over its API** (approved 25 December 2026, „weiter mit Schritt 5“;
   `redaktion/asking.py`). The first click only estimates: the page says to whom what would go and what it can cost at
   most, all retries counted. The second click is the consent for this one order and names the limit; the offer is used
   once, and nothing of it comes from the second form.
   - **„Kurz nachfragen“** (`knowledge/lesung_frage.py`): code chooses at most 60 entries of a result by the words of
     the question; only they and the question are sent, each only if every original it rests on may go to this model.
     The answer names the entry numbers of each paragraph (Q1 to Q3, else it is refused whole and not kept); the page
     puts the quotes beside them. It is kept in the tray with the proof of the run, and hidden like the entries it
     rests on. The answer is not recorded as an output of its own: it goes back to the operator only.
   - **„Anderer Stil“** (`flowroles.restyle`, a third role beside writer and checker of ADR-082): the whole text is
     written anew as one proposal. Locked quotes keep their marks, interview quotes their words (S1), and the part on
     what was checked is put back by code. A person adopts it as a new version or rejects it.
   - The key comes from the starter through a pipe, is held in memory and goes to `https://api.anthropic.com/v1` only.

8. **An order for an article** (approved 28 December 2026, „Ja, umbauen“). An order placed on the page of a flowing text
   carries that article to the session: decided first by the rule for a draft that goes to a model
   (`Articles.model_subject`, ADR-082), then handed out and recorded like every other output, for the originals of the article
   too. What must stay goes as marks (ADR-082). The session delivers the whole article anew and names the version it came from; another
   version, a lost mark, a new web address or a quote without an entry is refused. The page shows the new version with the
   additions marked; a person adopts or leaves it as a whole. If the article went on meanwhile, the order waits again.

9. **What the law said before** (addendum of 31 December 2026). A rule may name the earlier wording (`bisher`, a quote of a
   document held as earlier law, ADR-084) or why there is none (`bisher_fehlt`: new, no law before, elsewhere, not found), never
   both. "No law before" needs a quote of the draft or its reasons that says so; neither the program nor the guide concludes it
   from a new paragraph. Results without either stay valid and are shown as not recorded. Earlier law has keys of its own (R1, R2 …),
   is quoted there and nowhere else, and is subject to every rule above: it is decided, recorded, covered and
   hidden like the other documents, and the tray keeps its places only. That a quote is the text the new rule replaced is the
   session's statement; code does not check it.

## Consequences

- **Weaker than an API request:** the program proves what it handed out, for which originals and when. It does not
  prove which model received it, nor that the session read nothing past this way. That is a working rule
  (`docs/agents/lesung.md`), no technical barrier. The record says "possibly transmitted" for that reason.
- The entries and reports lie in a folder of the operator outside the store. A later block or erasure does not
  reach them there; making a report again refuses if a quote may no longer be shown. The same holds for the tray:
  the question and what the session said in its own words stay in the folder until the operator deletes it. The
  pages do not show them while a rule forbids it, and the folder does not move with the store.
- A hidden wording deleted for good with its original can no longer be compared with anything. What was written in the
  case until then (questions, results, an article begun before) may still hold it: it stays covered and goes to no
  session. What is written later is compared with the wordings that are left, so new orders work again.
- A report on notes for which no document could be read holds only their numbers and that nothing is stored. It rests on no
  document, so it is not recorded.
- A document without a stored text version is counted as unreadable; no text is gained during a reading.
- Hidden wording in a text is recognised in its own original only, as everywhere else. What a session puts in
  its own words, or quotes without quotation marks, cannot be recognised as a quote.
- Which version of the law is the last must be known: with an undated version nothing is said of the law; if a later
  one could not be read, both reports say so. A rule quoted together with a new neighbouring sentence can still pass
  as new; the check points it out and the checker decides.
- A short answer rests on a choice of entries by words: what is said in other words is missed, and the page says how
  many of how many entries were sent. Words a rewritten text gives to a person are recognised only as a block
  quote or by a dash, a name and a day; in any other form the page does not point them out. Whether an entry carries a sentence is not checked by code or a person.
- No schema step, no new kind of subject, no change of the protection decision.
