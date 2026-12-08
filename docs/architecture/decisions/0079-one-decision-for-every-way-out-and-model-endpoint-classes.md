# ADR-079: One Decision for Every Way Out, Bound to What Leaves, and Classes of Model Endpoints

Status: Accepted

Decision context: Architecture and code audit II after C2.3 ([report](../../audits/architecture-audit-after-c2-3.md),
findings B-01, B-06, B-07, B-08, B-14, B-16, B-22) and the owner's architecture approval of the correction plan
on 28 November 2026 (decisions E1–E4, binding additions 1–3). Correction step K1 of
[docs/audits/korrekturplan-vor-c2-4.md](../../audits/korrekturplan-vor-c2-4.md). Accepted by the owner on 28 November 2026 with the
implementation conditions in section 9. Historical note: at acceptance on 28 November 2026 the decision was not yet
built; it was implemented in correction step K1, merged on 30 November 2026 (PR #190, merge commit `3d3cc43`).

Historical relationship: Amends [ADR-071](0071-workspace-protection-levels-and-one-authorization.md) (one
authorization for every way out) and [ADR-039](0039-controlled-external-ai-processing.md) (external AI processing). The
protection levels, their fail-closed reading and "only stricter" stay as ADR-071 decided. Replaced are: the
signature `authorize(ctx, authority, way, originals)`, in which the caller supplies the originals; the exemption of
endpoints in `OI_TRUSTED_MODEL_ENDPOINTS`; and the caller's own statement whether a model run was external.
[ADR-075](0075-connector-catalogue-and-outbound-search-queries.md) (connector requests, `rein_lokal`) stays planned
for R1 and uses the decision defined here.

## Context

ADR-071 says that one place decides every way out. The audit found that this holds for the article and collection
export, sharing and research releases, but not for 12 of 18 ways (audit, appendix D): the case package, the compare
pages, the copy of an original, the FtM export, the coverage page, the order file, previews and working copies,
the frozen report export, and model calls to listed endpoints. Where `authorize` is called, the caller hands it the
originals to check; `analyze-original` hands it one copy and no blocks, so a blocked original can be sent to an
external provider (B-06). An endpoint listed in `OI_TRUSTED_MODEL_ENDPOINTS` is never checked, even for a workspace
at `keine_externe_ki` and even when it is a rented machine behind a tunnel (B-07). Which level excludes what is
written as string literals in three places (B-08).

The cause is the same each time: the caller decides what the decision sees.

## Decision

### 1. Three parts with separate responsibilities

| Part | Responsibility | Where | Depends on |
|---|---|---|---|
| **Resolution** (fachliche Auflösung) | Turns a subject (an article version, a collection version, claims, a case, originals) into the facts that matter for protection: the exact content that will leave, the originals it rests on, the shares and bases it uses with their recorded levels, the approval it relies on. | In the module that owns the subject: `knowledge/` for versions, claims and shares; `cases/` for cases; `data/` for plain originals | its own stores and `data/` |
| **Decision** (Schutzentscheidung) | Decides one way for one subject: reads the workspace level, all copies of every original and their stored and current rules, the blocks of every partition it reads, and asks the subject for its facts **at the moment of the decision**. Fail closed. | `data/protection.py` | `data/` only |
| **Enforcement** (technische Durchsetzung) | Moves the content out only as the decision allows: a writer for files, a guard inside every model adapter. | `data/output.py` (files, new and small) and `ai/model.py` (models) | `data/protection.py` |

**No cycle between `data/` and `knowledge/`.** The decision does not import the knowledge layer, neither at module
level nor in a function. It defines a small protocol, a *subject*, that the owning modules implement:

```
class Subject(Protocol):
    kind: str                       # "article_version", "collection_version", "claims", "case", "originals"
    reference: str                  # stable identifier (uid and version number, or SHA-256 list)
    def facts(self, ctx, authority) -> Facts: ...
```

`Facts` is a frozen record defined in `data/protection.py`. Only resolvers create subjects; adapters receive a
subject from a resolver function of the owning module (for example `Articles.output_subject(slug, number)`) and
pass it on unchanged. The decision calls `facts()` itself, so the facts are always read at the moment of the
decision and never supplied by the caller. The knowledge layer depends on `data/`, as today; `data/` depends on
nothing above it. Two resolvers in two packages already exist on day one (knowledge, cases), so the seam is real.

**No overloaded central function.** The decision is one function per question, not one function with many modes:
`decide_output(ctx, authority, subject, way, purpose)` for files and `decide_model_request(ctx, authority, subject,
endpoint, request_sha256)` for model calls. The level table (section 4) and the copy and block rules are small
helpers beside them.

### 2. The decision is bound to what leaves

`Facts` contains the **SHA-256 of the exact content** that will leave: for a file output the manifest of all files
(path and SHA-256 of each) produced by the resolver from the subject; for a model request the SHA-256 of the
request body. It also contains the version identifiers (uid, number, SHA-256 of the version), the SHA-256 of every
original involved, the purpose, and, for a model call, the endpoint as resolved (section 5).

The decision returns a **permit** (Bescheid) that carries all of this. Enforcement accepts only a permit, and only
for exactly that content:

- the file writer computes the SHA-256 of every staged file and refuses to move anything unless they equal the
  permit's manifest;
- the model guard computes the SHA-256 of the request it is about to send and refuses unless it equals the permit's
  `request_sha256`, and it sends only to the endpoint named in the permit.

A caller can therefore not have one subject checked and output another, nor change the content after the check. A
permit is not stored as a permission: it is used once, and the next output or request is decided again.

### 3. Every way out, including internal working outputs

Every way listed in appendix D of the audit goes through the decision: released exports, the case package, compare
pages, the copy of an original, the FtM export, the coverage page, the order file, previews and Markdown working
copies (owner decision E3: a way of its own, kind `interne Arbeitsausgabe`, checked for level and blocks but not
for passing-on rules; by section 11 the local compare view and the personal working copy of an original are
of this kind too), the frozen report export and the frozen model commands (owner decision E4: connected to the
new decision, nothing else changed). Sharing and research releases keep their own checks and are listed in the same
table of ways, so the list of ways stays in one place. Connector requests are listed as "not decided yet, R1".

A test lists every caller of the decision and every module that writes outside the store or opens a network
connection; a new one fails the test until it is added to the table of ways.

### 4. One table of levels

`data/protection.py` holds the only table that says, per level, which ways are allowed and how the levels are
ordered. Import, decision and article proposals ask this table. A level that is not in the table allows nothing.
An unknown, missing or unreadable level, of the workspace or of anything inherited, allows no way out.

### 5. Classes of model endpoints

The class is derived by the decision from the configuration and the connection, never stated by the caller:

| Class | Meaning | `standard` | `keine_externe_ki` | unknown level |
|---|---|---|---|---|
| **extern** | any endpoint that is neither local nor administratively trusted | only with the operator's opt-in for the run and `EXTERNAL_PROCESS` of every original involved | refused | refused |
| **administratively trusted** (administrativ vertrauenswürdig) | a remote endpoint the operator declares to be own infrastructure (today `OI_TRUSTED_MODEL_ENDPOINTS`, e.g. a rented GPU behind an SSH tunnel) | allowed without a per-run opt-in; `EXTERNAL_PROCESS` of every original involved **is required** (owner decision E2) | **refused** | refused |
| **local** | the model runs on this machine, under the conditions below | allowed | allowed | refused |

An entry in `OI_TRUSTED_MODEL_ENDPOINTS` never makes an endpoint local and never lifts a level. The class, the
resolved address and the configuration are recorded with every model run.

**Technical conditions for "local"** (all required): the connection goes to a loopback address (`127.0.0.0/8`,
`::1`) or a Unix socket, checked on the resolved address, not on a name; no proxy is used for it (proxy variables are
ignored for model connections) and redirects are not followed; the endpoint is registered for the workspace as a
local model runtime (runtime, model, model file digest where the runtime reports one), with who registered it and
when. Where the platform allows it, the process serving the port is compared with the registered runtime; this is a
plausibility check, not proof.

**What cannot be checked.** A loopback address and the operator's registration are no guarantee of local
processing. A port on loopback can be forwarded to a remote machine (SSH tunnel, `socat`, a local proxy); the model
runtime itself can pass requests on (cloud models, remote back ends); another process or user of the same machine can
serve the port; and no check sees which connections the serving process opens in turn.

**Required operational safeguards for protected processing.** A workspace at `keine_externe_ki` may use a model only
when the operator keeps these safeguards, and the documentation for operators states them as binding:

1. the model runtime has no network access while it serves requests (application firewall on macOS, own network
   namespace on Linux); downloading a model is a separate, deliberate step;
2. the runtime offers no cloud or remote models, and the registered model file is local with a recorded digest;
3. no tunnel, proxy or port forwarding ends on the registered port;
4. the machine is used by the operator alone (separation of users and tenants is step E).

The system records the registration and the technical checks with every run; it cannot record whether the
safeguards were kept. A stricter level that also enforces network isolation technically (`netzisoliert`, ADR-071
"not covered yet") stays with steps E and R.

### 6. Two moments of decision, and their limits

The decision is asked at the start (preflight) and again at the last moment before content leaves: for files right
before the staged content is moved into the target, for models right before every single request. A refusal at the
last moment leaves nothing in the target.

**Limits, stated and not promised away.** Once content has been moved into a target directory or a request has been
sent, the system cannot take it back. A block, revocation or stricter level that takes effect after the last
decision applies to the next output or request only; an output already written is then reported as affected, a run
already sending stops before its next request. A request in flight is not cancelled by the system.

### 7. Staging in controlled local storage

Outputs are assembled in a staging directory **inside the store** (`<store>/ausgaben/<uid>/`), never in the target
directory and never in the system temporary directory, so that confidential content is not in an external,
synchronised or publicly reachable directory before the last decision.

- **Same file system:** after the last decision the staged directory is renamed into place in one step.
- **Different file system:** after the last decision the content is copied into a hidden directory next to the
  target, synchronised to disk, then renamed into place. Content reaches the target file system only after the last
  decision; an interruption during the copy leaves an incomplete hidden directory, which is reported and removed by
  the next output (below).
- **Symbolic links:** the target is resolved once; a target that is or lies under a symbolic link component chosen
  after resolution, that lies inside the store, or that already exists is refused. Files are created exclusively
  and without following links.
- **Parallel outputs:** each output has its own staging directory and holds an exclusive lock on it while it runs;
  two outputs to the same target are serialised by a lock on the resolved target path; the second one finds the
  target existing and is refused.
- **Interrupted processes and clean-up:** a staging directory whose lock can be taken without waiting belongs to a
  process that has ended and is removed; one whose lock is held belongs to a running output and is left alone.
  Clean-up never touches a running output.
- **Synchronised targets:** if the target lies in a directory that the system recognises as synchronised (iCloud
  Drive, Dropbox, OneDrive, Google Drive), an output from a workspace at `keine_externe_ki` is refused. The
  recognition is heuristic; it does not replace the operator's choice of target.

### 8. Responsibility boundaries

| Area | Responsibility of the system | Responsibility of the operator |
|---|---|---|
| Store directory (originals, databases, text versions, staging) | protection levels, blocks, deletion, decisions | the store is not inside a synchronised or backed-up folder unless intended; disk encryption |
| Target directories of outputs | the decision and the permit up to the moment of the move | everything after the move: copies, synchronisation, sharing, deletion |
| Model endpoints | class, technical checks, decision before every request, record | operational safeguards (section 5) |
| Terminal output (`--json`, lists) | prints only what the command shows; no decision | where the output goes (redirection, logs, screen sharing) |
| Browser of the Redaktion | `Cache-Control: no-store`, CSP, no scripts; downloads are ways out and decided | what the browser keeps (downloads, history, extensions) |
| Chrome for PDF printing | profile, disk cache, crash data and temporary files in the store's staging, removed with it; requests of the page to the network pointed at a local port the printing process holds without listening; background networking off | – (examined on Linux with one Chrome version, section 12 and Anhang D; a browser setting, no enforced isolation; macOS: the acceptance on the owner's machine) |
| Docling and other document libraries | run offline on content from the store; Docling since K3a F6 (8 December 2026) in a child process: its temporary files in a staging of the store, removed with it, never in the system's temporary directory; macOS: profile refuses network and writing outside the staging; Linux: seccomp refuses only new processes | – (examined for PDF in K0 and for DOCX, XLSX, PPTX in K1 on Linux: no connection, no file with content outside, as behaviour of the program code, checked in the calling process; enforced isolation only on macOS; other libraries and formats not examined) |
| Operating system temporary directory | not used for content | – |
| Logs | stderr only, no content beyond messages | where stderr goes |
| Synchronisation and backup services | refuse synchronised targets for `keine_externe_ki` (heuristic) | which folders are synchronised; backups (step D) |

