# ADR-069: Editorial Interface with Jinja2 and HTMX; Denkgut.eu as a Separate Publication Site

Status: Accepted (merged with #154 on 25.11.2026)

Decision context: Owner request of 25 November 2026 to evaluate Jinja2 + HTMX as the preferred technology for the editorial workplace and to keep Denkgut.eu (Astro, KERN) as an independent public site. Builds on ADR-068 (local Starlette/Jinja2 interface) and on the long-term operating goal in [docs/plan.md](../../plan.md) (steps D–F). Supersedes nothing.

## Context

State after B6 (checked on `main`, 206eaeb):

- `redaktion/` is about 900 lines of Starlette handlers and 15 Jinja2 templates. Every function (reviewing claims, evidence, history findings, writing, passage review, comments, proposals, versions, preview, preflight, export) works with plain forms and full page loads.
- There is **no JavaScript at all**. The Content-Security-Policy is `default-src 'none'` without `script-src`.
- KERN (CSS and Fira Sans) is vendored in `comparison/kern/` and served from `/kern`. Nothing is loaded from a CDN.
- Business logic lives in `knowledge/` (stores, articles, export) and `acquisition/` (source rules). The handlers only parse input, call those stores and render. Authority, scope and CSRF are checked per request (`_stores`, Guard).
- The machine-readable interface today is the command line (`knowledge … --json`) and the versioned export (`open-intelligence/article-export/v1` with manifest). There is no HTTP JSON API.
- Tests: Starlette TestClient (31 tests). The browser acceptance (B7) is manual.

The pain points are interaction, not capability. A review reloads the whole page and loses the scroll position. The document choice is a long list without search. The context panel cannot follow the passage being read.

## Decision

1. **Server-rendered HTML stays the architecture.** Starlette and Jinja2 with KERN remain. HTMX 2.x is added as the only general-purpose script. It turns existing forms and links into partial updates: swap a review card, load the context panel, search documents while typing, page long lists, show progress of a background job by polling. Every page keeps working without JavaScript. HTMX enhances forms and links; it does not replace them.
2. **One handler, two renderings.** A handler checks authority, CSRF and input exactly as now and returns either the full page or, when `HX-Request` is set, the template fragment (a Jinja2 block or macro of the same template). There is no second code path and no business logic in templates or scripts.
3. **Assets are vendored and pinned.** `htmx.min.js` gets a fixed version, a SHA-256 in a lock note and its licence, and is served from `/static` like KERN. Any further component is added the same way. No CDN, no npm build in this repository.
4. **CSP compatibility.** The policy changes only by `script-src 'self'`. It gets no `'unsafe-inline'`, no `'unsafe-eval'`, no nonce and no hash.
   - **Configuration without inline script.** HTMX is configured with `<meta name="htmx-config">`. That is JSON in an attribute, not a script. The settings are:
     - `allowEval: false` and `allowScriptTags: false`;
     - `selfRequestsOnly: true`;
     - `historyCacheSize: 0`, so no page content lands in `localStorage`;
     - `includeIndicatorStyles: false`, so the loading indicator is styled from our own stylesheet and not from an injected `<style>` element. This lets `style-src 'unsafe-inline'` be dropped later.
   - **Forbidden in templates**, because they need `eval` or inline script:
     - `hx-on*` attributes and `onclick`-style handlers;
     - `js:` values in `hx-vals` or `hx-headers`;
     - `hx-vars`;
     - event filters with expressions (`hx-trigger="click[…]"`);
     - `<script>` in pages and in fragments.

     A test scans all templates for these forms. Small behaviour that HTMX cannot express goes into a separate file under `/static`.
   - **Fragments** get the same headers as full pages: CSP, `X-Content-Type-Options: nosniff`, `Cache-Control: no-store` and `Vary: HX-Request`. A cached fragment is therefore never shown as a page, and the other way round. `HX-Redirect`, `HX-Location` and `HX-Push-Url` are only set to relative paths built by the server, never from input.
5. **Masking of user and source content.**
   - Fragments are rendered by the same autoescaped templates as pages. Source text, claim text, comments and Markdown never pass through `|safe`.
   - Rendered article HTML (preview) is produced by the existing renderer, which escapes raw HTML. It is placed in a container with `hx-disable`, as are original texts. HTMX then ignores any `hx-*` attribute that stored or quoted text might contain.
   - Escaped text cannot form attributes. `hx-disable` is the second line of defence in case a renderer ever lets markup through.
   - Tests check that `<script>`, `hx-get` and `onerror` in a stored text appear escaped in both the page and the fragment.
6. **CSRF for HTMX requests.**
   - HTMX requests that come from a `<form>` send its fields, including the hidden `csrf` field that every form already carries. Nothing else is needed.
   - Requests from other elements (`hx-post` on a button, `hx-delete`) send the token in an `X-CSRF-Token` header. The header comes from `hx-headers='{"X-CSRF-Token": "…"}'` on the `<main>` element. That is JSON in an attribute, rendered by the server with autoescape, and inherited by all children.
   - The guard (`redaktion/app.py`) will accept the token from the form field or from that header; today it reads only the form field. It compares it in constant time with the session token, exactly as now. The same-origin check (`Origin`, or `Referer` where `Origin` is missing) applies unchanged to every POST, form or HTMX.
   - GET requests never change state, also as fragments. The token is not put into URLs.
7. **Extra JavaScript components only where a concrete need is shown:**
   - PDF view: pdf.js, with the original from the store, offline (needed in Phase C);
   - text editor: CodeMirror 6 only if the textarea with preview proves insufficient;
   - knowledge graph: Cytoscape.js only as an addition to the list and table views.

   Each component is vendored, pinned, loaded only on its page, and gets its own short entry in this ADR's follow-up, not a new framework.
8. **A machine-readable API is separate from the HTML.** It will be added under `/api/v1/…` when a consumer needs it (background jobs, scripts, later servers). It returns JSON from the same stores and checks, and is versioned independently of the templates. As long as it uses the session cookie, every state-changing API call needs the `X-CSRF-Token` header and passes the same-origin check; other credentials (tokens per user) come with step E. Denkgut does not use this API (point 11). HTML handlers never become the API.
9. **Tenancy.** Fragments and API go through the same per-request context (`_stores`). Users, roles and tenants (step E) remain a layer in front of it. Nothing is cached in the browser or the session beyond the session cookie.
10. **Tests.**
   - Backend: TestClient tests for both renderings of each changed handler, including CSRF, escaping and `hx-disable`.
   - Browser: Playwright (Python) in a separate dependency group against a local server with a scratch store, marked as skipped where no browser is installed. It covers the B7 workflow as a regression test.
11. **Denkgut.eu is a separate project** built with Astro and KERN. It never reads the Redaktion, the stores or originals. Its only input is a versioned, explicitly released **publication export**. It builds on `article-export/v1` and adds structured content and a manifest for a static site generator, defined in step F. Export, release and publication stay separate steps (ADR-068). Node and Astro are needed only in the Denkgut repository.

## Evaluation: can Jinja2 + HTMX cover the planned functions?

Yes, without a large frontend framework. Every planned function is listed with its approach:

| Function | Approach |
| --- | --- |
| Reviewing claims, evidence, history findings | forms with fragment swap |
| Passage review, comments, proposals | forms with fragment swap |
| Versions, diff, restore | server-side diff, fragment |
| Context panel that follows the passage | `hx-get` on the passage |
| Document search, cross-case search, library and topic collections | `hx-trigger="keyup changed delay"`, server-side search, paging |
| Preflight, export, recompute as background jobs | polling or the SSE extension |
| Ordering chapters in dossiers and books | up/down forms first; a small sortable component only if needed |
| PDF view, highlighting the cited passage | pdf.js (component) |
| Local AI proposals (Phase C) | job plus fragment; accept or reject via form |
| Knowledge graph | tables first; Cytoscape.js as an optional view |
| Mobile layout | KERN and CSS, no script needed |

**Not covered:** real-time collaborative editing of the same text (operational transforms or CRDT). It is not planned. Multi-user editing works with version binding (`basis_version`), which already rejects conflicting saves. If live co-editing is ever required, it is a new decision for that one editor component, not for the whole interface.

## Consequences

- No rewrite and no delay. B7 and Phase C proceed. HTMX is introduced in Phase C, page by page, where it removes a real friction (first: the claim page and passage review). The existing forms remain the fallback.
- New dependencies:
  - one vendored script (HTMX, about 50 KB, BSD Zero Clause licence);
  - optional per-page components later;
  - Playwright as a dev-only group.
- The CSP gains only `script-src 'self'`; inline scripts, inline handlers, `eval` and nonces stay excluded, enforced by a template test.
- Rejected alternatives:
  - a React, Vue or Svelte single-page application (second codebase, API-first, build toolchain, duplicated checks);
  - Alpine.js as a general layer (not needed beside HTMX);
  - Astro for the Redaktion (Astro fits static publication, not authenticated editing).

## Addendum of 28 December 2026: one-time exception for the first article

The owner permits one hand-built article to be published on denkgut.eu without being a released export of the Redaktion: "Altersvorsorgedepot 2027" (`/altersvorsorgedepot-2027/`), with its evidence, reuse page, PDF, images and the necessary site pages, such as the legal notice and privacy policy.

1. The exception covers only this article and its later corrected versions. Every further article needs the Redaktion's export or a new decision.
2. The article has not passed the Redaktion's release and checks and is not presented as if it had. In their place stand the documented check of quotes, figures and facts, and the owner's explicit release of each version.
3. Blocks and source restrictions continue to apply. The site reads neither the Redaktion nor the stores or originals. A published version is never overwritten; it can be blocked and replaced by a new one.
4. The condition in ADR-068 that public upload waits for Lobbyregister compliance evidence does not apply to this article.

This exception is not a release for upload. In all other respects ADR-068 and ADR-069 apply unchanged.
