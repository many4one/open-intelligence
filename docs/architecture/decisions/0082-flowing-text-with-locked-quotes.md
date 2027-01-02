# ADR-082: Flowing Text With Locked Quotes and One Release

Status: Accepted

Decision context: the owner tried the Redaktion on a practice store on 22 December 2026 and rejected its
working model (claims made by hand, every passage reviewed one by one). She tried a throwaway click prototype
of a flowing-text editor the same day and accepted the format derived from it with the words „Ja, freigeben“,
including the weaker check named below.

Historical relationship: adds a second kind of text beside the articles of
[ADR-068](0068-knowledge-layer-and-editorial-workplace.md) and, for that kind only, replaces its rule „release
requires every passage reviewed“. Amends [ADR-069](0069-editorial-interface-jinja2-htmx.md): the editor page
ships its own script. Leaves ADR-067, ADR-071, ADR-072, ADR-079, ADR-080 and ADR-081 unchanged.

## Context

The owner writes for readers. She expects an AI to draft a text from the stored sources, a second AI to check
it, and herself to read, change and release it as one text. Reviewing each heading, paragraph and table row
and labelling each as fact, opinion or hypothesis cost her more than writing alone. What must not be lost is
what the machine can prove: that a quoted wording stands in the stored original.

## Decision

1. **A new kind of text, „Fließtext“, beside articles.** Existing articles, their passage review, their
   labels and their tests stay as they are. Nothing is migrated. Whether the old kind is removed later is a
   separate owner decision.
2. **Three kinds of content.** A *document quote* is a locked block: wording, original (SHA-256), text version
   and position; it can be kept or removed, never edited. An *interview quote* is an editable block with a
   name and a date and no link; its source is the author's own conversation. Everything else is *free text*,
   by the author or by a model; each paragraph of a version records which.
3. **Checks the program enforces on every save and again before release and export, without exception:**
   every document quote stands verbatim in the stored text version (`documents/source_text.py`); no quote
   comes from a source that is blocked or withdrawn now; the share rules of each source hold; the text has
   exactly one title; an opinion form (Kommentar, Kolumne, Glosse) carries a visible opinion line; a workspace
   with `keine_externe_ki` and a source that does not permit it are never sent to an external model.
4. **Hints instead of mandatory review.** A checker model reads each sentence beside its quote and reports
   hints (the sentence says more or other than the quote, an assertion without evidence, spelling,
   criticism). A hint is a proposal. Release requires that every open hint has been decided by a person
   (adopt the correction, or leave as it is); the decision is recorded with actor and time.
5. **One release** for the whole text, by a person, for a stated purpose and one version (SHA-256).
6. **The three checks stay separate in what is recorded and shown.** Quote verification: by the machine, per
   quote. Semantic support: *not confirmed per sentence by a person*; recorded as assessed by the named
   checker model, with the hints and their decisions, and covered only by the author's release of the whole
   text. Independent corroboration: unassessed. A released text states this, for example „Zitate wörtlich
   geprüft. Inhalt von der Autorin freigegeben. Erstellt mit KI-Unterstützung.“
7. **Versions.** A model never overwrites: each of its changes is a new version. It changes the author's own
   paragraphs only when asked.
8. **One text, two renderings.** Web: each document quote links its source. Print: no links in the running
   text, footnotes with a short citation, a list of sources at the end.
9. **Writer, checker and research roles go through the existing replaceable model adapter**; provider, model
   and configuration are recorded per run (ADR-068, ADR-079). The research role reports finds, gaps and
   missing sources with a proposal; it never adds a connector itself.
10. **Script in the Redaktion.** The editor page ships one local script file; nothing is loaded from the
    network, and the server never trusts what the script sends: it parses the submitted text into the three
    kinds of content and runs the checks of point 3 itself.

## Consequences

- **Weaker than before, by the owner's decision:** whether a sentence follows from its quote is judged first by
  a model. If the model and the author both miss an error, it is released. A factual assertion dressed as
  opinion is a hint, no longer a refusal.
- **Unchanged:** verbatim proof of every quote, blocks, withdrawals, share rules, protection levels,
  provenance, and the rules for external models.