### 9. Implementation conditions for K1 (owner, 28 November 2026)

1. **No smuggled subjects, facts or permits.** A protocol and a frozen record do not by themselves keep a regular
   caller from handing in an arbitrary subject, incomplete facts or a self-made permit. The implementation must
   make these unavailable to regular callers: subjects are created only by the resolver functions of the owning
   modules, facts are requested only by the decision, and a permit is accepted by enforcement only if this
   decision issued it in this process for this operation (for example through a registry of issued permits held
   by the decision, not through fields a caller can fill). Tests try each of the three and must be refused.
2. **Trust boundary.** The resolvers are part of the trusted implementation. The architecture protects against
   programming errors of callers, not against arbitrary foreign Python code in the same process, which can
   replace any function. This limit is part of the documentation.
3. **Binding of a permit.** Beyond content, version, sources, purpose and endpoint (section 2), a permit is bound
   to the workspace, the authority, the way, the resolved target and the one operation it was issued for. It is
   not accepted for another target or another operation, and not twice.
4. **Races between the last check and the output.** The implementation considers what can change between the
   last decision and the actual output and does not weaken existing lock guarantees: the target path and symbolic
   links (checked again at the move, on the opened directory where the platform allows it), the staged files
   (hashed after they are closed, moved as the files that were hashed), the resolved model endpoint and the
   connection actually used (the address the socket is connected to is compared with the permit before the
   request body is written).
