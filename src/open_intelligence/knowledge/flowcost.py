"""What an order to a model can cost at most, said before anything is sent (ADR-082, point 9), and what it cost.

The bound is computed from the very messages that would be sent and uses no service: one token per UTF-8 byte of
every message (a token of a text is never shorter than one byte of it), a fixed allowance for what the protocol
adds around them, the output limit of the configuration, and the number of requests one order can make at most
(the adapters repeat a request after a failed connection). It is an upper bound for the worst case, not a
forecast.

Nothing here decides what may be sent (that is the guard's, ``data.protection.decide_model_request``); the rule
of ``refusal`` can only refuse an order earlier. Pure: no store, no file, no connection.
"""

from __future__ import annotations

import math

# How many requests one ``complete()`` of an adapter can write at most (``ai/model.py``): the Anthropic adapter
# one and two repetitions after a failed connection or a busy endpoint; the OpenAI-compatible adapter one, three
# adjustments of a parameter the endpoint does not take, and two repetitions. ``tests/test_flow_cost.py`` holds
# these numbers against the adapters.
REQUESTS_MAX = {"anthropic": 3, "openai": 6}
# Tokens a request may count beyond its texts: the frame of the messages and the roles.
REQUEST_OVERHEAD_TOKENS = 256


NO_LIMIT = "an order to a model outside this machine needs an upper limit of its cost"
BAD_LIMIT = "the upper limit of the cost of an order is an amount above zero"


def _number(value) -> bool:
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def _prices(low, high) -> list | None:
    return [low, high] if _number(low) and _number(high) else None


def estimate(messages: list[dict], config) -> dict:
    """The upper bound of one order with ``messages`` (every message counts, the system text included) at the
    prices of ``config``. The money parts are None when no valid pair of prices is configured."""
    chars = sum(len(m["content"]) for m in messages)
    input_max = sum(len(m["content"].encode("utf-8")) for m in messages) + REQUEST_OVERHEAD_TOKENS
    output_max = config.max_output_tokens
    requests = REQUESTS_MAX[config.provider]
    prices = _prices(config.price_input_per_mtok, config.price_output_per_mtok)
    one = None if prices is None else (input_max * prices[0] + output_max * prices[1]) / 1_000_000
    return {"chars": chars, "input_tokens_max": input_max, "output_tokens_max": output_max,
            "requests_max": requests, "price_usd_per_mtok": prices, "request_usd_max": one,
            "usd_max": None if one is None else one * requests}


def refusal(est: dict, limit_usd) -> str | None:
    """Why an order with the estimate ``est`` is not sent to an endpoint outside this machine under the limit
    ``limit_usd`` (USD), or None. P1: its cost cannot be bounded; P2: no limit was given; P3: the bound exceeds
    the limit."""
    if est["usd_max"] is None:                                                             # P1
        return "no price per million tokens is configured for the model, so the cost of this order cannot be bounded"
    if limit_usd is None:                                                                  # P2
        return NO_LIMIT
    if not _number(limit_usd):                                                             # P2
        return BAD_LIMIT
    if not est["usd_max"] <= limit_usd:                                                    # P3
        bound = f"{math.ceil(round(est['usd_max'] * 10000, 6)) / 10000:.4f}"
        return (f"the order could cost up to {bound} USD ({est['requests_max']} requests of at most "
                f"{est['input_tokens_max']} input and {est['output_tokens_max']} output tokens each), the limit is "
                f"{limit_usd:.4f} USD")
    return None


def actual_usd(input_tokens, output_tokens, prices) -> float | None:
    """What the counted tokens cost at ``prices`` (``[input, output]`` USD per million tokens), or None when a
    count or a price is not known."""
    if type(input_tokens) is not int or type(output_tokens) is not int:
        return None
    if not isinstance(prices, (list, tuple)) or len(prices) != 2 or _prices(*prices) is None:
        return None
    return (input_tokens * prices[0] + output_tokens * prices[1]) / 1_000_000