- A measurement on real documents of how many such errors pass belongs to the acceptance of the checker.
- Open, each an owner decision: the citation style for print, a second checker from another provider,
  fetching from arbitrary addresses and web search, figures from statistics and calculations made from them.

## Implementation: store layer (22.12.2026)

Built without a schema step, as a second reading of articles (`knowledge/flowtext.py`, `knowledge/articles.py`):

- A Fließtext is an article whose versions carry `fliesstext-v1/<form>` in `article_versions.parser`. An article
  never holds both kinds. The form is part of the version; the opinion line is derived from it.
- A document quote is a verbatim claim cited as `[[A<number>]]` alone, resting on exactly one quote. Its place
  is read again at every save, in `problems()` and inside the release. Source marks, shown texts and shares are
  refused in a Fließtext. Blocking, withdrawal and erasure act on it as on every claim and article.
- An interview quote is a block quote that cites nothing and whose last line is `— Name, JJJJ-MM-TT`.
- A hint is a text proposal with an encoded first line (kind, explanation) and an optional replacement. The
  release is refused while any hint or proposal of any version of the article is undecided.
- Fail closed until built: export, preview, collections and every released output refuse a Fließtext.
- Not built yet: which paragraph is by the author and which by a model (point 2), pages and export, the editor,
  the research role (point 9).

## Implementation: the draft to a model (22.12.2026)

Built without a schema step and without a new kind of subject (`data/protection.py`, `knowledge/subjects.py`,
`knowledge/articles.py`, `knowledge/store.py`, `knowledge/flowroles.py`):

- **The rule.** A flowing text that is a draft (the latest version, `draft` or `in_review`) may go to a model
  for writing and checking, together with the wording of its locked quotes. It goes into no output
  (`Facts.model_only`). Every claim the text ever *used* must be usable now, and every original behind those
  claims must permit the request for the class of the endpoint. A claim is used if any version cites or cited
  it, if it was offered to the writer (now, or in an earlier run whose proposals are stored: the inputs of that
  run count), or if the draft, its title, the instruction or the wording of a sent quote repeats its text or one
  of its quotes word for word. The originals counted are those of all evidence of a used claim, active or not.
- **Refused, nothing masked and sent:** an ordinary article; a version that is released, withdrawn or no longer
  the latest; a draft with hidden wording or a stored body that breaks the flow rules; a sent claim that is no
  locked quote now or whose wording is that of a hidden quote; any used claim that is hidden or whose basis does
  not hold; an earlier run that was not stored with its proof by this way; an instruction that repeats hidden
  wording. The decision itself (ADR-079) then asks, unchanged, for the level, the operator's consent for an
  external run and the rules and blocks of every stored copy of every original.