5. **User interface.** A later interface distinguishes an administratively registered local model from
   technically proven network isolation, and never shows the first as the second.
6. **Chrome and Docling.** K1 examines both for outbound connections and temporary files. A property that was not
   examined is not presented as a guaranteed security property, neither in documentation nor in the interface.

### 10. Precision for local model endpoints (owner, 29 November 2026)

Proposed as a binding precision of section 5 in the second code review of checkpoint 1 of K1, recommended for
acceptance in the third, and **accepted by the owner in the fourth** (29 November 2026). The decision
(`data/protection.py`) follows it; the guard that calls it is built in checkpoint 3.

1. **The class "local" is no technical proof.** It says that an endpoint is registered for the workspace and
   that the connection is addressed to this machine. The guard of the adapter hands the decision one result for
   each check (connected address, process at the port, model identity); the decision never fills one in. A
   missing result refuses.
2. **`keine_externe_ki`: the process check must have passed.** The process that actually holds the connected
   port must be established as the registered runtime. A process check that cannot be made (no tool, no
   permission, a time-out) refuses the request.
3. **`standard`:** a process check that cannot be made may be allowed; the permit and the record of the run say
   "not verified" and name the check. It is never recorded as passed.
4. **Model identity is a question of its own.** A checksum that the runtime does not report, or that is not
   registered, is "not checked" and does not by itself refuse, at either level. An established contradiction
   between the model the runtime reports and the registration always refuses.
