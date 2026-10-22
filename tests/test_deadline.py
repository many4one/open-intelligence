"""Focused POSIX ownership/rollback regressions; no new analytical capability."""

from pathlib import Path
import signal
import time

import pytest

from open_intelligence.runtime import runner
from open_intelligence.runtime.definition import define_run, local_policy
from open_intelligence.runtime.records import Outcome

REPOSITORY = Path(__file__).resolve().parents[1]
STOP_SIGNALS = {signal.SIGALRM, signal.SIGINT}


@pytest.fixture
def caller_state():
    """Keep deliberate timer/signal faults from escaping into other tests."""
    get_timer, set_timer = signal.getitimer, signal.setitimer
    set_handler, set_mask = signal.signal, signal.pthread_sigmask
    pending, wait = signal.sigpending, signal.sigwait
    original_timer = get_timer(signal.ITIMER_REAL)
    original_mask = set_mask(signal.SIG_BLOCK, set())
    if any(original_timer) or original_mask.intersection(STOP_SIGNALS):
        pytest.skip("timer regressions need the supported exclusive signal context")
    original_handlers = {sig: signal.getsignal(sig) for sig in STOP_SIGNALS}
    calls = []
    for sig in STOP_SIGNALS:
        set_handler(sig, lambda signum, frame: calls.append(signum))
    handlers = {sig: signal.getsignal(sig) for sig in STOP_SIGNALS}
    state = (handlers, original_mask, calls)
    try:
        yield state
    finally:
        # Use saved real functions even when a test injects a failing signal API.
        set_mask(signal.SIG_BLOCK, STOP_SIGNALS)
        set_timer(signal.ITIMER_REAL, 0)
        for sig in STOP_SIGNALS:
            if sig in pending():
                wait({sig})
            set_handler(sig, original_handlers[sig])
        set_mask(signal.SIG_SETMASK, original_mask)


def assert_released(caller_state):
    handlers, mask, calls = caller_state
    assert signal.getitimer(signal.ITIMER_REAL) == (0.0, 0.0)
    assert {sig: signal.getsignal(sig) for sig in STOP_SIGNALS} == handlers
    assert signal.pthread_sigmask(signal.SIG_BLOCK, set()) == mask
    assert not signal.sigpending().intersection(STOP_SIGNALS)
    assert calls == []


def definition():
    return define_run(REPOSITORY, actor="pytest-deadline-harness",
                      authorization_basis="explicit local timer regression grant/v1")


def execute(d, **kwargs):
    policy = local_policy(d)
    return runner.run(d, policy_provider=lambda _: policy, **kwargs)


@pytest.mark.parametrize("timer", [(120.0, 0.0), (120.0, 7.0), (0.0, 7.0)])
def test_ac01_ac13_preflight_refuses_both_fields_of_existing_timer(caller_state, monkeypatch, timer):
    # The interval-only tuple is a controlled API snapshot; Linux normally zeros
    # both fields for a disabled timer. Neither field may be silently ignored.
    d = definition()
    monkeypatch.setattr(signal, "getitimer", lambda which: timer)
    def forbidden(*args, **kwargs):
        pytest.fail("refusal must not change handlers/timer or acquire a source")
    monkeypatch.setattr(signal, "setitimer", forbidden)
    monkeypatch.setattr(signal, "signal", forbidden)
    monkeypatch.setattr(runner.sources, "acquire_local", forbidden)
    with pytest.raises(runner.PreflightRefusal) as info:
        execute(d)
    assert "exclusive local wall-clock enforcement unavailable" in info.value.reasons
    assert not info.value.analytical_execution_started


@pytest.mark.parametrize("interval", [0.0, 7.0])
def test_ac13_deadline_refuses_live_caller_timer_without_resetting_it(caller_state, interval):
    handlers, mask, calls = caller_state
    signal.setitimer(signal.ITIMER_REAL, 120, interval)
    with pytest.raises(runner.Stop) as info:
        with runner.deadline(60):
            pytest.fail("an existing timer cannot be suspended for this Run")
    assert info.value.outcome == Outcome.FAILED
    remaining, actual_interval = signal.getitimer(signal.ITIMER_REAL)
    assert 119 < remaining <= 120 and actual_interval == interval
    assert {sig: signal.getsignal(sig) for sig in STOP_SIGNALS} == handlers
    assert signal.pthread_sigmask(signal.SIG_BLOCK, set()) == mask and calls == []


