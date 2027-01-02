"""Long checks of the Redaktion as background jobs with a progress page (C1.0a).

A preflight or export can take most of a minute (a Verlauf is computed again). The form starts a job
and is answered at once with a page that shows how far it has come and reloads itself (an HTML refresh,
no script). The job runs in a thread with its own stores, built from the Redaktion's configuration like
every request; nothing is shared with a request but the result.

Jobs live only in this process (one Redaktion, one operator, one session). A job id is no permission:
the page that shows it runs behind the same guard, and the result is what the stores decided.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import secrets
import threading
import time

from open_intelligence.data import sqlite_busy

KEEP_SECONDS = 3600
MAX_JOBS = 50


@dataclass
class Job:
    id: str
    kind: str              # "preflight" or "export"
    slug: str
    purpose: str
    version: int
    started: float = field(default_factory=time.monotonic)
    step: str = "wird gestartet"
    done: int = 0
    total: int = 0
    finished: float | None = None
    result: dict | None = None
    error: Exception | None = None
    obstacles: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)   # said with the result (e.g. the same file stored before)

    @property
    def running(self) -> bool:
        return self.finished is None

    @property
    def seconds(self) -> int:
        return int((self.finished or time.monotonic()) - self.started)


class Jobs:
    def __init__(self):
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def start(self, kind: str, slug: str, purpose: str, version: int, work) -> Job:
        """Run ``work(progress)`` in a thread; at most one running job per article."""
        with self._lock:
            self._prune()
            if any(j.running and j.slug == slug for j in self._jobs.values()):
                raise RuntimeError("für diesen Artikel läuft schon eine Prüfung; bitte warten")
            job = Job(secrets.token_urlsafe(12), kind, slug, purpose, version)
            self._jobs[job.id] = job

        def progress(step: str, done: int, total: int):
            job.step, job.done, job.total = step, done, total

        def run():
            try:
                # The job is one call of its own: a busy database is worded by what the job had stored by then,
                # and the error carries that to the page that shows it (data.sqlite_busy, #198 4.11).
                with sqlite_busy.call():
                    job.result = work(progress)
            except Exception as error:  # noqa: BLE001 - every failure is reported on the job page
                job.error = error
            finally:
                job.finished = time.monotonic()
        threading.Thread(target=run, name=f"redaktion-{kind}-{slug}", daemon=True).start()
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def running(self, slug: str) -> Job | None:
        """The job that is running for ``slug`` now, if any."""
        with self._lock:
            return next((j for j in self._jobs.values() if j.running and j.slug == slug), None)

    def any_running(self) -> bool:
        with self._lock:
            return any(j.running for j in self._jobs.values())

    def last(self, slug: str) -> Job | None:
        """The job for ``slug`` that ended last, if this process still knows one (``KEEP_SECONDS``)."""
        with self._lock:
            return max((j for j in self._jobs.values() if not j.running and j.slug == slug),
                       key=lambda j: j.finished, default=None)

    def _prune(self):
        now = time.monotonic()
        for job_id, job in list(self._jobs.items()):
            if job.finished and now - job.finished > KEEP_SECONDS:
                del self._jobs[job_id]
        while len(self._jobs) >= MAX_JOBS:
            oldest = min((j for j in self._jobs.values() if not j.running), key=lambda j: j.started, default=None)
            if oldest is None:
                raise RuntimeError("zu viele laufende Prüfungen")
            del self._jobs[oldest.id]
