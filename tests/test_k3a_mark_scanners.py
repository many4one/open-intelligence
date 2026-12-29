"""K3a, sub-package „B-20 and markdown_blocks“ (#198), finding B-20: the marks and tokens of an article and of a
report are found in time that grows with the text and no faster.

Five regular expressions took time with the square of their input: ``MARK`` (``knowledge/marks.py``), ``_TOKEN``
(``cases/report.py`` and its twin in ``knowledge/export.py``) and ``CLAIM_MARK``, ``SHARE_MARK``,
``ANY_SHARE_MARK`` (``knowledge/articles.py``). Scanners with a reasoned bound replaced them
(``report.mark_spans``, ``report.token_spans``, ``report.replace_tokens``, ``articles.claim_marks``,
``articles.share_marks``, ``articles.any_share_marks``). The expressions live on in ``k3a_old_patterns.py`` as the
reference of the comparisons, and run only in child processes under hard limits (``k3a_limits``).

Three kinds of test:

- **run time through the functions the product calls** (``USES``): 10,000 characters in less than 100 ms, and four
  times the input in at most eight times the time (linear is four, the square sixteen). Red before the change,
  see ``RED_BEFORE``;
- **the real ways of an article and of a report** (``FLOW``): saving, reading, importing (store, command line,
  Redaktion), reviewing, approving, checking, previewing and exporting an article with a pathological body, and
  building a report from one; each step bounded in computing time, and stopped after three seconds of the clock. Red
  before the change;
- **the same results as the expressions** (``test_k3a_mark_comparison.py``).

A passed measurement is not a proof of a linear run time; that is argued in the docstrings of the scanners.
"""

import functools
import json

import pytest

import k3a_limits

P7_SECONDS = 0.1       # an input of 10,000 characters
P7_LIMIT = 1.0         # a use that has not ended after this long is stopped
GROWTH_SIZES = (40_000, 160_000)
GROWTH_LIMIT = 2.0     # the same for the inputs of the growth tests
GROWTH = 8.0           # four times the input: at most this many times the time
FLOOR = 0.005          # seconds below which a time is not compared

CHILD = r'''
import json, re, signal, sys, time, types

from open_intelligence.cases import report
from open_intelligence.knowledge import articles, marks

UID = "00000000-0000-4000-8000-000000000000"


class Stop(BaseException):          # not an Exception: nothing in the product may swallow the limit
    pass


def text_of(unit, n):
    return (unit * (n // len(unit) + 1))[:n]


def inline(unit):
    renderer = report.Renderer(types.SimpleNamespace(source="bericht.md"), None, "lesefassung")
    return lambda n: renderer.inline(text_of(unit, n), 1)


def read(unit):
    return lambda n: articles.read("# Titel\n\n" + text_of(unit, n) + "\n")


def resolve(n):
    knowledge = types.SimpleNamespace(ctx=None, authority=None)
    return marks.resolve(knowledge, text_of("[[a ", n), "fall")       # no mark: nothing is looked up


def case_of(n):
    return articles.Articles.case_of(types.SimpleNamespace(k=None), text_of("[[A1|", n))


def report_file(n):
    raw = ("---\nAutorin: Jutta\nStand: 6.12.2026\nHilfsmittel: keine\nGeprüft durch: Anna\n---\n# Titel\n\n"
           + text_of("[[a ", n) + "\n").encode()
    parsed = report.parse(raw, "bericht.md")
    return report.Renderer(parsed, None, "web").body()


USES = {
    "marks.specs: [[a ": lambda n: marks.specs(text_of("[[a ", n)),
    "marks.specs: [": lambda n: marks.specs(text_of("[", n)),
    "marks.resolve: [[a ": resolve,
    "Renderer.inline: [[a ": inline("[[a "),
    "Renderer.inline: [": inline("["),
    "Renderer.inline: [a](x": inline("[a](x"),
    "Renderer.inline: [[[[a](": inline("[[[[a]("),
    "Renderer.inline: `[": inline("`["),
    "report.parse and body: [[a ": report_file,
    "articles.read: [[A1|": read("[[A1|"),
    "articles.read: [[G:": read("[[G:"),
    "articles.read: [[G:uid|": read("[[G:" + UID + "|"),
    "Articles.case_of: [[A1|": case_of,
}


def bounded(work, n, limit, cold):
    """The shortest of up to three runs in seconds, or None when a run did not end within the limit. A run of
    more than 0.1 s is not repeated: the old expressions need no second measurement to be too slow.

    Measured is the computing time of this process (``time.process_time``), not the wall clock: the uses compute
    only, and a wall clock also counts the time the process was not running (other processes of a shared
    runner). The limit that ends a run stays the wall clock (``ITIMER_REAL``)."""
    def stop(*_):
        raise Stop
    signal.signal(signal.SIGALRM, stop)
    best = None
    for _ in range(3):
        if cold:
            re.purge()
        signal.setitimer(signal.ITIMER_REAL, limit)
        started = time.process_time()
        try:
            work(n)
            took = time.process_time() - started
        except Stop:
            return None
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        best = took if best is None else min(best, took)
        if took > 0.1:
            break
    return best


wanted = json.loads(sys.argv[1])
work = USES[wanted["use"]]
result = {"p7": bounded(work, 10_000, wanted["p7_limit"], True)}
small, large = wanted["sizes"]
result["small"] = bounded(work, small, wanted["growth_limit"], False)
result["large"] = None if result["small"] is None else bounded(work, large, wanted["growth_limit"], False)
print(json.dumps(result))
'''