5. **No false assurance.** Even with every check passed, the result says only that the registered process
   answers at a local address with the registered model. It does not say that this process sends nothing on.
   Technical enforcement of network isolation stays outside K1 (section 5, operational safeguards; E and R).

### 11. Precisions for file outputs (owner, review of checkpoint 2 of K1, 29 November 2026)

Binding decisions of the owner on the ways of section 3. They replace what sections 3 and 7 and the
implementation order said differently.

1. **Two kinds of output, never one for the other.** An *output to third parties* is decided with the rules
   for passing on (every stored copy's rules, no internal upload without a public origin, the rule for full
   texts). An *internal working output* is the operator's own working material, decided for the workspace's
   level and its blocks, and marked as not for passing on. Which of the two a command produces is fixed by the
   command (or an explicit option of it). A refused output to third parties is never written as an internal
   working output instead.
2. **The local compare view stays** (`compare`, `case compare`): an internal working output that shows the
   stored texts in full, also of internal uploads without a public origin. Its pages and its result file say
   what it is. What is handed on is a package.
3. **A copy of an original is a full text**, and is named so to the decision. Two operations: a personal
   working copy (internal working output, the default of `originals export`) and a copy to hand on
   (`--for-third-parties`, output to third parties with the rule for full texts).
4. **Rule for full texts when passing on.** A ban of the source or of any stored copy on passing an original
   on in full always refuses; no permission lifts it, and no reason someone types. An original of a source
   that is not official goes out in full only with a permission the operator recorded for exactly this
   original. Every original that goes out in full is in `Facts.full_text`, also one that goes out on such a
   permission; the permission is in `Facts.full_text_permitted`, is checked as one (it belongs to a full text
   of the output, is one line, is not empty) and is recorded in the permit as *recorded by the operator*.
   The system does not verify that the permission was given.
