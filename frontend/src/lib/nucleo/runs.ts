/**
 * @file frontend/src/lib/nucleo/runs.ts
 * @description The runs the Nucleo follows (F2): their live totals next to
 * the per-run limits, and the timeline of each one.
 *
 * GET /api/runs/live gives the runs in progress, their totals and the
 * limits; `model.called` and `tool.completed` then carry the run totals
 * live, so the meters move without polling. Pure functions, like engine.ts.
 *
 * Z2: what a run is (runTypes.ts), how it is shown (runMeters.ts) and the
 * saved runs (runHistory.ts) are next to it; here is how the runs follow
 * the events.
 */
import { catalog, type Lang } from "@/lib/i18n";
import {
    EMPTY_USAGE,
    ENDED,
    type LiveRunView,
    type LiveView,
    type RunsState,
    type RunStatus,
    type RunUsage,
    type Step,
    toEstimate,
    toPlan,
    toUsage,
    type TrackedRun,
} from "@/lib/nucleo/runTypes";
import type { EngineEvent } from "./engine";
import { describe } from "./engineLog";
import { parseTime } from "@/lib/time";

// Finished runs stay on screen for their timeline, up to this many runs.
export const RUNS_KEPT = 8;
export const STEPS_KEPT = 120;

export const initialRuns: RunsState = {
    runs: [],
    limits: null,
    halted: false,
    haltReason: null,
    nextId: 1,
};

export const isEnded = (run: TrackedRun) => ENDED.has(run.status);
export const canStop = (run: TrackedRun) => run.status === "running" || run.status === "waiting";

export const STATUS_LABELS = catalog<Record<RunStatus, string>>("runs.STATUS_LABELS", {
    en: {
        running: "running",
        waiting: "waiting for approval",
        cancelling: "stopping",
        completed: "completed",
        cancelled: "stopped",
        failed: "interrupted",
        finished: "finished",
    },
    it: {
        running: "in corso",
        waiting: "attende approvazione",
        cancelling: "si sta fermando",
        completed: "completata",
        cancelled: "fermata",
        failed: "interrotta",
        finished: "finita",
    },
});

/** Run totals from an event's details, when it carries them. */
export const usageOf = (event: EngineEvent): RunUsage | null => toUsage(event.details?.usage);

// Backend timestamps are naive UTC.
function timeOf(timestamp: string | undefined, fallback: number): number {
    if (!timestamp) {
        return fallback;
    }
    const parsed = parseTime(timestamp);
    return Number.isNaN(parsed) ? fallback : parsed;
}

function statusAfter(event: EngineEvent, current: RunStatus): RunStatus {
    switch (event.event_type) {
        case "run.completed":
            return "completed";
        case "run.cancelled":
            return "cancelled";
        case "run.limit_exceeded":
        case "budget.exceeded":
        case "run.failed":
        case "checker.failed":
            return "failed";
        case "tool.approval_required":
            return "waiting";
        case "run.started":
        case "model.called":
        case "tool.proposed":
        case "tool.completed":
            // A resumed run works again; a stopping one keeps stopping.
            return current === "cancelling" || ENDED.has(current) ? current : "running";
        default:
            return current;
    }
}

function newRun(id: string, at: number, parentId: string | null = null): TrackedRun {
    return {
        id,
        parentId,
        task: null,
        status: "running",
        usage: EMPTY_USAGE,
        usageAt: at,
        startedAt: at,
        endedAt: null,
        steps: [],
        plan: [],
    };
}

/** Keep the live runs and the most recent finished ones. */
function trim(runs: TrackedRun[]): TrackedRun[] {
    if (runs.length <= RUNS_KEPT) {
        return runs;
    }
    let extra = runs.length - RUNS_KEPT;
    return runs.filter((run) => {
        if (extra > 0 && isEnded(run)) {
            extra -= 1;
            return false;
        }
        return true;
    });
}

function upsert(
    runs: TrackedRun[],
    id: string,
    change: (run: TrackedRun) => TrackedRun,
    create: () => TrackedRun
) {
    const index = runs.findIndex((run) => run.id === id);
    if (index === -1) {
        return trim([...runs, change(create())]);
    }
    const next = runs.slice();
    next[index] = change(runs[index]);
    return next;
}

function withStep(run: TrackedRun, step: Step): TrackedRun {
    const steps = [...run.steps, step];
    return {
        ...run,
        steps: steps.length > STEPS_KEPT ? steps.slice(steps.length - STEPS_KEPT) : steps,
    };
}

export type RunsAction =
    | { type: "live"; view: LiveView; now: number }
    | { type: "event"; event: EngineEvent; now: number; lang?: Lang }
    | { type: "runState"; runId: string; state: string; now: number }
    | { type: "cancelling"; runId: string }
    | { type: "halt"; halted: boolean; reason?: string | null };