USES = ("marks.specs: [[a ", "marks.specs: [", "marks.resolve: [[a ", "Renderer.inline: [[a ", "Renderer.inline: [",
        "Renderer.inline: [a](x", "Renderer.inline: [[[[a](", "Renderer.inline: `[", "report.parse and body: [[a ",
        "articles.read: [[A1|", "articles.read: [[G:", "articles.read: [[G:uid|", "Articles.case_of: [[A1|")
# What did not hold before the change (commit 37cc439, with the expressions; the record of the red proof, no test
# reads it):
# - the 100 ms for 10,000 characters: marks.specs with "[[a " (104 ms) and "[" (423 ms); Renderer.inline with
#   "[[a " (220 ms), "[" (649 ms) and "[[[[a](" (305 ms); report.parse and body (243 ms); Articles.case_of (111 ms);
# - the growth of at most eight times: every use (none had ended after 2 s on 160,000 characters, six of them not
#   on 40,000);
# - the way of an article (120,000 characters): Articles.import_markdown 1,979 ms, command line import 2,033 ms,
#   Redaktion import 2,042 ms, Redaktion save 1,042 ms, Redaktion preview not ended after 3 s (the child stops
#   there, so the steps behind it were not reached).


@functools.lru_cache(maxsize=None)
def _measured() -> tuple:
    jobs = [{"code": CHILD, "argv": [json.dumps({"use": use, "p7_limit": P7_LIMIT, "sizes": GROWTH_SIZES,
                                                  "growth_limit": GROWTH_LIMIT})],
             "cpu": 12, "wall": 60, "rss_mib": 400} for use in USES]
    return tuple(k3a_limits.run_all(jobs))


def measured() -> dict:
    """{use: {"p7": s, "small": s, "large": s}} (None: not ended within the limit); every use in a child process
    of its own, all at the same time, each under a CPU limit of 12 s and a memory cap. Run once."""
    found = {}
    for use, done in zip(USES, _measured()):
        assert done.returncode == 0 and done.stopped is None, f"{use}: {done.describe()}"
        found[use] = json.loads(done.stdout)
    return found


@pytest.mark.parametrize("use", USES)
def test_marks_in_10000_characters_are_found_in_less_than_100_ms(use):
    seconds = measured()[use]["p7"]
    assert seconds is not None, f"{use} had not ended after {P7_LIMIT} s"
    assert seconds < P7_SECONDS, f"{use} took {seconds * 1000:.0f} ms"


@pytest.mark.parametrize("use", USES)
def test_the_time_for_marks_grows_no_faster_than_the_text(use):
    small, large = measured()[use]["small"], measured()[use]["large"]
    sizes = f"{GROWTH_SIZES[0]} and {GROWTH_SIZES[1]} characters"
    assert small is not None, f"{use} had not ended after {GROWTH_LIMIT} s on the smaller input ({sizes})"
    assert large is not None, f"{use} had not ended after {GROWTH_LIMIT} s on the larger input ({sizes})"
    assert large <= GROWTH * max(small, FLOOR), \
        f"{use}: four times the input took {large / max(small, 1e-9):.1f} times as long " \
        f"({small * 1000:.1f} ms, then {large * 1000:.1f} ms; {sizes})"


# -- the real ways of an article and of a report -------------------------------------------------------------------

FLOW_CHARACTERS = 120_000   # the pathological body: three paragraphs of a third each
FLOW_SECONDS = 1.0          # computing time of every step of the way (the clock depends on what else the machine does)
FLOW_LIMIT = 3.0            # a step that has not ended after this long by the clock ends the child