5. **Nothing is overwritten;** `--replace` is gone, and K1 adds no function to renew an output.
6. **A subject is bound to what the output was made from.** A subject is made before the content. The code
   that makes the content tells it what the content holds (a case: the originals, those in full, the
   permissions; an article version: what was shown, the evidence state of every cited claim, the approval).
   At the decision the facts name what the content was made from *and* what the subject is now; a case whose
   members changed in between, a claim whose evidence changed, an approval given anew: nothing leaves, and the
   output is made again.
7. **Taking an output back is the writer's.** Where an output has a record of its own in a database (released
   exports, packages), the record is written in one transaction around the decision and the move. If the
   record is not committed, the writer takes the output back: only the very file or folder it placed, never
   anything else that stands at its name, and never silently; if it cannot, the error says where the output
   lies. **The limit:** the move and the commit are two steps, not one transaction. A process that is killed
   between them leaves the output in its target without a record. The system does not promise otherwise; the
   exports and releases it lists are those that were recorded.
8. **Files handed in from outside** (Markdown reports of a package, the result file of an earlier package)
   are no way around the checks. A report is refused if it lies inside the store, says of itself that it is an
   internal working copy of an article, cites claims or shares, or repeats wording that is hidden in the
   workspace or shared by another one; of an earlier result file only the page names are taken, in their form.
   **The limit:** what a person wrote in their own words about protected content is not recognized; the
   operator who hands a report in answers for its text.

### 12. Precisions from the review of checkpoint 2 and for the model adapters (owner, 29 November 2026)

1. **Reports of a package need the operator's express confirmation** of their origin and of the permission
   to pass them on; it is recorded in the release note. The check of a report runs again right before the
   decision. It recognizes a report's own statement, marks on claims and shares, and wording that is hidden in
   the workspace or shared with it. It does not recognize content of a workspace that shared nothing, a
   paraphrase, a translation or a summary; no semantic recognition is built.
2. **Not finding a placed output is no proof that nothing went out.** If an output that was placed, or its
   folder, is not found at its place when it should be taken back, its whereabouts are reported as unknown,
   with the place it was put in; nothing is removed.
3. **The guard.** Every request to a model is sent by one function of the adapter, which for every single
   request (also a repeated one) resolves the host, connects directly to a resolved address (no proxy of the
   environment, no redirect followed), makes the checks of a local endpoint, has the request decided for
   exactly its bytes and endpoint, compares the connected address with the permit, uses the permit once and
   then writes the body to that socket. An adapter without a guard sends nothing. A refusal carries the reason
   of the decision, never the body of a request or a key.
4. **Permit and proof of a run are two things.** The permit allows one request once and is gone. The proof of
   a run is a file in the workspace, written once by the decision module from permits it issued and saw used
   in that process, for that workspace and authority; it holds digests and decisions, no text. It is read only
   in the workspace it was written for, under the run it was written for. **Every request the guard was
   permitted to send is in it,** entered before the first byte is written: answered, or of unknown
   transmission if no answer came. That no answer came is no proof that nothing was sent.
