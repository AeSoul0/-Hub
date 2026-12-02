/**
 * @file frontend/src/lib/nucleo/runTypes.ts
 * @description What a run is on screen: its totals against the limits, its
 * plan (N7), its steps and its status, as the live events and GET
 * /api/runs/live give them.
 */
import type { LogKind } from "./engine";
import type { Schemas } from "@/lib/api/types";

export type RunUsage = Schemas["RunUsage"];

export type RunLimits = Schemas["RunLimitsView"];

export type PlanStep = Schemas["PlanStep"];

export type PlanEstimate = Schemas["PlanEstimate"];

/** The estimate of a long task from an event (Z4), or null. */
export function toEstimate(value: unknown): PlanEstimate | null {
    if (!value || typeof value !== "object") {
        return null;
    }
    const raw = value as Record<string, unknown>;
    const cost = Number(raw.cost_usd);
    const seconds = Number(raw.seconds);
    if (!Number.isFinite(cost) || !Number.isFinite(seconds)) {
        return null;
    }
    return { cost_usd: cost, seconds, steps: Number(raw.steps) || 0 };
}

/** The steps of a plan from an event or a view, without anything else. */
export function toPlan(value: unknown): PlanStep[] | null {
    if (!Array.isArray(value)) {
        return null;
    }
    const statuses = ["pending", "doing", "done", "failed", "skipped"];
    return value
        .filter(
            (step): step is Record<string, unknown> => Boolean(step) && typeof step === "object"
        )
        .map((step) => ({
            text: String(step.text ?? ""),
            status: (statuses.includes(String(step.status))
                ? String(step.status)
                : "pending") as PlanStep["status"],
            note: typeof step.note === "string" ? step.note : "",
        }));
}

export type LiveRunView = Schemas["LiveRun"];

export type LiveView = Schemas["LiveView"];

export type RunStatus =
    "running" | "waiting" | "cancelling" | "completed" | "cancelled" | "failed" | "finished";

export interface Step {
    id: number;
    at: number;
    name: string;
    detail: string;
    kind: LogKind;
    /** The run's total cost after this step, when the event carries it. */
    total?: number;
}

export interface TrackedRun {
    id: string;
    parentId: string | null;
    task: string | null;
    status: RunStatus;
    usage: RunUsage;
    /** When `usage.active_seconds` was measured (ms). */
    usageAt: number;
    startedAt: number;
    endedAt: number | null;
    steps: Step[];
    /** The run's plan with the state of each step (N7); none without one. */
    plan?: PlanStep[];
    /** What the task will cost and take, written with its first plan (Z4). */
    estimate?: PlanEstimate | null;
}

export interface RunsState {
    runs: TrackedRun[];
    limits: RunLimits | null;
    halted: boolean;
    haltReason: string | null;
    nextId: number;
}

export const EMPTY_USAGE: RunUsage = {
    cost: 0,
    total_tokens: 0,
    model_calls: 0,
    tool_calls: 0,
    failed_tool_calls: 0,
    files_modified: 0,
    active_seconds: 0,
    subagents: 0,
    subagent_cost: 0,
};

export const ENDED: ReadonlySet<RunStatus> = new Set([
    "completed",
    "cancelled",
    "failed",
    "finished",
]);
// Statuses whose clock is running.
export const TICKING: ReadonlySet<RunStatus> = new Set(["running", "cancelling"]);

/**
 * Run totals from a JSON object, a missing number as 0; the saved list of
 * modified files counts as its length.
 */
export function toUsage(value: unknown): RunUsage | null {
    if (!value || typeof value !== "object") {
        return null;
    }
    const record = value as Record<string, unknown>;
    const pick = (key: keyof RunUsage) => {
        const item = record[key];
        if (Array.isArray(item)) {
            return item.length;
        }
        return typeof item === "number" ? item : 0;
    };
    return {
        cost: pick("cost"),
        total_tokens: pick("total_tokens"),
        model_calls: pick("model_calls"),
        tool_calls: pick("tool_calls"),
        failed_tool_calls: pick("failed_tool_calls"),
        files_modified: pick("files_modified"),
        active_seconds: pick("active_seconds"),
        subagents: pick("subagents"),
        subagent_cost: pick("subagent_cost"),
    };
}