FLOW = r'''
import io, json, os, resource, signal, sys, time
from contextlib import redirect_stdout
from pathlib import Path

from starlette.testclient import TestClient

from open_intelligence.cases import report
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge import articles as articles_module
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.export import ExportError, Exporter
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.redaktion.app import Config, create_app

wanted = json.loads(sys.argv[1])
work, n, limit = Path(wanted["dir"]), wanted["n"], wanted["limit"]
third = n // 3
PARAGRAPHS = [("[[A1|" * (third // 5 + 1))[:third], ("[[G:" * (third // 4 + 1))[:third],
              ("[a](x" * (third // 5 + 1))[:third]]
BODY = "# Pathologisch\n\n" + "".join(p + " {: .einordnung}\n\n" for p in PARAGRAPHS)
PURPOSE = "Weitergabe zur Probe"
TOKEN, BASE = "t" * 43, "http://127.0.0.1:8123"
AUTHORITY = OperatorAuthority("jutta", "open-source-research", frozenset(
    {Operation.READ, Operation.PROCESS, Operation.PERSIST, Operation.DELETE, Operation.REFERENCE}), "test")
times = {}


def computed():
    """Seconds this process (every thread) and the children it waited for have computed."""
    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.process_time() + children.ru_utime + children.ru_stime


def step(name, action):
    """Run one step; one that does not end within the limit ends the child with what was measured so far."""
    def stop(*_):
        times[name] = None
        os.write(1, json.dumps(times).encode())
        os._exit(0)
    signal.signal(signal.SIGALRM, stop)
    signal.setitimer(signal.ITIMER_REAL, limit)
    started = computed()
    try:
        result = action()
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    times[name] = computed() - started
    return result


def command(*argv, refused=False):
    with redirect_stdout(io.StringIO()):
        code = knowledge_cli.main([*argv, "--actor", "jutta", "--store", str(root), "--workspace", "fall"])
    assert (code != 0) if refused else (code == 0), argv


def refused(action, error=KnowledgeError):
    """The step refuses the body (its marks are not closed, #201) and ends; the refusal is what is timed."""
    try:
        action()
    except error:
        return True
    raise AssertionError("the step did not refuse the body")


def stored_before(action):
    """Something stored as a version saved before #201 could be: with the checks of that time, untimed."""
    real = articles_module.malformed_marks
    articles_module.malformed_marks = lambda text: []
    try:
        return action()
    finally:
        articles_module.malformed_marks = real


def csrf(page):
    import re
    return re.search(r'name="csrf" value="([0-9a-f]+)"', page).group(1)


root = work / "store"
WorkspaceRegistry(root).create("fall", actor="jutta", purpose="test", protection="standard")
knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
articles = Articles(knowledge)
articles.create("a", title="A", actor="jutta")

# Every way that takes new text refuses the body (#201: its marks are not closed); the refusal is timed. The steps
# after it read a version stored as it could be before #201.
step("Articles.save", lambda: refused(lambda: articles.save("a", BODY, actor="jutta")))
saved = stored_before(lambda: articles.save("a", BODY, actor="jutta"))
assert saved["number"] == 1
passages = step("Articles.passages", lambda: articles.passages("a"))
assert [p["kind"] for p in passages] == ["title", "paragraph", "paragraph", "paragraph"]
assert all(p["claims"] == [] and p["shares"] == [] for p in passages)
step("Articles.problems", lambda: articles.problems("a"))
step("Articles.import_markdown", lambda: refused(
    lambda: articles.import_markdown(BODY.encode(), name="text.md", slug="b", actor="jutta")))

source = work / "text.md"
source.write_text(BODY, encoding="utf-8")
step("command line: article import", lambda: command("article", "import", str(source), "--slug", "c", refused=True))
stored_before(lambda: articles.import_markdown(BODY.encode(), name="text.md", slug="c", actor="jutta"))
source.write_text(BODY + "Noch ein Satz. {: .einordnung}\n", encoding="utf-8")
step("command line: article save", lambda: command("article", "save", "c", str(source), refused=True))
step("command line: article passages", lambda: command("article", "passages", "c"))

app = create_app(Config(str(root), "fall", "jutta", TOKEN, export_dir=str(work / "exporte")))
client = TestClient(app, base_url=BASE, follow_redirects=False)
assert client.get(f"/?token={TOKEN}").status_code == 303
page = client.get("/artikel").text
answer = step("Redaktion: import", lambda: client.post(
    "/artikel-import", data={"csrf": csrf(page), "slug": "d", "tools": "", "kind": "artikel"},
    files={"datei": ("text.md", BODY.encode(), "text/markdown")}, headers={"Origin": BASE}))
assert answer.status_code == 400, answer.text[:500]
stored_before(lambda: articles.import_markdown(BODY.encode(), name="text.md", slug="d", actor="jutta"))
shown = step("Redaktion: article page", lambda: client.get("/artikel/d"))
assert shown.status_code == 200
edit = step("Redaktion: edit page", lambda: client.get("/artikel/d/bearbeiten"))
assert edit.status_code == 200
answer = step("Redaktion: save", lambda: client.post(
    "/artikel/d/speichern", data={"csrf": csrf(edit.text), "body": BODY + "Noch ein Satz. {: .einordnung}\n",
                                  "basis_version": "1"}, headers={"Origin": BASE}))
assert answer.status_code == 400, answer.text[:500]
assert len(Articles(KnowledgeStore(context(root, "fall"), AUTHORITY)).passages("d")) == 4
preview = step("Redaktion: preview", lambda: client.get("/artikel/d/vorschau"))
assert preview.status_code == 200, preview.text[:500]


def review():
    for p in articles.passages("a"):
        articles.review("a", p["position"], asserts_fact=False, basis="keine_tatsache", result="ok", actor="anna")


step("Articles.review, every passage", review)
step("Articles.set_status in_review", lambda: articles.set_status("a", "in_review", actor="jutta"))
step("Articles.set_status approved",
     lambda: refused(lambda: articles.set_status("a", "approved", actor="anna", purpose=PURPOSE)))
exporter = Exporter(articles)
check = step("Exporter.preflight", lambda: exporter.preflight("a", purpose=PURPOSE))
assert any("malformed mark" in o for o in check["obstacles"]), check["obstacles"]
html_page = step("Exporter.preview_html", lambda: exporter.preview_html("a"))
assert "[[A1|" in html_page
step("Exporter.preview", lambda: exporter.preview("a", work / "vorschau" / "a.html"))
step("Exporter.export", lambda: refused(
    lambda: exporter.export("a", work / "ausgabe", purpose=PURPOSE, actor="jutta"), ExportError))
assert not (work / "ausgabe").exists() or not any((work / "ausgabe").iterdir())

facts = "---\nAutorin: Jutta\nStand: 6.12.2026\nHilfsmittel: keine\nGeprüft durch: Anna\n---\n"
parsed = step("report.parse", lambda: report.parse((facts + BODY).encode(), "bericht.md"))
step("report.check", lambda: report.check(parsed, report.Marks({}, [])))
os.write(1, json.dumps(times).encode())
'''
FLOW_STEPS = ("Articles.save", "Articles.passages", "Articles.problems", "Articles.import_markdown",
              "command line: article import", "command line: article save", "command line: article passages",
              "Redaktion: import", "Redaktion: article page", "Redaktion: edit page", "Redaktion: save",
              "Redaktion: preview", "Articles.review, every passage", "Articles.set_status in_review",
              "Articles.set_status approved", "Exporter.preflight", "Exporter.preview_html", "Exporter.preview",
              "Exporter.export", "report.parse", "report.check")


