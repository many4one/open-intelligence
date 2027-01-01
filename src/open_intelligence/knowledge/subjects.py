"""What an article version, a collection version or a set of claims is for the protection decision (ADR-079,
section 1: resolution).

The decision (``data/protection``) asks a subject for its ``Facts`` at the moment it decides. The subjects are
made here, by the resolver functions the stores offer (``Articles.output_subject``,
``Collections.output_subject``, ``KnowledgeStore.output_subject``); the decision accepts no other object.

What a subject answers is read **now** and **without writing**: a released export asks inside the write
transaction that records it, so nothing here sweeps or records (``KnowledgeStore.rests_on``,
``Articles._hidden(record=False)``, ``Articles.protection``).

**Every basis that is used counts, cited or not:** of every claim a version cites, every original behind its
active evidence of every direction (what supports, contradicts or only gives context) and every Fassung a
Verlauf finding was computed from; of every source mark, the document or the Fassungen it was bound to at
approval. The level is the strictest of the workspace's own and everything inherited (shares cited, bases of
cited claims, also ended ones: ``Articles.protection``).

**What was shown is what is checked.** The page or the Markdown that leaves is made from ``shown()`` of the
subject, which remembers which passages were hidden then. If a passage that was shown is hidden when the
decision asks (a block set in between), the subject says so and nothing leaves.

An article version resolved without a purpose is a **working** subject: for a preview or a working copy.
Source marks are not resolved for it (a preview does not check them), so its sources are not known
completely; the decision lets it out as an internal working output only.

**The draft of a flowing text for a model** (ADR-082; ``article_model``, ``ArticleVersionSubject._model_facts``)
is a third reading of an article version: the latest version of a flowing text that is a draft, with the wording
of its locked quotes, as the content of requests to a model that writes or checks. It goes into no output
(``Facts.model_only``). Every claim the text ever **used** must be usable now, and every original behind those
claims must permit the request: a claim is used if any version cites or cited it, if it was offered to the
writer (now, or in an earlier run, whose inputs count), or if the content repeats its wording or one of its
quotes word for word. Nothing hidden is masked and sent: a draft with hidden wording is refused whole.
"""

from __future__ import annotations

from open_intelligence.data import protection
from open_intelligence.data.protection import Facts
from open_intelligence.knowledge import flowown, flowtext, marks as marks_module, store as knowledge_store
from open_intelligence.knowledge.articles import (FLOW_DRAFT_STATUSES, FLOW_NO_EXPORT, FLOW_ONLY, HIDDEN,
                                                  field_obstacles, flow_problems, names_purpose,
                                                  plain_field_obstacles, public_marks_obstacles)
from open_intelligence.knowledge.articles import _text as normalized_text
from open_intelligence.knowledge.store import BASIS_HOLDS, KnowledgeError

_TOKEN = protection.resolver_token(__name__)


def _mark_originals(entries: dict) -> set[str] | None:
    """The originals the bound source marks of a version name; None if a binding names none it should."""
    found = set()
    for entry in (entries or {}).values():
        named = [entry["sha256"]] if isinstance(entry, dict) and entry.get("sha256") else \
            list(entry.get("inputs") or []) if isinstance(entry, dict) else []
        if not named:
            return None
        found |= set(named)
    return found