export function runsReducer(state: RunsState, action: RunsAction): RunsState {
    switch (action.type) {
        case "halt":
            return {
                ...state,
                halted: action.halted,
                haltReason: action.halted ? (action.reason ?? null) : null,
            };

        case "cancelling":
            return {
                ...state,
                runs: state.runs.map((run) =>
                    run.id === action.runId && canStop(run) ? { ...run, status: "cancelling" } : run
                ),
            };

        case "runState": {
            const { runId, now } = action;
            if (!state.runs.some((run) => run.id === runId)) {
                return state;
            }
            return {
                ...state,
                runs: state.runs.map((run) => {
                    if (run.id !== runId || isEnded(run)) {
                        return run;
                    }
                    if (action.state === "awaiting_approval") {
                        return { ...run, status: "waiting" };
                    }
                    if (action.state === "done" || action.state === "failed") {
                        return {
                            ...run,
                            status:
                                run.status === "cancelling"
                                    ? "cancelled"
                                    : action.state === "failed"
                                      ? "failed"
                                      : "finished",
                            endedAt: now,
                        };
                    }
                    return run.status === "waiting"
                        ? { ...run, status: "running", usageAt: now }
                        : run;
                }),
            };
        }

        case "live": {
            const { view, now } = action;
            const live = new Map(view.runs.map((run) => [run.run_id, run]));
            let runs = state.runs.map((run) => {
                const seen = live.get(run.id);
                if (seen) {
                    if (isEnded(run) && run.status !== "finished") return run;
                    return {
                        ...run,
                        parentId: seen.parent_run_id ?? run.parentId,
                        task: seen.task ?? run.task,
                        plan: seen.plan?.length ? seen.plan : (run.plan ?? []),
                        estimate: seen.estimate ?? run.estimate ?? null,
                        usage: seen.usage,
                        usageAt: now,
                        status: seen.cancelling ? "cancelling" : "running",
                    } satisfies TrackedRun;
                }
                // A run parked on an approval is not live, and an ended one stays ended.
                if (run.status === "running" || run.status === "cancelling") {
                    return {
                        ...run,
                        status: run.status === "cancelling" ? "cancelled" : "finished",
                        endedAt: now,
                    } satisfies TrackedRun;
                }
                return run;
            });
            for (const seen of view.runs) {
                if (!runs.some((run) => run.id === seen.run_id)) {
                    const startedAt = timeOf(seen.started_at, now);
                    runs.push({
                        ...newRun(seen.run_id, startedAt, seen.parent_run_id ?? null),
                        task: seen.task ?? null,
                        plan: seen.plan ?? [],
                        estimate: seen.estimate ?? null,
                        usage: seen.usage,
                        usageAt: now,
                        status: seen.cancelling ? "cancelling" : "running",
                    });
                }
            }
            runs = trim(runs);
            return {
                ...state,
                runs,
                limits: view.limits,
                halted: view.halted,
                haltReason: view.halt_reason,
            };
        }

        case "event": {
            const { event, now } = action;
            const at = timeOf(event.timestamp, now);
            const line = describe(event, action.lang);
            const usage = usageOf(event);
            let nextId = state.nextId;
            const step = (): Step => ({
                id: nextId++,
                at,
                name: line.name,
                detail: line.detail,
                kind: line.kind,
                total:
                    usage?.cost ??
                    (event.event_type === "run.completed" && event.cost != null
                        ? event.cost
                        : undefined),
            });

            let runs = upsert(
                state.runs,
                event.run_id,
                (run) => {
                    const status = statusAfter(event, run.status);
                    const ended = ENDED.has(status) && !ENDED.has(run.status);
                    const plan =
                        event.event_type === "plan.updated" ? toPlan(event.details?.steps) : null;
                    const estimate =
                        event.event_type === "plan.updated"
                            ? toEstimate(event.details?.estimate)
                            : null;
                    return withStep(
                        {
                            ...run,
                            parentId: event.parent_run_id ?? run.parentId,
                            status,
                            usage:
                                usage ??
                                (event.event_type === "run.completed" && event.cost != null
                                    ? { ...run.usage, cost: event.cost }
                                    : run.usage),
                            usageAt: usage ? now : run.usageAt,
                            endedAt: ended ? at : run.endedAt,
                            plan: plan ?? run.plan ?? [],
                            estimate: estimate ?? run.estimate ?? null,
                        },
                        step()
                    );
                },
                () => newRun(event.run_id, at, event.parent_run_id ?? null)
            );

            // A subagent's start and end also mark its parent's timeline.
            const parentId = event.parent_run_id;
            if (
                parentId &&
                event.event_type.startsWith("subagent.") &&
                runs.some((run) => run.id === parentId)
            ) {
                runs = runs.map((run) => (run.id === parentId ? withStep(run, step()) : run));
            }

            return { ...state, runs, nextId };
        }
    }
}

/** The runs to show, live ones first, each group newest first; subagents follow their parent. */
export function ordered(runs: TrackedRun[]): TrackedRun[] {
    const ids = new Set(runs.map((run) => run.id));
    const roots = runs.filter((run) => !run.parentId || !ids.has(run.parentId));
    const byStart = (a: TrackedRun, b: TrackedRun) => b.startedAt - a.startedAt;
    const sorted = [
        ...roots.filter((run) => !isEnded(run)).sort(byStart),
        ...roots.filter(isEnded).sort(byStart),
    ];
    return sorted.flatMap((root) => [
        root,
        ...runs.filter((run) => run.parentId === root.id).sort(byStart),
    ]);
}

export const liveCount = (state: RunsState) => state.runs.filter((run) => !isEnded(run)).length;

/** A live run of GET /api/runs/live, for the same meters as the Nucleo. */
export function trackedFromLive(view: LiveRunView, now: number): TrackedRun {
    return {
        ...newRun(view.run_id, timeOf(view.started_at, now), view.parent_run_id ?? null),
        task: view.task ?? null,
        usage: view.usage,
        usageAt: now,
        status: view.cancelling ? "cancelling" : "running",
    };
}

/** One recorded run rebuilt from its events (GET /api/runs/{id}/events). */
export function replay(runId: string, events: EngineEvent[], lang: Lang = "en"): TrackedRun | null {
    const state = events.reduce(
        (current, event) =>
            runsReducer(current, { type: "event", event, now: timeOf(event.timestamp, 0), lang }),
        initialRuns
    );
    return state.runs.find((run) => run.id === runId) ?? null;
}