@functools.lru_cache(maxsize=None)
def flow(n: int, directory) -> k3a_limits.Done:
    return k3a_limits.run(FLOW, json.dumps({"dir": str(directory), "n": n, "limit": FLOW_LIMIT}),
                          cpu=30, wall=120, rss_mib=600)


def test_every_step_of_the_way_of_an_article_works_with_a_small_body(tmp_path):
    """The steps themselves, with a body of 300 characters of the same shape: each one is carried out."""
    done = flow(300, tmp_path)
    assert done.returncode == 0 and done.stopped is None, done.describe()
    assert tuple(json.loads(done.stdout)) == FLOW_STEPS


@pytest.fixture(scope="module")
def pathological_flow(tmp_path_factory):
    done = flow(FLOW_CHARACTERS, tmp_path_factory.mktemp("weg"))
    assert done.returncode == 0 and done.stopped is None, done.describe()
    return json.loads(done.stdout)


@pytest.mark.parametrize("name", FLOW_STEPS)
def test_a_pathological_article_or_report_stalls_no_step_of_its_way(pathological_flow, name):
    assert name in pathological_flow, \
        f"{name} was not reached: an earlier step had not ended after {FLOW_LIMIT} s " \
        f"({next(step for step, seconds in pathological_flow.items() if seconds is None)})"
    seconds = pathological_flow[name]
    assert seconds is not None, f"{name} had not ended after {FLOW_LIMIT} s ({FLOW_CHARACTERS} characters)"
    assert seconds < FLOW_SECONDS, f"{name} computed for {seconds * 1000:.0f} ms ({FLOW_CHARACTERS} characters)"