class ArticleVersionSubject:
    kind = "article_version"

    def __init__(self, token, articles, slug: str, number: int | None, purpose: str | None, *,
                 for_model: bool = False, offered: tuple[int, ...] = (), package: tuple[str, ...] | None = None):
        if token is not _TOKEN:
            raise protection.refused("a subject is made by its resolver (Articles.output_subject)")
        # M1: a draft for a model is neither a released export (a purpose) nor anything but the two readings
        if type(for_model) is not bool or (for_model and purpose is not None) or (offered and not for_model):
            raise protection.refused("a draft for a model has no purpose of a release; claims are offered to a "
                                     "model only with a draft for it (Articles.model_subject)")
        raw = articles._raw_version(slug, number)
        if raw is None:
            raise KnowledgeError(f"article {slug} has no version")
        if package is not None and (purpose is None or not flowtext.form_of(raw["parser"])):
            raise protection.refused("only a flowing text goes out as a package, and for a purpose")
        self._package = package     # the originals its notes and their quotes rest on, beside those of its claims
        self._articles, self._slug, self._number, self._purpose = articles, slug, raw["number"], purpose
        self._sha256 = raw["sha256"]
        self._shown_hidden: frozenset | None = None      # positions hidden when the content was made
        self._shown_title_hidden = False                 # whether the title was hidden then
        self._shown_tools_hidden = False                 # whether the tools entry was hidden then
        self._shown_claims: dict = {}                    # claim -> (evidence state, originals) at that moment
        self._shown_approval: str | None = None          # uid of the approval for the purpose at that moment
        self._for_model = for_model                      # the draft of a flowing text for a model (ADR-082)
        self._offered = tuple(offered)                   # claims offered to the writer beside those it cites
        self._bound: dict | None = None                  # ``material``: claim -> (evidence state, originals)
        self._instruction = ""                           # ``material``: the instruction that goes with the draft
        self.reference = f"{articles.article(slug)['uid']}/{raw['number']}" + (
            "/model" if for_model else "" if purpose else "/working")

    def shown(self) -> tuple[dict, list[dict]]:
        """The version and its passages as they may be shown now (``Articles._shown``); what leaves is made
        from this, and the subject remembers what was hidden."""
        raw = self._articles._raw_version(self._slug, self._number)
        shown, passages = self._articles._shown(raw, out=True)
        self._shown_hidden = frozenset(shown["hidden_passages"]) if shown["body"] is not None else None
        self._shown_title_hidden = shown["title"] == HIDDEN
        self._shown_tools_hidden = self._articles.title_hidden(raw["tools"])   # read only, as ``facts`` asks
        # what the content is made from is bound now: the evidence state of every claim a shown passage cites,
        # the originals behind it, and the approval the output relies on
        cited = {c for p in passages if p["position"] not in shown["hidden_passages"] for c in p["claims"]}
        self._shown_claims = {claim: (state["state_uid"], tuple(state["originals"]))
                              for claim, state in self._articles.k.rests_on(cited).items()}
        granted = next((a for a in raw["approvals"] if a["purpose"] == self._purpose), None)
        self._shown_approval = granted["uid"] if granted else None
        return shown, passages

    def material(self, *, instruction: str = "") -> dict:
        """What a request to a model is made from (ADR-082), once per subject: ``{form, title, body, passages,
        quotes, instruction, version, version_sha256}`` of the version as it may be shown now (``shown``).
        ``quotes``: the wording of every claim a shown passage cites and of every offered claim, by its number. Not of
        those that only stand in the part with the list of the sources (``listed``: its passages): no model needs
        them, and it writes nothing there; ``cited`` names them all, and ``facts`` decides about every one of them.
        The evidence state of each of them and the instruction are bound here: ``facts`` refuses when a state
        changed since, and checks the instruction like the text. A claim whose wording may not be shown raises
        ``KnowledgeError``; so does a second call (the content of a run is made once)."""
        if not self._for_model:
            raise protection.refused("only a draft resolved for a model gives material for a request")
        if self._bound is not None:
            raise KnowledgeError("the material of this draft was made already; resolve the draft again")
        if not isinstance(instruction, str):
            raise KnowledgeError("the instruction to a model is a text")
        shown, passages = self.shown()
        k = self._articles.k
        cited = {c for p in passages for c in p["claims"]}
        listed = flowown.listed(shown["body"], passages)
        quotes = {}
        for claim in sorted({c for p in passages if not p["hidden"] and p["position"] not in listed for c in p["claims"]}
                            | set(self._offered)):
            text = k.claim(claim)["text"]
            if text is None:
                raise KnowledgeError(f"the wording of claim A{claim} may not be shown now")
            quotes[claim] = text
        self._instruction = instruction
        self._bound = {claim: (state["state_uid"], tuple(state["originals"]))
                       for claim, state in k.rests_on(cited | set(self._offered)).items()}
        return {"form": flowtext.form_of(shown["parser"]), "title": shown["title"], "body": shown["body"],
                "passages": [{"position": p["position"], "kind": p["kind"], "text": p["text"], "claims": p["claims"],
                              "start": p["start"], "end": p["end"], "hidden": bool(p["hidden"])} for p in passages],
                "quotes": quotes, "cited": sorted(cited), "instruction": instruction, "version": shown["number"],
                "version_sha256": shown["sha256"]}

    def _model_facts(self, ctx, authority) -> Facts:
        """``facts`` of the draft of a flowing text for a model (ADR-082). Read now, nothing is written. The
        conditions carry the names of the design (M2 to M18)."""
        articles, k = self._articles, self._articles.k
        raw = articles._raw_version(self._slug, self._number)
        if raw is None or raw["sha256"] != self._sha256:
            return Facts(k.ctx.scope, self.reference, (), False)
        where = f"version {raw['number']} of {self._slug}"
        obstacles, complete, levels, originals = [], True, [], set()
        if not flowtext.form_of(raw["parser"]):                                                      # M2
            obstacles.append(f"{where}: {FLOW_ONLY}")
        if raw["status"] not in FLOW_DRAFT_STATUSES or articles._raw_version(self._slug)["number"] != raw["number"]:
            obstacles.append(f"{where} is no draft now (released, withdrawn, or a later version was saved); "    # M3
                             "only a draft goes to a model")
        if self._bound is None:                                                                      # M4
            obstacles.append(f"{where} was not prepared for a request to a model")
        bound = self._bound or {}
        passages = articles._raw_passages(raw)
        texts = articles._hidden_texts(record=False)
        hidden, across = articles._hidden(raw["body"], passages, record=False, texts=texts)
        with k._db() as db:         # a hidden wording without its mark would be overlooked, here or there
            wanting = knowledge_store.marks_wanting(db)
        obstacles += [wanting] if wanting else []
        obstacles += public_marks_obstacles(k.ctx, k.authority, "the text")
        if hidden or across or articles.title_hidden(raw["title"], texts):                           # M5
            obstacles.append(f"{where} holds hidden wording (a passage, the title, or wording across passages); "
                             "nothing of it is sent to a model")
        if flow_problems(raw["body"]):                                                               # M6
            obstacles.append(f"{where} breaks the rules of a flowing text; save it anew first")
        sent = {c for p in passages for c in p["claims"]} | set(self._offered)
        now = k.rests_on(sent)
        for claim in sorted(sent):
            problem = articles._locked_quote(claim, recorded=True)                                   # M7
            if problem:
                obstacles.append(f"{problem['problem']}; only locked quotes go to a model with a draft")
            else:
                # the wording that is sent hands on nothing hidden (as an article that cites the claim must not)
                handed = k.hands_on_hidden(claim, texts)
                if handed:
                    obstacles.append(f"claim A{claim} may not be sent: {handed}")
            if claim not in bound or bound[claim][0] != now[claim]["state_uid"]:                     # M8
                obstacles.append(f"the evidence of claim A{claim} changed while the request was made, or the "
                                 "claim was not prepared for it; make it again")
        # Every claim the text ever used: cited in any version, offered, or repeated word for word in what is
        # sent (the body, the title, the instruction, the wording of the quotes).                      M14
        used = articles.cited_ever(self._slug) | sent
        content = [raw["body"], raw["title"] or "", self._instruction]
        with k._db() as db:
            content += [row["text"] for row in (db.execute("SELECT text FROM claims WHERE id = ?", (claim,)).fetchone()
                                                for claim in sorted(sent)) if row]
        for text in content:
            used |= texts.repeated_claims(normalized_text(text))
        for claim, state in k.rests_on(used).items():                                                # M9
            if state["uid"] is None:
                complete = False
            elif state["hidden"]:
                obstacles.append(f"claim A{claim}, which this text uses or used, may not be shown "
                                 f"({state['hidden']})")
            originals |= set(state["originals"])                                                     # M11
            originals |= set(bound.get(claim, (None, ()))[1])
            try:                                                                                     # M10
                basis = k._basis_now(claim)
            except KnowledgeError:
                complete = False
                continue
            if basis["state"] not in BASIS_HOLDS:
                obstacles.append(f"a share claim A{claim} rests on may not be used here now")
            elif basis["state"] != "none":
                levels.append(basis["protection"])         # None (not known) refuses in the decision
        for found in k.sources_ever(used).values():                                                  # M12
            if found is None:
                complete = False
            else:
                originals |= set(found)
        for run in articles.proposal_runs(self._slug):                                               # M13
            if not run["established"]:
                complete = False
            else:
                originals |= set(run["inputs"])
        obstacles += [f"{o} ({where})" for o in articles.field_obstacles(                            # M15
            {"the instruction": self._instruction}, passages, own=False, texts=texts)]
        try:                                                                                         # M16
            level = articles.protection(self._slug, self._number)
        except KnowledgeError:
            level = None
        if level is None:
            obstacles.append(f"nothing of {where} may leave now (no protection level, or a share it rests on may "
                             "not be used)")
        else:
            levels.append(level)
        return Facts(k.ctx.scope, self.reference, tuple(sorted(originals)), complete, levels=tuple(levels),   # M18
                     obstacles=tuple(dict.fromkeys(obstacles)), version_sha256=raw["sha256"], working=False,
                     model_only=True)

    def facts(self, ctx, authority) -> Facts:
        if self._for_model:
            return self._model_facts(ctx, authority)
        articles, k = self._articles, self._articles.k
        raw = articles._raw_version(self._slug, self._number)
        obstacles, complete = [], True
        if raw is None or raw["sha256"] != self._sha256:
            return Facts(k.ctx.scope, self.reference, (), False)
        passages = articles._raw_passages(raw)
        texts = articles._hidden_texts(record=False)
        hidden, across = articles._hidden(raw["body"], passages, record=False, texts=texts)
        title_hidden = articles.title_hidden(raw["title"], texts)
        if title_hidden and self._shown_hidden is not None and not self._shown_title_hidden:
            obstacles.append(f"the title of version {raw['number']} of {self._slug} was hidden while the output "
                             "was made; make it again")
        # The fields beside the text (Paket 9): the tools entry, and for a released export its purpose, which goes
        # out with it (in the manifest, on the index of a collection). Read now; what cannot be checked refuses.
        fields = {"the tools entry": raw["tools"], "the purpose": self._purpose}
        found = field_obstacles(fields, texts, own=("the purpose",))
        hidden_tools = [o for o in found if o.startswith("the tools entry repeats ")]
        if hidden_tools and self._shown_hidden is not None and not self._shown_tools_hidden:
            obstacles.append(f"the tools entry of version {raw['number']} of {self._slug} was hidden while the "
                             "output was made; make it again")
        # a working output shows hidden tools as ``[gesperrt]``; a released export shows the tools as they are
        obstacles += [f"{o} (version {raw['number']} of {self._slug})" for o in found
                      if o not in hidden_tools or self._purpose is not None]
        if across or self._shown_hidden is None:
            obstacles.append(f"version {raw['number']} of {self._slug} is hidden or was not prepared for this "
                             "output")
        else:
            late = sorted(set(hidden) - self._shown_hidden)
            if late:
                obstacles.append(f"passage {late[0]} of {self._slug} was hidden while the output was made "
                                 f"({hidden[late[0]]}); make it again")
        visible = [p for p in passages if p["position"] not in (self._shown_hidden or frozenset())]
        originals: set[str] = set()
        for claim, state in k.rests_on({c for p in visible for c in p["claims"]}).items():
            originals |= set(state["originals"])
            then = self._shown_claims.get(claim)
            if then is not None:
                # what the content was made from stays checked, also if the evidence was replaced since
                originals |= set(then[1])
                if then[0] != state["state_uid"]:
                    obstacles.append(f"the evidence of claim A{claim} changed while the output was made; make "
                                     "it again")
        levels = ()
        try:
            level = articles.protection(self._slug, self._number)
        except KnowledgeError:
            level = None
        if level is None:
            obstacles.append(f"nothing of version {raw['number']} of {self._slug} may leave now (no protection "
                             "level, or a share it rests on may not be used)")
        else:
            levels = (level,)
        granted = None
        originals |= set(self._package or ())
        if self._purpose is not None and flowtext.form_of(raw["parser"]) and self._package is None:
            # Fail closed (ADR-082): the package (``knowledge.flowexport``) is the one released output of a flowing text.
            obstacles.append(f"version {raw['number']} of {self._slug}: {FLOW_NO_EXPORT}")
        if self._purpose is not None:
            granted = next((a for a in raw["approvals"] if a["purpose"] == self._purpose), None)
            if raw["status"] != "approved" or granted is None or granted["version_sha256"] != raw["sha256"]:
                # a purpose that may not be shown is named so (Paket 9), the field rule above says why
                named = HIDDEN if names_purpose(found) else self._purpose
                obstacles.append(f"version {raw['number']} of {self._slug} is not approved for {named!r}")
            elif self._shown_hidden is not None and granted["uid"] != self._shown_approval:
                obstacles.append(f"the approval of version {raw['number']} of {self._slug} changed while the "
                                 "output was made; make it again")
            if hidden:
                obstacles.append(f"passage {min(hidden)} of {self._slug} is hidden; a released export shows "
                                 "every passage")
            if title_hidden:
                obstacles.append(f"the title of version {raw['number']} of {self._slug} is hidden; a released "
                                 "export shows the title")
            for p in visible:      # the bases of the cited claims must hold, as the preflight demands
                for claim in p["claims"]:
                    try:
                        if k._basis_now(claim)["state"] not in BASIS_HOLDS:
                            obstacles.append(f"a share claim A{claim} rests on may not be used here now")
                    except KnowledgeError:
                        complete = False
        if marks_module.specs(raw["body"]):
            bound = _mark_originals(((granted or {}).get("binding") or {}).get("marks"))
            if self._purpose is None:
                # a working output: marks are not checked; what an earlier approval bound is listed, no more
                for approval in raw["approvals"]:
                    originals |= _mark_originals((approval.get("binding") or {}).get("marks")) or set()
            elif bound is None or not ((granted or {}).get("binding") or {}).get("marks"):
                complete = False       # source marks whose documents are not established
            else:
                originals |= bound
        return Facts(k.ctx.scope, self.reference, tuple(sorted(originals)), complete, levels=levels,
                     obstacles=tuple(dict.fromkeys(obstacles)), version_sha256=raw["sha256"],
                     working=self._purpose is None)


