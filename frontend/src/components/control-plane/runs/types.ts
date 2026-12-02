/**
 * @file frontend/src/components/control-plane/runs/types.ts
 * @description What the RUN page reads: the saved runs, a page of them
 * (GET /api/runs/history) and the spending statistics (GET /api/runs/stats).
 */
import type { Schemas } from "@/lib/api/types";

export type HistoryRun = Schemas["HistoryRun"];

export type History = Schemas["RunHistory"];

export type RunStats = Schemas["RunStats"];
