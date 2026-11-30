/**
 * @file frontend/src/components/control-plane/runDetailTypes.ts
 * @description What the details of a run are (GET /api/runs/{id}): its tool
 * calls, its observations, its audit entries and its subagents.
 */
export interface ToolCall {
    tool_call_id: string;
    tool_name: string;
    arguments: Record<string, unknown>;
    approval_id?: string | null;
}

export interface Observation {
    tool_call_id: string | null;
    tool_name: string | null;
    arguments: Record<string, unknown>;
    trusted: boolean;
    succeeded: boolean;
    modified_file: string | null;
    content: string;
}

export interface AuditEntry {
    id: string;
    timestamp: string | null;
    session_id: string;
    run_id: string | null;
    tool_call_id: string | null;
    principal_id: string;
    tool_name: string;
    risk: string;
    decision: string | null;
    success: boolean;
    duration: string | null;
    error: string | null;
    result_preview: string | null;
}

/** A subagent of the run (the run tree, F8). */
export interface SubagentSummary {
    run_id: string;
    role: string | null;
    status: string;
    task: string | null;
    cost: number;
    created_at: string | null;
}

export interface RunDetail {
    run_id: string;
    parent_run_id: string | null;
    session_id: string;
    principal_id: string;
    role: string;
    status: string;
    created_at: string | null;
    updated_at: string | null;
    task: unknown;
    attempts: number;
    turn: number | null;
    result: unknown;
    error: string | null;
    errors: string[];
    usage: Record<string, unknown>;
    untrusted_context: boolean;
    /** The run's plan with the state of each step (N7). */
    plan?: unknown;
    /** The tools the skill index picked for the run; null: all of them (F5). */
    exposed_tools?: string[] | null;
    pending_tool_call: ToolCall | null;
    queued_tool_calls: ToolCall[];
    last_feedback: string | null;
    observations: Observation[];
    audit: AuditEntry[];
    subagents?: SubagentSummary[];
}