def article_version(articles, slug: str, number: int | None, purpose: str | None) -> ArticleVersionSubject:
    if purpose is not None and (not isinstance(purpose, str) or not purpose.strip()):
        raise protection.refused("a released export names its purpose")
    return ArticleVersionSubject(_TOKEN, articles, slug, number, purpose)


def article_package(articles, slug: str, number: int | None, purpose: str, originals) -> ArticleVersionSubject:
    """A version of a flowing text as the package for the public site (``knowledge.flowexport``): ``originals`` are
    those its notes and their quotes rest on, which no claim of the version names."""
    if not isinstance(purpose, str) or not purpose.strip():
        raise protection.refused("a released export names its purpose")
    return ArticleVersionSubject(_TOKEN, articles, slug, number, purpose, package=tuple(sorted(set(originals))))


def article_model(articles, slug: str, offered=()) -> ArticleVersionSubject:
    """The latest version of a flowing text as the content of requests to a model (ADR-082), with the claims
    ``offered`` to the writer beside those the text cites."""
    try:
        wanted = tuple(sorted({int(claim) for claim in offered if type(claim) is int}))
        if len(wanted) != len(set(offered)):
            raise ValueError
    except (TypeError, ValueError):
        raise protection.refused("claims are offered to a model by their numbers") from None
    return ArticleVersionSubject(_TOKEN, articles, slug, None, None, for_model=True, offered=wanted)