@pytest.mark.parametrize("signum,pending", [
    (signal.SIGALRM, False), (signal.SIGINT, False),
    (signal.SIGALRM, True), (signal.SIGINT, True),
])
def test_ac01_ac13_preflight_preserves_blocked_or_pending_caller_signals(caller_state, signum, pending):
    signal.pthread_sigmask(signal.SIG_BLOCK, {signum})
    if pending:
        signal.raise_signal(signum)
    mask = signal.pthread_sigmask(signal.SIG_BLOCK, set())
    with pytest.raises(runner.PreflightRefusal):
        execute(definition())
    assert signal.pthread_sigmask(signal.SIG_BLOCK, set()) == mask
    assert (signum in signal.sigpending()) is pending
    assert signal.getitimer(signal.ITIMER_REAL) == (0.0, 0.0)
    assert {sig: signal.getsignal(sig) for sig in STOP_SIGNALS} == caller_state[0]


def test_ac13_deadline_releases_timer_after_normal_exit_and_body_exception(caller_state):
    with runner.deadline(60):
        remaining, interval = signal.getitimer(signal.ITIMER_REAL)
        assert 0 < remaining <= 60 and interval == 0
    assert_released(caller_state)
    failure = ValueError("controlled caller exception")
    with pytest.raises(ValueError) as info:
        with runner.deadline(60):
            raise failure
    assert info.value is failure
    assert_released(caller_state)


@pytest.mark.parametrize("fault", ["setup-mask", "entry-query", "alarm-handler", "interrupt-handler", "arm-before", "arm-after"])
def test_ac13_setup_failure_rolls_back_and_retains_run_provenance(caller_state, monkeypatch, fault):
    real_signal, real_timer = signal.signal, signal.setitimer
    real_mask, real_query = signal.pthread_sigmask, signal.getitimer
    failed = False
    def mask(how, signals):
        nonlocal failed
        if not failed and fault == "setup-mask" and how == signal.SIG_BLOCK and STOP_SIGNALS.issubset(signals):
            failed = True
            raise OSError("controlled signal-mask setup fault")
        return real_mask(how, signals)
    def query(which):
        nonlocal failed
        if (not failed and fault == "entry-query"
                and STOP_SIGNALS.issubset(real_mask(signal.SIG_BLOCK, set()))):
            failed = True
            raise OSError("controlled protected timer-query fault")
        return real_query(which)
    def install(signum, handler):
        nonlocal failed
        target = signal.SIGALRM if fault == "alarm-handler" else signal.SIGINT
        if not failed and fault.endswith("handler") and signum == target:
            failed = True
            raise OSError("controlled handler installation fault")
        return real_signal(signum, handler)
    def arm(which, seconds, interval=0.0):
        nonlocal failed
        if not failed and fault.startswith("arm-") and seconds > 0:
            failed = True
            if fault == "arm-after":
                real_timer(which, seconds, interval)
            raise OSError("controlled timer arming fault")
        return real_timer(which, seconds, interval)
    monkeypatch.setattr(signal, "signal", install)
    monkeypatch.setattr(signal, "setitimer", arm)
    monkeypatch.setattr(signal, "pthread_sigmask", mask)
    monkeypatch.setattr(signal, "getitimer", query)
    d = definition()
    result = execute(d)
    assert failed and result.outcome == Outcome.FAILED and not result.fulfilled
    assert result.violations == ("local deadline setup failed",)
    assert all(step.status == "NEVER_EXECUTED" and not step.attempts for step in result.steps)
    assert result.policy_history and result.definition_fingerprint == d.fingerprint
    assert result.usage.input_sources == result.usage.adapter_invocations == 0
    assert result.usage.retained_bytes == len(result.journal_bytes()) <= d.limits.retained_bytes
    assert_released(caller_state)


def test_ac13_timer_installed_after_preflight_is_preserved_and_run_refused(caller_state):
    armed = False
    def clock():
        nonlocal armed
        if not armed:
            armed = True
            signal.setitimer(signal.ITIMER_REAL, 120, 7)
        return 0.0
    d = definition()
    result = execute(d, clock=clock)
    assert result.outcome == Outcome.FAILED and not result.fulfilled
    assert result.violations == ("exclusive local wall-clock enforcement unavailable",)
    assert all(not step.attempts for step in result.steps)
    assert result.usage.adapter_invocations == result.usage.input_sources == 0
    assert result.policy_history and result.usage.retained_bytes == len(result.journal_bytes())
    remaining, interval = signal.getitimer(signal.ITIMER_REAL)
    assert 119 < remaining <= 120 and interval == 7
    assert {sig: signal.getsignal(sig) for sig in STOP_SIGNALS} == caller_state[0]


