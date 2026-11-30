/**
 * @file frontend/src/components/control-plane/runs/types.ts
 * @description What the RUN page reads: the saved runs, a page of them
 * (GET /api/runs/history) and the spending statistics (GET /api/runs/stats).
 */
import type { RunUsage } from "@/lib/nucleo/runTypes";

export interface HistoryRun {
    run_id: string;
    parent_run_id: string | null;
    session_id: string;
    role: string;
    /** The worker role chosen for the command or the subagent (F8). */
    chosen_role?: string | null;
    status: string;
    task: string | null;
    created_at: string | null;
    updated_at: string | null;
    error: string | null;
    usage: RunUsage;
}

export interface History {
    total: number;
    limit: number;
    offset: number;
    runs: HistoryRun[];
}

export interface RunStats {
    days: number;
    inferences_per_day: Record<string, Record<string, number>>;
    cost_by_role: Record<string, number>;
    cost_by_model: Record<string, number>;
    failed_tool_calls: { total: number; by_tool: Record<string, number> };
    cost_estimated: boolean;
    budget: {
        period: string;
        month_spent: number | null;
        monthly_budget: number;
        max_run_cost: number;
    };
}