class CollectionVersionSubject:
    """A version of a collection: nothing of its own, every part as the article version it names."""
    kind = "collection_version"

    def __init__(self, token, collections, slug: str, number: int | None, purpose: str):
        if token is not _TOKEN:
            raise protection.refused("a subject is made by its resolver (Collections.output_subject)")
        version = collections._version(slug, number)
        if version is None:
            raise KnowledgeError(f"collection {slug} has no version")
        self._collections, self._slug, self._number, self._purpose = collections, slug, version["number"], purpose
        self._sha256, self._events = version["sha256"], len(version["events"])
        self.reference = f"{collections.collection(slug)['uid']}/{version['number']}"
        # one subject per part, for exactly the article version the collection names (also an older one)
        self._parts = [article_version(collections.articles, part["slug"], part["version"], purpose)
                       for part in version["parts"]]

    def part(self, position: int) -> ArticleVersionSubject:
        """The subject of the part at ``position`` (from 1): its page is made from its ``shown()``."""
        return self._parts[position - 1]

    def facts(self, ctx, authority) -> Facts:
        collections = self._collections
        k = collections.k
        version = collections._version(self._slug, self._number)
        if version is None or version["sha256"] != self._sha256 or len(version["parts"]) != len(self._parts):
            return Facts(k.ctx.scope, self.reference, (), False)
        # the collection's own fields, on its index page and in its manifest (Paket 9): read now, against the hidden
        # wordings and the shares its parts cite or rest on; first, so no message below names a hidden purpose
        articles = collections.articles
        obstacles = field_obstacles({"the title of the collection": collections._stored_title(version),
                                     "the purpose": self._purpose}, articles._hidden_texts(record=False),
                                    articles.share_wordings(articles._shares_of(collections._part_passages(
                                        version["parts"]))))
        named = HIDDEN if names_purpose(obstacles) else self._purpose
        originals, levels, complete = set(), [], True
        granted = next((a for a in version["approvals"] if a["purpose"] == self._purpose), None)
        if version["status"] != "approved" or granted is None or granted["version_sha256"] != version["sha256"]:
            obstacles.append(f"the collection version is not approved for {named!r}")
        if len(version["events"]) != self._events:
            obstacles.append("the status of the collection changed meanwhile; look at it again")
        for position, (part, subject) in enumerate(zip(version["parts"], self._parts, strict=True), 1):
            where = f"part {position} ({part['slug']}, version {part['version']})"
            identity = collections._part_identity(part)
            if identity or subject._sha256 != part["sha256"]:
                obstacles.append(f"{where}: " + (identity[0]["problem"] if identity else "another text"))
                continue
            facts = subject.facts(ctx, authority)
            originals |= set(facts.originals)
            levels += list(facts.levels)
            complete = complete and facts.complete
            obstacles += [f"{where}: {text}" for text in facts.obstacles]
        return Facts(k.ctx.scope, self.reference, tuple(sorted(originals)), complete, levels=tuple(levels),
                     obstacles=tuple(dict.fromkeys(obstacles)), version_sha256=version["sha256"])