- **An interview quote** goes with the draft, also to an external model (the owner's decision of 22.12.2026),
  under the same rules as the rest of the draft: the level, the operator's consent for an external run, and the
  rules and blocks of the originals behind the claims the text used. It brings no level and no rule of its own.
- **Writer and checker** (`flowroles.write_draft`, `check_draft`) take a model configuration and make one
  request through the guard of the adapter. The writer writes the first draft of a text that holds its title
  only, or one passage; the checker returns hints as one JSON object. An answer that is cut off, cites a claim
  that was not offered, breaks the flow rules or is not the asked form is refused whole. What holds is stored
  as proposals a person decides (`Articles.store_model_result`): the run and its proposals in one transaction,
  with the proof of the run, only while the version is still the draft the requests were decided for. A model
  changes no text and releases nothing.
- **Recorded per run** in `model_runs`: provider, model, whether it was external (from the proof), the
  originals the requests were decided for, the SHA-256 of the role's prompt, and in the configuration the marker
  `flow` (role, article, version and its SHA-256, passage, offered claims, number of proposals, length and
  SHA-256 of the instruction, the proof). No wording, no key, no text of the endpoint. A failed run is recorded
  with a code sentence; a refusal before sending leaves nothing. If the database fails at or after the commit,
  the result says that whether the run and its proposals were stored is not certain (never "not stored"); if
  it cannot be written at all, nothing is stored, no run is recorded and the proof stays unused.
- **Limits.** Not recognised: a paraphrase of a source the text never cited, wording under 20 characters, text
  of a stored original that is no claim or quote, and the lineage of a body copied into a new text. Wording is
  compared as the check for hidden wording compares it (Markdown and composed characters only, Paket 2c), so a
  stored quote is also not recognised when only a part of it is repeated, when an inline HTML tag or a character
  entity (`&#32;`) interrupts it, or when it is split over two list items; such a draft can reach an external
  endpoint although the quote's original forbids it. No rule of a source is stored for an interview
  (no original, no restriction, no block), so nothing here keeps a single interview from an external endpoint:
  the level `keine_externe_ki` of the workspace is the only way to keep one local, and it holds for every text
  of that workspace. The SHA-256 of the instruction is not salted
  and stays in the run after an original was erased, so wording an instruction repeated can still be confirmed
  by guessing it (open: the owner's decision whether to keep the digest). A common
  phrase that equals a stored quote binds the draft to that source. No hint text is sent, so a repeated check
  can repeat a hint. The marker `flow` is a convention of the code, not of the schema. Whether a proposal is
  what the answer held is checked by `flowroles`, not by the store. The commands of
  `scripts/fliesstext.sh` start writer and checker; the page „Anderer Stil“ starts the role `styler` (ADR-083, point 7).
  No run with a real model was made: that needs the owner's go.

## Implementation note: the page of an article (28.12.2026)

The owner rejected a first editor with hint cards and accepted this page with „Ja, umbauen“.

- **Whose words (point 2)** is stored nowhere and asked of nobody: a sentence that first appears in a version a person saved
  is the author's (`knowledge/flowown.py`, `Articles.own_text`). Point 2 speaks of paragraphs; the unit is finer. A sentence of
  a model that a person changed counts as the author's. A sentence is recognised by its punctuation: an unusual
  abbreviation can split one, both parts stay the author's.
- **Word for word (point 7):** before a model or a session gets the text, the author's words, tables, pictures, the list of
  sources and the numbered notes are taken out and stand as marks (`[[E1]]`, `[[Q1]]`). Code puts the stored words back.
  An answer in which a mark is missing, doubled or unknown is refused (S2), as is a new web address (S3). The model reads
  the words behind the marks, so that it can write around them.
  The words stay the author's when a footnote is put beside them or a sentence is written on around them; words shorter
  than three may not be joined to others. A quote or a footnote may be left out; the page says so before the decision.
- **No hint cards on the page.** Hints of a checker (point 4) stay in the store and still have to be decided before a
  release; the page starts no checker.
- **Release (point 5)** by one click, for the version on the page, through `Articles.set_status` with every rule of an
  approval. Export of a flowing text is still refused (until the addendum of 29.12.2026 below).
- **Search title, description and address** are the last part of the text (`## Angaben für Suchmaschinen`), so no schema step.
- **Script (point 10):** `redaktion/editor.py` with `redaktion/skript/fliesstext.js`. Only this page has
  `script-src 'self'; connect-src 'self'` (`EDITOR_CSP`). The script fills the fields of the plain form; `orders.flow_save`
  takes the quotes between the texts from the stored version, and `Articles.save` checks every new or moved one.
- A quote taken from a research result becomes a verbatim claim of its case at once; if the text is never saved, the claim
  stays in the case.
- The printed view (point 8) is a working view with a proposed form of the notes.
- The script has no automated browser test (that would need a new dependency); it is tried by hand.

## Addendum of 29.12.2026: the package for the public site

The owner approved it with „Export bauen“. It replaces "fail closed until built" for one way only: a released flowing text
leaves as a package (`knowledge/flowexport.py`, format in [docs/denkgut-paket.md](../../denkgut-paket.md)). The HTML export,
the preview and collections go on refusing a flowing text.

- **Content, no page.** The public site (another repository) makes page, PDF and preview from it and numbers its own
  editions. The package is no publication and nothing uploads it.
- **One path.** `Packages` is an `Exporter`: same preflight, staging, decision, record and later re-check. The subject of the
  output (`Articles.package_subject`) names every original behind a note, so the decision covers them.
- **Notes.** A note must lead to its line in the list of sources. Quotes come from the research results taken into the
  article and are read again in the stored original. A source without a stored quote goes out marked as such; this is a
  notice, no obstacle. The program does not say that a quote supports the sentence.
- **Blocks.** A blocked or forbidden source, or a hidden quote behind a taken research result, stops the package; one that is
  blocked later makes it „gilt nicht mehr“. A block of another passage of the same document does not, as for articles.
- **Pictures.** An SVG goes out only with elements of a fixed list and nothing that runs or loads; its words are checked
  against hidden wording. The words in other pictures cannot be read; the package says so.
  The release binds each picture by its SHA-256: one exchanged afterwards stops the package until the text is released
  again.
- **Limits.** Sources outside every case are not checked against blocks. No schema step; `paket.json` has a format name with a
  version, and a change of meaning gets a new one.

## Addendum of 30.12.2026: quotes at the notes

The owner approved stage 1 of [the plan](../../plan-zitate-an-fussnoten.md) with „Ja, Stufe 1 bauen“. A quote can hang on a
line of the list of sources as the mark of a verbatim claim: `12. [Name](https://…) [[A340]]`. No schema step.

- **Rule.** Such a quote comes from a document stored under the address of its line, or that a case holds with this address
  (`knowledge/flownotes.py`). Saving, release and package refuse another one. Every rule of a locked quote applies as before.
- **Blocks.** Every document stored under the address of a source, in a case or in none, is now asked for blocks and share
  rules at release and package. This replaces the limit of 29.12.2026 that sources outside every case are not checked. A
  document that is not stored cannot be checked. So is every other web address of the text: of a note, of a link, or on a line of
  the list that is not written as a source.
- **Who hangs them.** A Claude session names quotes; `lesung_cli zitate` finds them word for word, says which are missing and
  why, and stores them only when told, as one new version with unchanged text. The release of the version before does not
  carry over.
- **Writing.** The marks are taken out before a person sees or edits the text and put back when it is saved: by the
  address with its page, then by the number if only the page of the document changed. A line that cannot be assigned any
  more is refused; a source taken out is reported with its quotes. Two lines with the same name and address are told apart by
  their number alone.
- **Not said.** The window beside a note states that the passage stands in the original and that the program does not check
  whether it supports the sentence.
- **Limits.** Text behind elements that open on a click (FAQ pages) is not in the stored text. The addresses are read in one
  pass over the store, about 0.3 s for 100,000 documents.

### Stage 2

The owner approved stage 2 with „Ja, Stufe 2 bauen“ (30.12.2026).

- **A hidden quote hides only itself.** This changes a protection rule, for showing only: the line of a source whose quote is
  blocked is shown with its name and address, never with the wording. The line stays hidden as before if the name or the
  address repeats hidden wording, or if a document under the address or behind the quote is blocked, may not be read now or
  cannot be checked. A blocked text version of the document counts as the document. Everything else asks the
  strict rule as before: a hidden quote stops saving, release, package and requests to a model, comments and proposals on the
  line stay hidden, and a working copy leaves the whole line out.
- **Taking a quote out.** One press saves a new version without the named quotes, together with what was typed. The source
  stays; the version before keeps the quote.
- **Models and sessions.** The list of the sources and the quotes that hang on it alone are not given to a model. No answer may
  change that list (rule W5). The protection decision still covers every quote the text cites.
- **Reading together.** The operations of one page share an open connection (`KnowledgeStore.reading_together`), and hidden
  quotes are asked for in one question. No check is left out, and a connection is not handed on after an error or after writing.
- **Print and comparison.** The printed list keeps its numbers. The comparison of versions says how many quotes came to a source
  or went, and shows no mark.

### Stage 3

The owner approved stage 3 with „Gleich Stufe 3 bauen“ (30.12.2026).

- **One call makes the article** (`lesung_cli artikel`, `knowledge.flowbuild`). A session gives a draft with marks like
  `{frist}` and a file with the sources and the quotes behind the marks. The program looks up every quote as in stage 1, sets
  the numbered notes (one per source and page), the pages and the list of sources, and hangs the quotes on it.
- **All or nothing.** A quote that is not found, stands on several pages or cannot be checked, and a mark without an entry stop
  the article. A mark without a quote is a mere pointer and is named as one. What the text can be refused for without its
  quotes is asked before the first claim is stored.
- **Two days for a paper of the register of lobbyists**, both in the name of the source. The day in the paper is given by the
  session and must stand in the stored text outside hidden places. A day hidden in one stored copy is not taken from another, and
  if a copy may not be read, no day is taken. The program does not check that it is the day of the paper.
  The day it was sent comes from the register entry a case holds; without one, or if entries disagree, none is named.
- **A new version** follows the version named with `--artikel-version`. It is refused if a sentence the author wrote or a quote
  she put in is missing from the draft, or if words of a conversation are new or changed. What is hers is
  read from each version she saved against the one before it, so an undo counts. Her own fields for search engines, also one she
  took out, and the part on what was checked are kept; the notes in that part get the numbers of now. The report names how many
  sentences she struck out come back, which quotes she took off a source hang on it again,
  how many quotes of conversations go, source lines she wrote that go, and fewer quotes.
- **Words of a conversation** (`flowtext.interview_quotes`) now include the paragraph after a line that ends with who speaks and
  a colon. This makes the rule stricter wherever it is asked, also for texts a model rewrites.
- **Hidden wording** in the draft or in a name stops the article at the look, without saying where or what. Before storing,
  everything is looked at once more; if anything changed since the answer, nothing is stored.
- **Origin.** The version is stored as imported, with the tools of the session, so none of its sentences counts as the author's.
- **Limits.** The names of the other sources are the session's words and are not compared with the document. Of a paper whose PDF
  is not stored, the text of the register is read; its notes name no page.

### The licence (31.12.2026)

The owner asked for a licence per article (31.12.2026).

- **A choice of a person**, one of `alle-rechte`, `cc-by-nc`, `cc-by`. The page shows `alle-rechte` as chosen until she
  chooses another (her wish of the same day); a free licence is never assumed. A release for denkgut.eu that names none is refused.
- **Bound by the release**, as the pictures are (`binding`, no schema step). Another licence is a new release of the same version. A
  choice for a draft is an event of its version that leaves the status as it is; the last choice is shown for the next
  version and must be named again with its release, so a way that does not show it cannot release for denkgut.eu.
- **In the package** as `lizenz`, behind `LICENCE_IN_PACKAGE`; on since denkgut.eu reads the field (31.12.2026).
- **What was released or handed out before** stays valid; only a new package asks for a licence.

### Series and topic (31.12.2026)

The owner asked to choose the series and the topic of an article in the Redaktion, and to add topics herself.

- **No part of a version, and no release binds them.** They sort an article in on the public site and say nothing about its use, so
  they can change after a release. The package takes what is chosen when it is made.
- **Beside the store**, in `einordnung`, like the pictures: one small file per article, one per added topic. No schema step. The
  added topics are offered in every workspace of the store; a name that repeats wording hidden in the workspace is refused.
- **A later block or deletion does not reach these files.** While wording is blocked (in the workspace, or everywhere if
  it is public), a name that repeats it is not offered or shown there and stops the package, and a package handed out is named as
  affected. The comparison starts at 20 characters, as for every field. Another workspace does not know that block: it offers the
  name and hands it out, as it would if it were typed by hand. After a deletion nothing is left to compare with, so the name is
  offered and goes out until a person chooses another.
- **One list.** A name that differs only in case, signs, the order of its words or „und“ is refused, and the one there is named. So is
  the name of a form of the public site (Brief, Kompakt, Analyse, Dossier, Sachbuch), which would refuse the package.
- **Not required.** What is missing is a hint of the package, never an obstacle.
- **In the package** as `reihe` and `thema`, behind `FILING_IN_PACKAGE`; on since denkgut.eu reads them (31.12.2026).

### The dossier an article is a part of (31.12.2026)

The owner asked to enter the title, the link and the introduction of a dossier in the Redaktion instead of a file of the public site.

- **Kept once**, in `einordnung/dossiers/<address>.json` beside the store, offered in every workspace like the topics. The article
  keeps only the address and its number. No schema step; no release binds them.
- **The link never changes**, because released parts point to it; so a new dossier is shown once more before it is kept. Title,
  introduction and number can change, and a package takes them as they are when it is made.
- **Only in the series „Dossier“.** Another series sets the choice aside without losing it.
- **Hidden wording** is treated as for a topic, in the title, the introduction and the link (also read as words), with the same limits.
  A link has no umlaut, „ß“, accent, punctuation or hyphen of its own; wording with one of these inside is not recognised in it.
- **Not required.** A missing dossier or a number given twice in the workspace is a hint of the package, never an obstacle.
- **In the package** as `dossier`, behind `DOSSIER_IN_PACKAGE`; on since denkgut.eu reads the field (31.12.2026).

### The reading before a release (31.12.2026)

The owner wants finished articles and no review of single passages. So a Claude session that did not write the text reads every
sentence against its sources; `lesung_cli gegenpruefung` gives it the places and files its verdicts.

- **Information, no lock.** The page says above the release button whether this version was read and what is open. A release never
  depends on it, and there is nothing to decide there. A verdict is semantic support as a model judged it: not confirmed by a person, and
  no statement that a sentence is true.
- **What the session sees** is decided and recorded for the draft as a whole, by the rule for a draft that goes to a model
  (`Articles.model_subject`), then checked for hidden wording of any length. So only a draft can be read, and an article that ever used
  a claim that is hidden now is refused, as for a research order. What stands around a quote is shown without hidden places, or not at all.
- **Kept beside the store**, in `gegenpruefung`, one file per article; no schema step. Per place a mark (HMAC with a salt of the
  file) of its words, the names and addresses of its sources and the claims there with their evidence state, with verdict, reason, proposal,
  who, when and version. Of the same words twice, also what stands beside them. One filing at a time (a lock file in the folder).
  A place with a known mark is unchanged; one that is gone does not count. A file that is not what the program writes counts as no reading.
- **Reasons and proposals** that repeat hidden wording are refused, and covered on the page if the block came later.
- **Limits.** The program cannot know whether another agent than the writer read, or whether it read at all. Wording in a
  reason or a proposal is not reached by a deletion; it is covered on the page only while the program knows of it. The salt lies in the file:
  whoever has the file can still test a guess against a mark, as against the SHA-256 of the version kept there. An unchanged sentence keeps its verdict when the
  sentence beside it changes. The lines of the list of the sources and the locked quotes are no places of their own; other text under that
  heading is. If the quote behind a claim is replaced between the reading and the filing, the version stays the same and the verdict is kept for the new quote.

### Book projects (1.1.2027)

The owner wants to see in one place which texts belong into a book, in which order, and what is still missing. Plan: [plan-buchprojekte.md](../../plan-buchprojekte.md).

- **An outline, no text and no rule of its own.** `knowledge.books.Books` keeps title, subtitle, question and, per chapter, a working title,
  what it is about, what is missing, a number of pages and the `uid` of its article, and of a second one if it has a version for the site. A chapter is a flowing text like any other: written,
  read against its sources, released and handed out on the page of its article. Nothing here releases, locks or hands out anything.
- **How far a chapter is** is worked out whenever the page is opened, from `Articles.approval`, the reading before a release and the packages made. A
  release that cannot be checked now is said as such, never as released. A picture changed after the release is told on the page of the article only.
- **Beside the store**, in `einordnung/buecher/<workspace>`, one file per book; no schema step. Unlike a dossier, a book is seen only in its
  workspace. Every change names the state its page showed and is refused if the book changed meanwhile. Taking a chapter out never deletes an
  article.
- **Hidden wording** is treated as for a dossier, in every typed field, with the same limits (compared from 20 characters; nothing to compare
  with after a deletion). So the file keeps since when the words of the book and of each chapter stand. Words older than a deletion that nobody can
  compare any more go into no order and no new heading until the person says that they were read again.
- **A text for the book only** has a title that begins with „Buch:“; the public site refuses it by that title. Its release still names the purpose
  „Veröffentlichung auf denkgut.eu“. If the mark is missing from a chapter made here, the page warns; it does not stop the release.
- **A chapter made here** holds its heading and its address and names the program as its tool, so its heading does not count as the author's own words.
- **Reading and printing** show all chapters as their articles stand now, drafts too: a working view, no released edition. Handing out a whole
  book: next section.
- **For the book alone, or with a version for the site.** The two are articles of their own; neither follows the other when it changes. An
  article written for the site can also stand in the book as it is.
- **Research** (ADR-083): a button puts an order for the text of a chapter into the tray, made of what was typed for the book and the chapter,
  by the rules of every order for an article. If there is no text, one with only its heading is made first, after the order was checked. The result is a
  new version that the person takes or leaves. One open order per text. A session reads only the case named; it names missing sources
  before it writes.
- **Not a collection** (ADR-078): a collection orders finished, released versions and its export promises a review of every passage, so it takes no
  flowing text.

### Handing out a book (1.1.2027)

The owner wants a printed book made from a book project without anyone typing chapters or sources again, and wants to say how long it may get, for
every page costs money. Format: [denkgut-buch.md](../../denkgut-buch.md).

- **A new folder, no new rule.** `knowledge.bookexport.Editions` belongs to way 1 (exports). Every chapter has to be released and needs a package that holds
  now; a missing one of a text for the book only is made first, as its own button would. An article of the site is named with its version and
  package, not copied. Then the whole goes through the staging and one decision (`subjects.BookSubject`) in which every chapter is asked again, under the locks of
  the release. The release of a chapter keeps its purpose; the button is the person's decision to print these versions.
- **Noted in the file of the book** (`ausgaben`, the last ones), not in the database: no schema step. The page says whether the book still is what was handed out.
- **Sources as in a printed book.** One footnote to a paragraph, at the foot of its page (owner, 1.1.2027: notes at the end of the book, one to nearly every sentence, are too many and
  nobody can read them). It stands where the last note of the paragraph stood and names each source of the paragraph once with all its places, so no
  source and no place is lost. Lost is which sentence a source belongs to, and that one of several notes meant the whole paper; the site keeps both. Every source stands once in full in one list. An address is printed only if the source has no
  fixed number. Names, pages and paragraphs are worked out by rules from the list of sources of the articles; a person can correct each. The paragraph
  an article names wins; if its quote lies in another one, the person is told. Paragraphs the program worked out and pages whose printed number it did not find are listed for the person; a printed number it did find is not. Nobody checked them. Typed words are treated like those of a book: hidden wording covers
  or stops them, and words older than a deletion have to be read again.
- **Length is an estimate** (`booklength`), worked out from the measures of the typesetting and fitted to three typeset chapters. Front matter, footnotes, sources
  and the empty pages of the press count. The longest chapter compared with what it has now gives first; tables, pictures, and two fifths of the running text stay.
- **Shortening is an order** in the tray (ADR-083), one per chapter, by the rules of every order for an article. The result is a proposal. A released text
  for the book gets a draft of the same words first, because only a draft goes to a session; the released version stays.
- **An article of the site is never shortened for the book.** The chapter gets a text of its own, and the article becomes its version for the site.
  The copy names the version it was made of (`Articles.copy`), and everything that depends on the past of a text follows that name: what the author wrote
  herself, every quote the text ever used, the runs of a model, and how old its words are. So a block or a deletion counts for the copy as for the article,
  also one that comes later. An article with results of an earlier order is refused, because blocks on their quotes are enforced through its own orders.
- **Shortening brings nothing new.** The answer to an order to shorten comes back with an empty list of entries, and only if it is shorter, cites nothing
  new, brings no address and no new number in digits, and leaves every unchanged sentence its
  notes; a note that now stands at another sentence of its paragraph is named on the page. Whether the cuts changed the meaning is not checked by the program: the page names every sentence that is
  worded anew, says that nobody compared it with the sources, and shows the old paragraphs.
- **One address, one source**, unless a text gives one file two names: then it holds two papers, and they stay two. If two chapters name one source
  differently, one name is printed and the person is asked to check that it is the same source.
