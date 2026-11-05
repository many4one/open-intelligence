"""One cost ledger for everything a run (and earlier runs) spent on a paid model.

- Before every request, its worst case is booked as a reservation, so an interrupted run leaves
  an upper bound, never a gap; the reservation is replaced by the actual charge afterwards.
- Before every request, the worst case of that request is checked against what is left of the
  total limit: input characters divided by ``worst_chars_per_token`` (2.0: far fewer characters
  per token than German text has) at the full input price, plus the maximum output tokens at the
  output price. If it does not fit, no request is sent.
- After a request, the reported usage is charged at the full input price (cache discounts are
  recorded, never relied on). A request without reported usage, or one whose outcome is unknown
  (network failure or timeout: it may have been processed and billed), is charged its worst case.
- The ledger is written atomically after every change, so an interrupted run leaves its spend
  behind. Earlier runs are carried over: ``prior_spent`` sums closed ledgers of earlier runs; a
  ledger that was not closed counts only through an explicit adjustment entered by the owner
  (``adjustments``), otherwise nothing is spent (fail closed).

A local model without prices has no money budget; its ledger records tokens only.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path

FORMAT = "open-intelligence-cost-ledger/v1"


class BudgetError(Exception):
    def __init__(self, message: str, kind: str = "budget"):
        self.kind = kind
        super().__init__(message)


@dataclass(frozen=True)
class Prices:
    input: float                 # USD per million input tokens
    output: float                # USD per million output tokens
    cached_input: float | None = None

    @classmethod
    def from_config(cls, data) -> "Prices | None":
        if data is None:
            return None
        try:
            prices = cls(float(data["input"]), float(data["output"]),
                         None if data.get("cached_input") is None else float(data["cached_input"]))
        except (KeyError, TypeError, ValueError):
            raise BudgetError("prices need numeric input and output values (USD per million tokens)", "config") from None
        if prices.input < 0 or prices.output < 0:
            raise BudgetError("prices must not be negative", "config")
        return prices


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Ledger:
    def __init__(self, path: Path | None, *, ledger_id: str, prices: Prices | None, total_usd: float | None,
                 prior_spent_usd: float = 0.0, worst_chars_per_token: float = 2.0, overhead_tokens: int = 500):
        if prices is not None and total_usd is None:
            raise BudgetError("a paid model needs a total cost limit", "config")
        if total_usd is not None and (total_usd <= 0 or not math.isfinite(total_usd)):
            raise BudgetError("the total cost limit must be a positive number", "config")
        if worst_chars_per_token <= 0:
            raise BudgetError("worst_chars_per_token must be positive", "config")
        self.path, self.ledger_id, self.prices, self.total_usd = path, ledger_id, prices, total_usd
        self.prior_spent_usd = float(prior_spent_usd)
        self.worst_chars_per_token, self.overhead_tokens = worst_chars_per_token, overhead_tokens
        self.spent_usd = 0.0
        self.entries: list[dict] = []
        self.status = "open"
        if self.total_usd is not None and self.prior_spent_usd >= self.total_usd:
            raise BudgetError(f"earlier runs already spent {self.prior_spent_usd:.4f} USD of the "
                              f"{self.total_usd:.2f} USD limit")
        self.save()

    # -- arithmetic ------------------------------------------------------------------------
    def worst_input_tokens(self, input_chars: int) -> int:
        return math.ceil(input_chars / self.worst_chars_per_token) + self.overhead_tokens

    def cost(self, prompt_tokens: int, completion_tokens: int) -> float:
        if self.prices is None:
            return 0.0
        return (prompt_tokens * self.prices.input + completion_tokens * self.prices.output) / 1e6

    def worst_case(self, input_chars: int, max_output_tokens: int) -> float:
        return self.cost(self.worst_input_tokens(input_chars), max_output_tokens)

    @property
    def remaining_usd(self) -> float | None:
        if self.total_usd is None:
            return None
        return self.total_usd - self.prior_spent_usd - self.spent_usd

    # -- operations ------------------------------------------------------------------------
    def check(self, label: str, input_chars: int, max_output_tokens: int) -> float:
        """Raise unless the worst case of this request fits; return the worst case."""
        worst = self.worst_case(input_chars, max_output_tokens)
        if self.total_usd is not None and worst > self.remaining_usd + 1e-12:
            self.entries.append({"at": _now(), "label": label, "event": "refused", "worst_case_usd": round(worst, 6),
                                 "remaining_usd": round(self.remaining_usd, 6)})
            self.save()
            raise BudgetError(f"{label}: the worst case of {worst:.4f} USD exceeds the remaining "
                              f"{self.remaining_usd:.4f} USD of the {self.total_usd:.2f} USD limit; nothing was sent")
        return worst

    def reserve(self, label: str, worst_case: float) -> int:
        """Book the worst case before the request is sent. If the process dies before
        ``release``, the ledger keeps this upper bound (and stays open, which blocks later runs
        until the owner settles it)."""
        self.spent_usd += worst_case
        self.entries.append({"at": _now(), "label": label, "event": "reserved", "reservation": len(self.entries),
                             "worst_case_usd": round(worst_case, 6)})
        self.save()
        return len(self.entries) - 1

    def release(self, reservation: int):
        """Remove a reservation; the request's actual charges are booked right after."""
        entry = self.entries[reservation]
        if entry.get("event") != "reserved":
            raise BudgetError("not a reservation", "config")
        entry["event"] = "reservation_released"
        self.spent_usd -= entry["worst_case_usd"]
        self.save()

    def charge(self, label: str, *, worst_case: float, prompt_tokens: int | None = None,
               completion_tokens: int | None = None, cached_tokens: int | None = None,
               reasoning_tokens: int | None = None, outcome: str = "completed") -> float:
        """Charge one request. ``outcome``: completed | failed_http (not billed by the provider:
        HTTP error status) | unknown (network failure, may be billed)."""
        if outcome == "failed_http":
            charged, basis = 0.0, "http_error_not_billed"
        elif outcome == "unknown" or prompt_tokens is None or completion_tokens is None:
            charged, basis = worst_case, "worst_case"
        else:
            charged, basis = self.cost(prompt_tokens, completion_tokens), "reported_usage_full_input_price"
        discounted = None
        if (basis.startswith("reported") and self.prices is not None and self.prices.cached_input is not None
                and cached_tokens):
            discounted = ((prompt_tokens - cached_tokens) * self.prices.input + cached_tokens * self.prices.cached_input
                          + completion_tokens * self.prices.output) / 1e6
        self.spent_usd += charged
        self.entries.append({"at": _now(), "label": label, "event": "charge", "outcome": outcome, "basis": basis,
                             "prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens,
                             "cached_tokens": cached_tokens, "reasoning_tokens": reasoning_tokens,
                             "charged_usd": round(charged, 6),
                             "with_cache_discount_usd": None if discounted is None else round(discounted, 6),
                             "worst_case_usd": round(worst_case, 6)})
        self.save()
        return charged

    def close(self, status: str = "closed"):
        self.status = status
        self.save()

    def as_dict(self) -> dict:
        return {"format": FORMAT, "ledger_id": self.ledger_id, "status": self.status, "updated_at": _now(),
                "prices_usd_per_mtok": None if self.prices is None else self.prices.__dict__,
                "total_limit_usd": self.total_usd, "prior_spent_usd": round(self.prior_spent_usd, 6),
                "spent_usd": round(self.spent_usd, 6),
                "remaining_usd": None if self.remaining_usd is None else round(self.remaining_usd, 6),
                "worst_chars_per_token": self.worst_chars_per_token, "entries": self.entries}

    def save(self):
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(self.as_dict(), indent=1) + "\n", encoding="utf-8")
        os.replace(tmp, self.path)


