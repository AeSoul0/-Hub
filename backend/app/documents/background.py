"""
@file backend/app/documents/background.py
@description Background indexing of the documents, with its progress (Z7,
ADR-069).

A large folder takes minutes to index. Instead of a request that waits for
it, one indexing job per workspace runs in a thread of the backend:
- `start` begins one (or returns the one already running);
- `status` says where it is: files examined out of the total, the file
  being read, and at the end the sync report;
- `cancel` stops it after the current file; the files left are pending and
  the next sync picks them up.

The document search of the agent does not wait for a job: it searches what
is indexed and says how far the indexing is, and when its own short sync
leaves files pending it starts a job for them.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional

from app.core.clock import utc_now
from app.documents.index import DocumentIndex

logger = logging.getLogger(__name__)

IDLE, RUNNING, DONE, FAILED, CANCELLED = "idle", "running", "done", "failed", "cancelled"


@dataclass
class IndexJob:
    workspace_id: str
    state: str = IDLE
    done: int = 0
    total: int = 0
    current: Optional[str] = None
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    report: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    cancel: threading.Event = field(default_factory=threading.Event, repr=False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "state": self.state,
            "done": self.done,
            "total": self.total,
            "current": self.current,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "report": self.report,
            "error": self.error,
        }


_jobs: Dict[str, IndexJob] = {}
_lock = threading.Lock()


def status(workspace_id: str) -> IndexJob:
    with _lock:
        return _jobs.get(workspace_id) or IndexJob(workspace_id)


def running(workspace_id: str) -> bool:
    return status(workspace_id).state == RUNNING


def _run(job: IndexJob, index_factory: Callable[[str], DocumentIndex]) -> None:
    def progress(done: int, total: int, path: str) -> None:
        job.done, job.total, job.current = done, total, path

    try:
        report = index_factory(job.workspace_id).sync(progress=progress, cancel=job.cancel)
        job.report = report.to_dict()
        job.done = job.total
        job.state = CANCELLED if job.cancel.is_set() else DONE
    except Exception as error:  # noqa: BLE001 - the page shows it; the next start retries.
        logger.exception("Background indexing failed for workspace %s", job.workspace_id)
        job.error = type(error).__name__
        job.state = FAILED
    finally:
        job.current = None
        job.finished_at = utc_now().isoformat()


def start(
    workspace_id: str,
    index_factory: Callable[[str], DocumentIndex] = lambda workspace: DocumentIndex(
        workspace_id=workspace
    ),
) -> IndexJob:
    """Start indexing in the background, or return the job already running."""
    with _lock:
        job = _jobs.get(workspace_id)
        if job is not None and job.state == RUNNING:
            return job
        job = IndexJob(workspace_id, state=RUNNING, started_at=utc_now().isoformat())
        _jobs[workspace_id] = job

    threading.Thread(
        target=_run, args=(job, index_factory), name="document-index", daemon=True
    ).start()
    return job


def cancel(workspace_id: str) -> IndexJob:
    """Stop the running job after the current file."""
    job = status(workspace_id)
    job.cancel.set()
    return job


def reset() -> None:
    """Forget every job (tests)."""
    with _lock:
        _jobs.clear()
