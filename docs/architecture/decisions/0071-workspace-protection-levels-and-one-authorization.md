# ADR-071: Workspace Protection Levels and One Authorization for Every Way Out

Status: Accepted

Decision context: C1.0c of [docs/c1-plan.md](../../c1-plan.md) (owner decisions of 25 November 2026 on #156, point 4: protection levels effective at import, jobs, temporary files, indexes, migration, export and later publication; missing or unknown protection information never leads to a release; `keine_externe_ki` is no permission for other external transfers). Applies ADR-035/036 (host-controlled access, purpose-bound combination), ADR-039 (external AI processing), ADR-060/062 (workspaces) and ADR-066/067; supersedes nothing.

## Context

Whether content may leave the machine was decided in several places, each on its own: model analysis, the report pipeline and stored model runs each checked the operator's opt-in and the sources' rules, and the export checked the sources. A workspace had no level of its own, so a workspace with confidential material could not exclude external AI as a whole. Two helpers wrote content to the system's temporary folder, outside the workspace: the text extraction wrote a copy of the PDF, and the case recomputation wrote its order file.

## Decision

1. **Protection level in the workspace manifest.**
   - The levels are `standard` and `keine_externe_ki`.
   - The operator sets the level when creating a workspace (`workspace create --protection`, required) or later (`workspace protect`, or the Redaktion's overview).
   - A level can only be made stricter. Every change is recorded with who, when and the level before.
   - A missing level, one this code does not know, or a manifest that cannot be read or does not match its directory, is *unknown*.
   - **The level is never cached.** Every decision reads it from the manifest at that moment. A level made stricter, removed or made unreadable while a command or background job runs applies to its next way out.
   - **Changes are serialized across processes.** An exclusive lock on the workspace's lock file is held while the manifest is changed. The current level is read again inside the lock, so a stricter level set meanwhile is never overwritten and no history entry is lost. The manifest is replaced atomically, so readers see the old or the new state, never a mixture.
   - The public area has the fixed level `standard`, because it holds only trusted public sources.
2. **One place decides every way out** (`data/protection.py`, `authorize(ctx, authority, way, originals)`), before any content moves:
   - **Unknown level:** every way is refused.
   - **Released export:** allowed for a known level and an operator who allows passing sources on. The export's own source checks follow as before.
   - **External model processing:** refused for `keine_externe_ki`, whatever a source permits. For `standard` it needs the operator's opt-in for this run and EXTERNAL_PROCESS from every original involved, under its stored and current rules.
   - **Upload, publication, sending content over the network:** refused at every level. No level is a permission for them; they will need their own (step F).

   The export preflight, stored model runs, `analyze-original` and the report pipeline all ask this one place. They ask it at the last possible moment:
   - **External model requests:** before every single request. The model is wrapped (`GuardedModel`) so that each request first asks `authorize` again; a refusal stops the run and nothing more is sent.
   - **Export:** inside the transaction that records the export, right before the finished folder is moved into place. A refusal records nothing and removes the staging folder.
   - **Preflight:** it asks first. Without a valid level it stops at once with that one obstacle, without the costly verification of evidence.

   There is no second decision logic: every check is a call of `authorize`.
3. **Ways in stay inside.**
   - **Import:** An import records the workspace's level with the original. An explicit external-AI opt-in is refused in a `keine_externe_ki` workspace.
   - **Indexes, text versions and knowledge:** They live in the workspace's own directory and carry its level by location.
   - **Background jobs:** They run with the same context and checks as the request that started them.
   - **Migration:** The manifest with its level is part of the workspace directory and moves with it.
4. **No temporary copies outside the workspace.** `pdftotext` reads the PDF on standard input; its output is byte-identical to reading a file. The case recomputation checks its order from bytes. Neither writes a temporary file any more.

## Consequences

- Workspaces created before this change have no level: nothing is exported from them until the operator sets one. That is the intended fail-closed default; the Redaktion shows it and offers the setting.
- The Redaktion shows the level in its sidebar. Blocking and withdrawing a source (with a ground code, optional deletion with a separate confirmation) is possible in the browser, and an affected export names the article passages it concerns.
- Not covered yet: a stricter `netzisoliert` level, and enforcement against other processes on the same machine. Both belong to tenancy and security (step E).