def collection_version(collections, slug: str, number: int | None, purpose: str) -> CollectionVersionSubject:
    if not isinstance(purpose, str) or not purpose.strip():
        raise protection.refused("a released export names its purpose")
    return CollectionVersionSubject(_TOKEN, collections, slug, number, purpose)


class BookSubject:
    """A book handed out for the press (``knowledge.bookexport``): its released chapters, each as its package, and the words that
    stand around them (``fields``: titles, notes, list of sources)."""
    kind = "book"

    def __init__(self, token, articles, book: str, chapters, fields: dict[str, str]):
        if token is not _TOKEN:
            raise protection.refused("a subject is made by its resolver (subjects.book_edition)")
        if not chapters:
            raise protection.refused("a book without chapters is not handed out")
        self._articles, self._fields = articles, dict(fields)
        self._parts = [article_package(articles, slug, number, flowtext.PUBLIC_PURPOSE, originals) for slug, number, originals in chapters]
        for part in self._parts:
            part.shown()            # what goes out is what the decision checks
        self.reference = protection.digest_of([book, *(part.reference for part in self._parts)])

    def facts(self, ctx, authority) -> Facts:
        k = self._articles.k
        obstacles, originals, levels, complete = plain_field_obstacles(k.ctx, k.authority, self._fields, own=False), set(), [], True
        for part in self._parts:
            facts = part.facts(ctx, authority)
            originals |= set(facts.originals)
            levels += list(facts.levels)
            complete = complete and facts.complete
            obstacles += facts.obstacles
        return Facts(k.ctx.scope, self.reference, tuple(sorted(originals)), complete, levels=tuple(levels),
                     obstacles=tuple(dict.fromkeys(obstacles)))


