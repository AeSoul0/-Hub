"""
@file backend/app/agent_engine/events.py
@description Run events: the flight recorder (JSONL) and the live events of the Nucleo.
"""
import asyncio
import json
import logging
import os
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.agent_engine.timings import note_event
from app.core.clock import utc_now

# Every dispatched event is also pushed live (F1): the Nucleo shows the
# engine at work. Delivery is best effort and never slows a run.
LIVE_EVENT_TYPE = "engine.event"
LIVE_TIMEOUT_SECONDS = 0.5
_live_tasks: set[asyncio.Task[Any]] = set()


logger = logging.getLogger(__name__)


def broadcast(event: "RunEvent") -> None:
    """
    Publish `event` to its session and workspace channels without waiting.

    Outside an event loop (a script, a sync test) there is nobody listening
    live, so nothing is sent.
    """
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return

    async def send() -> None:
        try:
            from app.core.event_bus import event_bus

            await asyncio.wait_for(
                event_bus.publish(
                    event.session_id,
                    LIVE_EVENT_TYPE,
                    event.model_dump(),
                    workspace_id=event.workspace_id,
                ),
                timeout=LIVE_TIMEOUT_SECONDS,
            )
        except Exception as exc:  # noqa: BLE001 - live events are best effort and never affect a run
            logger.debug("Live event not delivered: %s", exc)
            pass

    task = loop.create_task(send())
    _live_tasks.add(task)
    task.add_done_callback(_live_tasks.discard)


# Updated RunEvent schema based on Phase 9 requirements
class RunEvent(BaseModel):
    """One event of a run, as written to the flight recorder."""
    event_type: str
    run_id: str
    parent_run_id: Optional[str] = None
    session_id: str
    workspace_id: str
    task_id: Optional[str] = None
    attempt: Optional[int] = None
    timestamp: str = Field(default_factory=lambda: utc_now().isoformat())
    latency: Optional[float] = None
    tokens: Optional[int] = None
    cost: Optional[float] = None
    model: Optional[str] = None
    provider: Optional[str] = None
    role: Optional[str] = None
    tool: Optional[str] = None
    risk: Optional[str] = None
    details: Dict[str, Any] = Field(default_factory=dict)

FLIGHT_RECORDER_FILE = os.getenv("AEHUB_FLIGHT_RECORDER_PATH", "flight_recorder.jsonl")

class EventDispatcher:
    """
    Phase 9 Agent Flight Recorder.
    Writes structured events to a JSONL log for full run reconstructability.
    """
    
    _instance: Optional["EventDispatcher"] = None
    
    def __new__(cls) -> "EventDispatcher":  # noqa: PYI034 - a singleton: the one instance, not a new Self
        """One dispatcher per process."""
        if cls._instance is None:
            cls._instance = super(EventDispatcher, cls).__new__(cls)
        return cls._instance

    def dispatch(self, 
                 event_type: str, 
                 run_id: str, 
                 session_id: str,
                 workspace_id: str,
                 **kwargs: Any) -> RunEvent:
                 
        """Append the event to the flight recorder (JSONL) and publish it live."""
        event = RunEvent(
            event_type=event_type,
            run_id=run_id,
            session_id=session_id,
            workspace_id=workspace_id,
            **kwargs
        )
        
        # Append to jsonl flight recorder
        with open(FLIGHT_RECORDER_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(event.model_dump()) + "\n")

        broadcast(event)
        # The command's clock (Z1): what the user sees, and the class of the command.
        note_event(event_type, event.tool)

        return event

    def get_events_for_run(
        self,
        run_id: str,
        include_children: bool = False,
    ) -> List[RunEvent]:
        """
        Events of one run in order; with `include_children`, also the
        announcements of its subagents (the run timeline, F2). A damaged
        line is skipped.
        """
        events = []
        if os.path.exists(FLIGHT_RECORDER_FILE):
            with open(FLIGHT_RECORDER_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    try:
                        data = json.loads(line)
                        if not isinstance(data, dict):
                            continue
                        if data.get("run_id") == run_id or (
                            include_children and data.get("parent_run_id") == run_id
                        ):
                            events.append(RunEvent(**data))
                    except ValueError:
                        continue
        return events