def test_ac13_conflict_at_atomic_arm_restores_complete_timer_tuple(caller_state, monkeypatch):
    real_timer = signal.setitimer
    displaced = None
    def arm(which, seconds, interval=0.0):
        nonlocal displaced
        if displaced is None and seconds > 0:
            real_timer(which, 120, 7)
            displaced = real_timer(which, seconds, interval)
            return displaced
        return real_timer(which, seconds, interval)
    monkeypatch.setattr(signal, "setitimer", arm)
    with pytest.raises(runner.Stop) as info:
        with runner.deadline(60):
            pytest.fail("a conflicting timer must prevent execution")
    assert info.value.outcome == Outcome.FAILED
    remaining, interval = signal.getitimer(signal.ITIMER_REAL)
    assert displaced[0] - 1 < remaining <= displaced[0] and interval == displaced[1] == 7
    assert {sig: signal.getsignal(sig) for sig in STOP_SIGNALS} == caller_state[0]
    assert signal.pthread_sigmask(signal.SIG_BLOCK, set()) == caller_state[1]


@pytest.mark.parametrize("signum,outcome", [(signal.SIGALRM, Outcome.BUDGET_EXHAUSTED),
                                           (signal.SIGINT, Outcome.CANCELLED)])
def test_ac13_pending_run_signal_is_consumed_before_caller_handler_restore(caller_state, signum, outcome):
    with pytest.raises(runner.Stop) as info:
        with runner.deadline(60):
            signal.pthread_sigmask(signal.SIG_BLOCK, {signum})
            signal.raise_signal(signum)
            assert signum in signal.sigpending()
    assert info.value.outcome == outcome
    assert_released(caller_state)


@pytest.mark.parametrize("failure", [ValueError("controlled body failure"),
                                     runner.Stop(Outcome.CANCELLED, "already cancelled")])
def test_ac13_pending_alarm_does_not_replace_existing_body_exception(caller_state, failure):
    with pytest.raises(type(failure)) as info:
        with runner.deadline(60):
            signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGALRM})
            signal.raise_signal(signal.SIGALRM)
            raise failure
    assert info.value is failure
    assert_released(caller_state)


def test_ac13_cleanup_disarm_failure_cancels_timer_and_retains_completed_work(caller_state, monkeypatch):
    real_timer = signal.setitimer
    failed = False
    def disarm(which, seconds, interval=0.0):
        nonlocal failed
        if not failed and seconds == 0:
            failed = True
            raise OSError("controlled disarm fault")
        return real_timer(which, seconds, interval)
    monkeypatch.setattr(signal, "setitimer", disarm)
    d = definition()
    result = execute(d)
    assert failed and result.outcome == Outcome.FAILED and not result.fulfilled
    assert result.violations == ("local deadline cleanup failed",)
    assert all(step.status == "SUCCESS" and step.attempts for step in result.steps)
    assert result.artifact("admit-a").claim and result.artifact("admit-b").claim
    assert result.artifact("compare")["interpretation"]
    assert result.usage.adapter_invocations == 3 and result.usage.retries == 0
    assert result.usage.retained_bytes == len(result.journal_bytes()) <= d.limits.retained_bytes
    assert_released(caller_state)


@pytest.mark.parametrize("which", [signal.ITIMER_VIRTUAL, signal.ITIMER_PROF])
def test_ac13_deadline_leaves_other_posix_timers_untouched(caller_state, which):
    previous = signal.getitimer(which)
    if any(previous):
        pytest.skip("do not replace the test runner's CPU timer")
    signal.setitimer(which, 120, 7)
    # CPU timers can round upward to the kernel's scheduler tick.
    initial_remaining, initial_interval = signal.getitimer(which)
    try:
        with runner.deadline(60):
            assert initial_remaining - 1 < signal.getitimer(which)[0] <= initial_remaining
        remaining, interval = signal.getitimer(which)
        assert initial_remaining - 1 < remaining <= initial_remaining and interval == initial_interval
        assert_released(caller_state)
    finally:
        signal.setitimer(which, *previous)


def test_ac13_real_timeout_restores_caller_handlers_timer_and_mask(caller_state):
    with pytest.raises(runner.Stop) as info:
        with runner.deadline(0.02):
            time.sleep(1)
            pytest.fail("the real timer must interrupt blocking work")
    assert info.value.outcome == Outcome.BUDGET_EXHAUSTED
    assert_released(caller_state)