def book_edition(articles, book: str, chapters, fields: dict[str, str]) -> BookSubject:
    """``chapters``: (slug, number of the released version, the originals its package rests on)."""
    return BookSubject(_TOKEN, articles, book, tuple(chapters), fields)


class ClaimsSubject:
    """Claims as such (their wording and their quotes), for example as the content of a request to a model."""
    kind = "claims"

    def __init__(self, token, knowledge, claims: tuple[int, ...]):
        if token is not _TOKEN:
            raise protection.refused("a subject is made by its resolver (KnowledgeStore.output_subject)")
        self._k, self._claims = knowledge, claims
        now = knowledge.rests_on(claims)
        if not claims or any(state["uid"] is None for state in now.values()):
            raise KnowledgeError("a claim named for an output does not exist")
        self._states = {claim: state["state_uid"] for claim, state in now.items()}
        self.reference = protection.digest_of(sorted([now[c]["uid"], now[c]["state_uid"]] for c in claims))

    def facts(self, ctx, authority) -> Facts:
        k = self._k
        obstacles, originals, levels, complete = [], set(), [], True
        for claim, state in k.rests_on(self._claims).items():
            if state["state_uid"] != self._states.get(claim):
                obstacles.append(f"the evidence of claim A{claim} changed meanwhile; look at it again")
            if state["hidden"]:
                obstacles.append(f"claim A{claim} may not be shown ({state['hidden']})")
            originals |= set(state["originals"])
            try:
                basis = k._basis_now(claim)
            except KnowledgeError:
                complete = False
                continue
            if basis["state"] not in BASIS_HOLDS:
                obstacles.append(f"a share claim A{claim} rests on may not be used here now")
            elif basis["state"] != "none":
                levels.append(basis["protection"])     # None (not known) refuses in the decision
        return Facts(k.ctx.scope, self.reference, tuple(sorted(originals)), complete, levels=tuple(levels),
                     obstacles=tuple(dict.fromkeys(obstacles)))


def claims(knowledge, claim_ids) -> ClaimsSubject:
    try:
        wanted = tuple(sorted({int(claim) for claim in claim_ids}))
    except (TypeError, ValueError):
        raise protection.refused("claims are named by their numbers") from None
    return ClaimsSubject(_TOKEN, knowledge, wanted)