def prior_spent(directory: Path | None, adjustments: Path | None = None, *, exclude: str | None = None) -> dict:
    """Sum the spend of earlier ledgers (``*.json`` under ``directory``, one per run).

    A closed ledger counts with its ``spent_usd``. A ledger that is not closed (the run was
    interrupted before it could close it) counts only if ``adjustments`` names its ledger id
    with the spend the owner read from the provider's usage page; otherwise BudgetError."""
    result = {"ledgers": [], "spent_usd": 0.0}
    if directory is None:
        return result
    known = {}
    if adjustments is not None and Path(adjustments).is_file():
        data = json.loads(Path(adjustments).read_text(encoding="utf-8"))
        known = {a["ledger_id"]: float(a["spent_usd"]) for a in data.get("adjustments", [])}
    seen = set()
    for path in sorted(Path(directory).rglob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            raise BudgetError(f"{path} is not a readable ledger") from None
        if data.get("format") != FORMAT:
            continue
        ledger_id = data.get("ledger_id")
        if ledger_id in seen or ledger_id == exclude:
            continue
        seen.add(ledger_id)
        if data.get("status") == "closed":
            spent = float(data.get("spent_usd") or 0.0)
        elif ledger_id in known:
            spent = known[ledger_id]
        else:
            raise BudgetError(f"ledger {ledger_id} ({path.name}) was not closed; its spend is unknown. Enter the "
                              "amount from the provider's usage page in the adjustments file before any new run")
        result["ledgers"].append({"ledger_id": ledger_id, "status": data.get("status"), "spent_usd": round(spent, 6)})
        result["spent_usd"] += spent
    result["spent_usd"] = round(result["spent_usd"], 6)
    return result
