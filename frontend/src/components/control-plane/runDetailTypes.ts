/**
 * @file frontend/src/components/control-plane/runDetailTypes.ts
 * @description What the details of a run are (GET /api/runs/{id}): its tool
 * calls, its observations, its audit entries and its subagents.
 */

import type { Schemas } from "@/lib/api/types";

export type ToolCall = Schemas["ToolCall"];

export type Observation = Schemas["Observation"];

export type AuditEntry = Schemas["AuditEntry"];

export type SubagentSummary = Schemas["SubagentSummary"];

export type RunDetail = Schemas["RunDetail"];
