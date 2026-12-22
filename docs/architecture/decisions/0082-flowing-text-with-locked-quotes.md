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
- Not built yet: which paragraph is by the author and which by a model (point 2), the rule for drafts sent to a
  model, pages and export, the editor.