5. **Way 15.** Proposals of a model, and a run that names originals, are stored in the knowledge layer only
   with the proof of the run and the answer the proposals were read from: a proof of this workspace, not
   used by a stored run before, not that of a stand-in for the adapter; an answer that an answered request of
   that run received; **each proposal a proposal object of that answer, whole** (the same wording, kind,
   rendering and evidence: original, quote, direction, pointer; strings that stand somewhere in the answer on
   their own cover nothing, and one object of the answer covers one proposal); originals that are among
   those the requests were decided for. **A proof is used once, structurally:** storing a run on it creates a
   marker file next to the proof exclusively; of any number of callers one creates it. The mark is set as the
   last step inside the storing transaction, when only the commit is left, and it is **never taken back**: an
   error before that step rolls back for certain and sets no mark; from that step on the outcome is "stored"
   or not certain (an error at or after the commit, the end of the process), and in both the proof stays
   used. A proof can so be used up without a stored result (the model run has to be made again), never twice. Whether the run was external is taken from the proof. That a run
   names no original is no exception. Only a run without proposals and without inputs is a bare record.
6. **The process at the port** passes only if exactly one process listens for the connected address at the
   port and its full name is exactly the registered one. Several that could answer, a name that is only
   similar or cut off, or one at another address: refused. Nothing established: not checked, never passed.
   The check is made before the request and, where it passed, **once more after the answer**: if it is no
   longer the same single process, the answer is not used and the proof says "not verified". The decision
   reads the registration again and refuses if it is no longer the one the checks were made against.
   **What this is and is not:** the listeners at the port are looked at twice; which process accepted this
   very connection is not established, and a change between the two looks that is undone again is not seen.
   A request that is out is not called back.
7. **Nothing an endpoint says in an error leaves the adapter.** An error names its kind and the HTTP status.
   The endpoint's text is read inside the adapter for the name of a parameter it does not take, and nowhere
   else.
8. **A stand-in for the adapter** (tests) is decided like the adapter, but the guard controls neither its
   connection nor its bytes. No option, variable or configuration selects it; it is never asked as a local
   endpoint; the proof of its run is marked synthetic and lets no result into the knowledge layer.
9. **No enforced isolation.** Section 5 stands: "local" is a registration plus checks of address, process and
   model. Nothing here enforces that a runtime has no network; the documentation and every record say so.
10. **No result without the proof of its run.** If the proof cannot be recorded, the command fails: an
   analysis keeps nothing of that run as a result and leaves its excerpts open, a report is neither written nor
   exported. It says how many requests went out (answered, and without a known outcome): they may have
   reached the endpoint. This holds for a refusal of the decision module and for every error of the file
   system alike. **A proof stands at its place only whole:** it is written and synchronized under another
   name of its own for that attempt and then linked to its name, which fails if the name exists; whatever fails
   on the way, nothing stands at the place of the proof, and nothing that stands there is overwritten. A file
   system that cannot link is refused (owner, acceptance of checkpoint 3): there is no fallback.
11. **One class of the endpoint.** Every command takes the class from the decision's own derivation
   (`endpoint_class`): for the check before a run, for what is collected, for the record and for what the
   operator is told. Plain HTTP is accepted for a listed endpoint and for a literal loopback address (the
   connection ends on this machine); whether a loopback endpoint is local is still decided by its
   registration alone.
12. **What a run has not proved is provisional** (owner, review of `aed2ea9`). While an analysis runs, its
   file holds at the top level what earlier runs proved, and what this run brings only under `provisional`,
   marked as not proven, from its first save on. With the proof the state of the run becomes the analysis.
   Without it (the proof fails, or the process ends before it) nothing of the run is kept: not its excerpts,
   not its findings, not its assessments of findings of earlier runs. A continuation drops `provisional`,
   notes that a run ended without proof, and asks again. How many requests of a run that ended this way
   reached the endpoint is recorded as **unknown**, never counted from what the run had saved.
13. **The earlier interfaces are removed** (owner, acceptance of checkpoint 3): `authorize`, `Way` and the
   wrapper `GuardedModel` no longer exist. A kind of output or endpoint the decision does not know (an upload,
   a publication, sending content over the network) is refused by it: no level is a permission for it.
14. **Chrome for the PDF of a report** works in a scratch directory of the staging: profile, disk cache, crash
   data, its own configuration and its temporary files (reached through a short link, because Chrome puts a
   socket there whose path must be short). Only a link the call made itself is removed, and only while it
   still points where the call pointed it. What a page names on the network is not fetched: its requests are
   pointed at a port of the loopback address that the call binds and never listens on while Chrome runs (a
   connection is refused, and no other process can listen there meanwhile; a fixed port would be closed only
   by assumption). **What this gives:** the requests Chrome makes for the page end at this machine, if Chrome
   honours the setting. **What it does not give:** an enforced isolation. Chrome, a later version of it, or
   the system can use the network in other ways, and nothing here prevents that. Examined, not enforced: see
   Anhang D for what was observed and on what.
