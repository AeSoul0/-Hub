/**
 * @file frontend/src/lib/nucleo/runHistory.ts
 * @description The saved runs (GET /api/runs): the filters of the history and
 * their query string, and the label and tone of each status a run has in the
 * database.
 */
import { catalog, type Lang } from "@/lib/i18n";

export interface HistoryFilters {
    q: string;
    status: string;
    days: number;
    subagents: boolean;
}

export const HISTORY_PAGE_SIZE = 50;

/** The query string of GET /api/runs for these filters. */
export function historyParams(
    filters: HistoryFilters,
    offset = 0
): Record<string, string | number | boolean> {
    const params: Record<string, string | number | boolean> = {
        days: filters.days,
        limit: HISTORY_PAGE_SIZE,
        offset,
        subagents: filters.subagents,
    };
    if (filters.q.trim()) {
        params.q = filters.q.trim();
    }
    if (filters.status) {
        params.status = filters.status;
    }
    return params;
}

export type Tone = "" | "ok" | "warn" | "bad" | "live";

// The statuses a run has in the database (app/agent_engine/models.py).
const SAVED_TONES: Record<string, Tone> = {
    queued: "",
    running: "live",
    waiting_approval: "warn",
    waiting_tool: "live",
    retrying: "live",
    completed: "ok",
    failed: "bad",
    cancelled: "bad",
    expired: "bad",
};

const SAVED_LABELS = catalog<Record<string, string>>("runHistory.SAVED_LABELS", {
    en: {
        queued: "queued",
        running: "running",
        waiting_approval: "waiting for approval",
        waiting_tool: "waiting for a tool",
        retrying: "retrying",
        completed: "completed",
        failed: "failed",
        cancelled: "stopped",
        expired: "expired",
    },
    it: {
        queued: "in coda",
        running: "in corso",
        waiting_approval: "attende approvazione",
        waiting_tool: "attende un tool",
        retrying: "riprova",
        completed: "completata",
        failed: "fallita",
        cancelled: "fermata",
        expired: "scaduta",
    },
});

export function savedStatus(status: string, lang: Lang = "en"): { label: string; tone: Tone } {
    const label = SAVED_LABELS[lang][status];
    return label ? { label, tone: SAVED_TONES[status] ?? "" } : { label: status, tone: "" };
}

const STATUS_FILTER_VALUES = [
    "",
    "completed",
    "failed,expired",
    "cancelled",
    "waiting_approval",
    "queued,running,waiting_tool,retrying",
] as const;

const STATUS_FILTER_LABELS = catalog<Record<(typeof STATUS_FILTER_VALUES)[number], string>>(
    "runHistory.STATUS_FILTER_LABELS",
    {
        en: {
            "": "all",
            completed: "completed",
            "failed,expired": "failed or expired",
            cancelled: "stopped",
            waiting_approval: "waiting for approval",
            "queued,running,waiting_tool,retrying": "running",
        },
        it: {
            "": "tutti",
            completed: "completate",
            "failed,expired": "fallite o scadute",
            cancelled: "fermate",
            waiting_approval: "in attesa di approvazione",
            "queued,running,waiting_tool,retrying": "in corso",
        },
    }
);

export function savedStatusFilters(lang: Lang): { value: string; label: string }[] {
    return STATUS_FILTER_VALUES.map((value) => ({
        value,
        label: STATUS_FILTER_LABELS[lang][value],
    }));
}
