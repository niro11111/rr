"""Mission + workflow worker.

Run standalone:   python -m nexus.workers.runner
Or in-process:    NEXUS_INPROCESS_WORKER=true (default in development)
"""

from __future__ import annotations

import logging
import signal
import threading
import time

from nexus import db as dbmod
from nexus.config import get_settings

# Register job handlers
from nexus.core import (
    jobs,
    orchestrator,  # noqa: F401
)
from nexus.integrations import service as _integrations  # noqa: F401  (job handlers)
from nexus.services import autoflow

log = logging.getLogger("nexus.worker")


class Worker:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []

    def start(self) -> None:
        self._threads = [
            threading.Thread(target=self._job_loop, name="nexus-jobs", daemon=True),
            threading.Thread(target=self._scheduler_loop, name="nexus-scheduler", daemon=True),
        ]
        for t in self._threads:
            t.start()
        log.info("worker started (%s)", jobs.WORKER_ID)

    def stop(self, timeout: float = 5) -> None:
        self._stop.set()
        for t in self._threads:
            t.join(timeout)

    def _job_loop(self) -> None:
        s = get_settings()
        with dbmod.SessionLocal() as db:
            jobs.recover_stale(db)
        while not self._stop.is_set():
            try:
                worked = jobs.run_one()
            except Exception:
                log.exception("job loop error")
                worked = False
            if not worked:
                self._stop.wait(s.worker_poll_s)

    def _scheduler_loop(self) -> None:
        s = get_settings()
        while not self._stop.is_set():
            try:
                with dbmod.SessionLocal() as db:
                    autoflow.scheduler_tick(db)
            except Exception:
                log.exception("scheduler error")
            self._stop.wait(s.scheduler_poll_s)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    from nexus import migrate, observability

    observability.init("worker")
    migrate.upgrade()
    w = Worker()
    w.start()
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    while not stop.is_set():
        time.sleep(0.5)
    w.stop()


if __name__ == "__main__":
    main()