15. **A proof is kept or there is none; a used permit stands in one proof** (final review of `3cbdc84`).
   After the proof is linked to its name, its directory and the one above are synchronized. **Until then it
   is no proof for any reader:** the unfinished file it was written as stays beside it that long, and a
   proof that has one is not read. If the synchronization fails, the entry is taken back and the run has no
   proof. If even that fails, or the process ends in between, the file stays with its unfinished companion
   and is no proof, now or later, and the permits of its requests stay used: where it is not certain what
   became of a proof, nothing is recorded a second time. A reader opens the file once and asks the open
   file itself: the unfinished file is a second name of the same file, so a confirmed proof is a file with
   one name; the directory is listed as well, and a directory that cannot be listed gives no proof. Taking
   an entry back counts only when that removal is synchronized too; otherwise the permits stay used. Only a
   file the call created itself is ever removed. The removal of the unfinished file, which confirms the
   proof, is synchronized as well, and the proof is then read as every reader reads it: only then is the
   run recorded. If that last synchronization fails, the run is not recorded (owner, last condition before
   the merge of K1). **A remaining gap, accepted for development operation** (owner, 30 November 2026): if
   in that case the proof can be neither removed nor marked as unconfirmed, the run is refused and its
   requests are not recorded again, but the file may still read as a proof; the refusal says exactly that.
   Its content is true and it is used at most once. Handling this is bound to step D (backup, restore and
   consistency concept). `record_run` takes the used
   permits out of the register one by one under its lock before anything is written, so a permit gets into
   the proof of one run only, also with two calls at once, and gives them back if the call fails. The mark
   of a used proof is synchronized with its directory before the commit that relies on it.

## Consequences

- Ways that were open become decided: a workspace without a level no longer produces case packages, compare pages,
  copies, working copies or FtM files until the operator sets a level. This is the fail-closed default ADR-071
  intended.
- Users of a rented GPU lose model processing for `keine_externe_ki` workspaces; for `standard` they need
  `EXTERNAL_PROCESS` from every original.
- The CLI contract changes where commands are refused; each change is listed in the pull request of K1.
- The frozen model commands are changed only to use the decision and the guarded adapter.
- C2.4 builds its model calls on the guarded adapter; it cannot send without a permit.

## Non-Decisions

- Network access of connectors (R1, ADR-075) and the level `rein_lokal`.
- A technically enforced `netzisoliert` level, users, roles and tenants (E). **Binding network isolation
  stays an open architecture requirement** (owner, final review of K1): for model runtimes registered as
  local, for Chrome printing a report, and for document libraries, K1 checks, directs and records, but
  enforces no isolation. Until a decision on it, no document and no record may say otherwise. **It must be
  implemented and accepted before productive use with confidential documents** (owner, 29 November 2026).
  A second documented limit: if the process that prints a report is killed, Chrome goes on running, and the
  port its page requests are pointed at is no longer held.
- A shared writer module for all export manifests (K7, step F); this ADR only defines staging, permit and move.

## Amendment K2 (accepted by the owner on 30 November 2026)

