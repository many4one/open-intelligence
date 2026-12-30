"""Shared set-up for the tests of the draft of a flowing text to a model (ADR-082; ``test_flow_model_rule``,
``test_flow_roles``, ``test_flow_model_kill`` and its child processes): the network replaced below the guard of the
model adapter, as ``test_anthropic_guard`` does it, with the answers a test names. Nothing here reaches a network."""

import json
import sqlite3

from open_intelligence import cli_common
from open_intelligence.ai import model as model_module
from open_intelligence.ai.model import ModelConfig
from open_intelligence.core.foundation import Operation
from open_intelligence.data.scope import WorkspaceRegistry

LOCAL = "http://127.0.0.1:11434/v1"
HOSTED = "https://api.anthropic.com/v1"
KEY = "sk-ant-geheimer-schluessel-0815"
ALONE = [("4711", "ollama", "127.0.0.1")]
OPS = {Operation.READ, Operation.PROCESS, Operation.PERSIST, Operation.REFERENCE, Operation.DELETE}
ACTOR = "jutta"
WITH_CONSENT = cli_common.operator_authority(ACTOR, OPS | {Operation.EXTERNAL_PROCESS})


def answer(text: str, *, stop: str = "end_turn", model: str = "m") -> bytes:
    """An Anthropic message with one text block."""
    return json.dumps({"type": "message", "model": model, "stop_reason": stop,
                       "content": [{"type": "text", "text": text}],
                       "usage": {"input_tokens": 9, "output_tokens": 4}}).encode()


def hints(*items) -> str:
    return json.dumps({"hints": list(items)}, ensure_ascii=False)


class Net:
    """The network below the guard. ``replies``: what each POST gets, in order (the last one again after that): the
    bytes of an answer, ``(status, bytes)``, an exception to raise, or a function called before the answer is given
    (it returns one of the former). ``posted``: the bodies that were written. ``listing``: what the question for
    the models of the runtime gets instead of the list (``(status, headers, bytes)``)."""

    def __init__(self, replies=(), *, addresses=("127.0.0.1",)):
        self.posted, self.asked, self.replies, self.addresses = [], [], list(replies), addresses
        self.listing = None

    def install(self, setattr_=None):
        """Replace the module attributes (``setattr_``: ``monkeypatch.setattr``; None in a child process)."""
        net = self
        put = setattr_ or setattr

        class Connection:
            def __init__(self, scheme, host, port, addresses, timeout):
                self.peer = addresses[0]

            def request(self, method, path, body, headers):
                if method == "GET":
                    net.asked.append(path)
                    if net.listing is not None:
                        return net.listing
                    return 200, {}, json.dumps({"data": [{"id": "m"}]}).encode()
                net.posted.append(body)
                reply = net.replies[min(len(net.posted), len(net.replies)) - 1] if net.replies else answer("Text.")
                if callable(reply):
                    reply = reply()
                if isinstance(reply, BaseException):
                    raise reply
                return (reply[0], {}, reply[1]) if isinstance(reply, tuple) else (200, {}, reply)

            def close(self):
                pass
        put(model_module, "_resolve", lambda host, port: net.addresses)
        put(model_module, "_Connection", Connection)
        put(model_module, "_listeners", lambda port: (ALONE, "lsof"))
        return self

    def sent(self, index: int = -1) -> dict:
        """What one posted request said: ``{system, user}`` (the user content parsed from its JSON)."""
        body = json.loads(self.posted[index])
        return {"system": body.get("system", ""), "user": json.loads(body["messages"][0]["content"]),
                "raw": json.dumps(body, ensure_ascii=False)}


def register(root, workspace: str = "alpha") -> None:
    WorkspaceRegistry(root).register_local_runtime(workspace, base_url=LOCAL, runtime="ollama", model="m",
                                                   actor="tester")


def local() -> ModelConfig:
    return ModelConfig(LOCAL, "m", api_key=KEY, provider="anthropic")


def hosted() -> ModelConfig:
    return ModelConfig(HOSTED, "m", api_key=KEY, provider="anthropic")


LIMIT = 5.0       # USD: above the upper bound of every order of these tests at the prices of ``priced``


def priced() -> ModelConfig:
    """``hosted`` with prices, so that the cost of an order can be bounded (``knowledge.flowcost``)."""
    return ModelConfig(HOSTED, "m", api_key=KEY, provider="anthropic", price_input_per_mtok=3.0,
                       price_output_per_mtok=15.0)


def rows(path, sql: str, *args) -> list[dict]:
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        return [dict(r) for r in db.execute(sql, args)]
