"""
@file backend/app/agent_engine/restart.py
@description The runs a restart of the backend interrupted (Z4).

A run lives in the process that runs it: when the backend stops (closed,
crashed, updated) the runs it was working on stop with it, but their rows
still say "running". At startup close_interrupted_runs() closes them as
failed, with a note the conversation and the RUN page show: ÆHub restarted
while working on it, ask again to redo it.

They are not resumed by themselves: a run may have been halfway through a
tool with effects (a file written, a message sent), and doing it again
without the user is not safe. A run parked on an approval is not touched:
its state is whole and the approval still resumes it.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Callable, List, Optional

from app.agent_engine.models import AgentRunStatus
from app.core.clock import utc_now

logger = logging.getLogger(__name__)

# The states of a run that only a live process can carry on.
LIVE_STATES = (
    AgentRunStatus.QUEUED.value,
    AgentRunStatus.RUNNING.value,
    AgentRunStatus.RETRYING.value,
    AgentRunStatus.WAITING_TOOL.value,
)

INTERRUPTED = "INTERRUPTED"


def close_interrupted_runs(session_factory: Optional[Callable[[], Any]] = None) -> List[str]:
    """
    Close the runs left in a live state by the previous process; their ids.
    """
    from app.core import db as core_db
    from app.domain.models.runtime_state import AgentRun

    closed: List[str] = []
    # Shown on the RUN page, in the language of the interface.
    error = "Interrupted: ÆHub restarted while the run was working."

    with (session_factory or core_db.SessionLocal)() as db:
        rows = db.query(AgentRun).filter(AgentRun.status.in_(LIVE_STATES)).all()

        for row in rows:
            try:
                snapshot = json.loads(row.input_data or "{}")
            except ValueError:
                snapshot = None

            if isinstance(snapshot, dict):
                snapshot["status"] = AgentRunStatus.FAILED.value
                snapshot["error"] = error
                snapshot["updated_at"] = utc_now().isoformat()
                row.input_data = json.dumps(snapshot, default=str)

            row.status = AgentRunStatus.FAILED.value
            # The conversation shows its own line for it (orchestrator._STOPPED).
            row.result = json.dumps({"status": INTERRUPTED, "run_id": row.id})
            row.error = error
            closed.append(str(row.id))

        db.commit()

    if closed:
        logger.warning("%d run(s) interrupted by the restart were closed.", len(closed))

    return closed


__all__ = ["INTERRUPTED", "LIVE_STATES", "close_interrupted_runs"]