Decided with correction step K2 (implementation order #192, version 4 with supplement A; amendments E-1 and E-3).
It changes how proofs of model runs and outputs meet deletions. The decision of sections 1 to 15 stands.

**E-1: proof of a model run.**
1. A proof consists of a **core** (`<run>.json`) and a **text file** (`<run>.texte.json`). The core has a fixed
   schema: every field is a constant, a value from a closed set, a hexadecimal identifier or digest of fixed
   length, a number, a truth value or `null`. Free text cannot enter it; `record_run` and `read_run` check the
   schema. Every field that can technically hold free text (purpose, permissions for full texts, operator, subject
   reference, endpoint address, check details, local verification, `after`) stands in the core only as a
   **commitment** `SHA-256(random ‖ text)` with 32 random bytes per field; text and random value stand in the text
   file. After an erasure the random value is gone: the commitment can neither be opened nor confirmed by guessing.
2. `read_run` accepts a field without text only if the erasure ledger of the knowledge layer confirms it: a
   **chain** of completed erasure orders of this run (each naming its predecessor), whose last order names the
   present text file, and one of which names the field (ADR-080, amendment E-2). `data/` defines the ledger as a
   protocol and imports nothing from `knowledge/`; without a ledger such a field is no proof.
3. `read_run` and `use_run` run only while **the calling thread** holds the deletion lock of **this store**
   (shared, or exclusive within a deletion). They never take it themselves. The proof of holding is a holding object
   created per acquisition and bound to the store's lock file (path, device, inode), process, thread and the opened
   descriptor; it is marked inactive before the lock is released, which also holds for every copied context. A
   child process inherits no proof.
4. The identity of the deletion identifier (ADR-079 amendment E-3) is taken **before the first read** that enters
   a run (in the analysis command before the original is read). `record_run` writes only under the shared deletion
   lock, with no deletion open, the identity unchanged and every original still held; otherwise nothing is written.
5. `propose` holds the shared deletion lock from the first `read_run` to the commit. Its path for failed runs
   writes under the same lock; if a deletion lay in between, it stores a record of constants only (no provider,
   model, configuration, inputs, detail or operator of the caller).

The commit of the core, its confirmation and the residual risk of the multiple failure (section 15, owner's
decision of 30 November 2026) are unchanged; the residual risk stays with step D.

**E-3: outputs and the deletion identifier.**
1. `<store>/deletion_identifier/kennung` holds a **random identifier of 128 bits** (in a folder of its own beside
   the journal `deletions/`; implementation detail fixed at check point 2 of K2). Every deletion writes a new one before its
   first deleting step (journal entry first, then a new file, `fsync`, `os.replace`, `fsync` of the directory). An
   operation keeps the identity (identifier, device, inode) read under the shared deletion lock and compares the
   whole identity later. The identifier is never recomputed; the inode is only an additional mark. A missing or
   invalid file stops every operation until a new identifier is written under the exclusive lock
   (`originals verify --repair`, every deletion, every `purge-derived`); every supported restore of a store ends
   with a new identifier.
2. No output starts while a deletion is open. Every output creates its staging (or, for a response, reads the
   identity) **before its first read of content**; its release compares the identity under the shared deletion
   lock and holds the lock through sealing, decision and placing. An output during which any original of the store
   was deleted is refused, also when the deleted original was not part of it (accepted as conservative). The limit
   "a block, a revocation or a stricter level after the last decision applies to the next output" (section 7)
   narrows for deletions to "after the placing".
3. Lock order: own staging lock, then target lock, then deletion lock, then database transactions; whoever holds a
   lock waits only for a lock of higher rank; a deletion touches stagings only without waiting. (K3a F6, 8 December
   2026: a run of Docling takes the store's `.docling.lock` before its own staging lock and holds it only for the
   run; it records its result under the shared deletion lock after both are released. No deletion waits for
   `.docling.lock`.)
4. Removing a staging (precised at check point 2 of K2, accepted by the owner on 1 December 2026): two chains, each
   part followed by `fsync` of its directory. Outside the store: the external hidden directory, then its record
   `<uid>.ziel`. Inside the store: the staging directory, then `<uid>.epoche`. The lock `<uid>.lock` goes last, only
   when both chains are done. A part that cannot be removed or synchronised stops its chain and leaves the later
   part; the record stays while the directory it names may hold content. Every clean-up (the writer after a copy,
   `discard`, `sweep`, a deletion, every later run) uses the same removal, and synchronises the folder also when
   nothing is left to remove. A deletion's step for the staging stays open while either chain is not completely
   and durably done. Active stagings and foreign external directories are never touched by a deletion; orphaned
   internal stagings are removed after the ownership checks of section 7.

**Determinations of check point 3 (1 December 2026).** The determinations D1 to D6 of check point 3 of K2 and their
status are recorded in ADR-080 ("Determinations of check point 3 of K2"). For this ADR: the core of a proof records the
deletion identifier its run took before its first read (`deletion_identifier`, 32 hexadecimal characters, no content),
and `operation` and `permit` are 32 hexadecimal characters as the system makes them (D5 withdrawn); `propose` takes
`since` as a required argument and compares the identifier of the run's proof as well (D6 withdrawn).
