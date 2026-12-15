/**
 * @file frontend/src/lib/nucleo/engine.ts
 * @description What the Nucleo shows, derived from the engine's live events
 * (F1).
 *
 * The backend pushes every run event as `engine.event` on the workspace
 * stream, next to `run.state` and the approval events. This module turns
 * them into the sphere's mode, its moons (one per subagent) and the lines
 * of the event log. Pure functions, so the page stays a thin shell.
 *
 * Z2: how an event reads as a line of the log, and the names of the roles,
 * are in engineLog.ts.
 */
import { type ControlEvent } from "@/lib/api/events";
import { catalog, type Lang } from "@/lib/i18n";
import { describe } from "@/lib/nucleo/engineLog";

export type OrbMode = "idle" | "listening" | "thinking" | "tool" | "approval" | "speaking";

/** One run event as the backend records it (app/agent_engine/events.py). */
export interface EngineEvent {
    event_type: string;
    run_id: string;
    parent_run_id?: string | null;
    timestamp?: string;
    tokens?: number | null;
    cost?: number | null;
    model?: string | null;
    role?: string | null;
    tool?: string | null;
    risk?: string | null;
    /** The attempt a Critic verdict is about (F8). */
    attempt?: number | null;
    details?: Record<string, unknown>;
}

export type LogKind =
    "run" | "model" | "tool" | "approval" | "voice" | "subagent" | "critic" | "deny" | "other";

export interface LogLine {
    id: number;
    at: string;
    name: string;
    detail: string;
    risk?: string;
    kind: LogKind;
}

export interface Moon {
    id: string;
    label: string;
}

export interface NucleoState {
    activeRuns: string[];
    waiting: number;
    moons: Moon[];
    toolUntil: number;
    toolName: string;
    modelName: string;
    log: LogLine[];
    nextId: number;
}

export const LOG_LIMIT = 200;
// How long a tool call keeps the scan on the sphere.
export const TOOL_FLASH_MS = 1400;

export const initialNucleo: NucleoState = {
    activeRuns: [],
    waiting: 0,
    moons: [],
    toolUntil: 0,
    toolName: "",
    modelName: "",
    log: [],
    nextId: 1,
};

export function toEngineEvent(event: ControlEvent): EngineEvent | null {
    if (event.type !== "engine.event") {
        return null;
    }
    const data = event.data;
    if (typeof data.event_type !== "string" || typeof data.run_id !== "string") {
        return null;
    }
    return data as unknown as EngineEvent;
}

export type NucleoAction =
    | { type: "engine"; event: EngineEvent; now: number; lang?: Lang }
    | { type: "runState"; runId: string; state: string }
    | { type: "liveRuns"; ids: string[] }
    | { type: "approvals"; count: number }
    | { type: "note"; line: Omit<LogLine, "id"> };

function withLine(state: NucleoState, line: Omit<LogLine, "id">): NucleoState {
    const log = [...state.log, { ...line, id: state.nextId }];
    return {
        ...state,
        log: log.length > LOG_LIMIT ? log.slice(log.length - LOG_LIMIT) : log,
        nextId: state.nextId + 1,
    };
}

const without = (ids: string[], id: string) => ids.filter((item) => item !== id);
const including = (ids: string[], id: string) => (ids.includes(id) ? ids : [...ids, id]);

export function nucleoReducer(state: NucleoState, action: NucleoAction): NucleoState {
    switch (action.type) {
        case "note":
            return withLine(state, action.line);

        case "approvals":
            return { ...state, waiting: action.count };

        case "liveRuns":
            return {
                ...state,
                activeRuns: action.ids,
                moons: state.moons.filter((moon) => action.ids.includes(moon.id)),
            };

        case "runState":
            if (action.state === "done" || action.state === "failed") {
                return {
                    ...state,
                    activeRuns: without(state.activeRuns, action.runId),
                    moons: state.moons.filter((moon) => moon.id !== action.runId),
                };
            }
            if (action.state === "awaiting_approval") {
                return { ...state, activeRuns: without(state.activeRuns, action.runId) };
            }
            return { ...state, activeRuns: including(state.activeRuns, action.runId) };

        case "engine": {
            const { event, now } = action;
            const next = withLine(state, describe(event, action.lang));

            switch (event.event_type) {
                case "run.started":
                    return { ...next, activeRuns: including(next.activeRuns, event.run_id) };
                case "run.completed":
                case "run.failed":
                case "checker.failed":
                case "run.cancelled":
                case "run.limit_exceeded":
                case "budget.exceeded":
                    return {
                        ...next,
                        activeRuns: without(next.activeRuns, event.run_id),
                        moons: next.moons.filter((moon) => moon.id !== event.run_id),
                    };
                case "model.called":
                    return { ...next, modelName: event.model ?? next.modelName };
                case "tool.proposed":
                    return { ...next, toolUntil: now + TOOL_FLASH_MS, toolName: event.tool ?? "" };
                case "subagent.spawned":
                    return next.moons.some((moon) => moon.id === event.run_id)
                        ? next
                        : {
                              ...next,
                              moons: [
                                  ...next.moons,
                                  { id: event.run_id, label: event.role ?? "subagent" },
                              ],
                          };
                case "subagent.completed":
                    return {
                        ...next,
                        moons: next.moons.filter((moon) => moon.id !== event.run_id),
                    };
                default:
                    return next;
            }
        }
    }
}

export interface LocalActivity {
    listening: boolean;
    speaking: boolean;
    sending: boolean;
}

/** The sphere's mode: what the user is doing first, then what the engine is doing. */
export function orbMode(state: NucleoState, local: LocalActivity, now: number): OrbMode {
    if (local.listening) return "listening";
    if (local.speaking) return "speaking";
    if (state.waiting > 0) return "approval";
    if (now < state.toolUntil) return "tool";
    if (local.sending || state.activeRuns.length > 0 || state.moons.length > 0) return "thinking";
    return "idle";
}

export const MODE_LABELS = catalog<Record<OrbMode, string>>("engine.MODE_LABELS", {
    en: {
        idle: "WAITING",
        listening: "LISTENING",
        thinking: "THINKING",
        tool: "USING A TOOL",
        approval: "WAITING FOR YOUR APPROVAL",
        speaking: "SPEAKING",
    },
    it: {
        idle: "IN ATTESA",
        listening: "IN ASCOLTO",
        thinking: "STA RAGIONANDO",
        tool: "USA UN TOOL",
        approval: "ATTENDE LA TUA APPROVAZIONE",
        speaking: "STA PARLANDO",
    },
});

const MODE_TEXT = catalog("engine.MODE_TEXT", {
    en: {
        idle: "Speak or type a command",
        listening: "microphone on · press again to send",
        subagents: (count: number) => `${count} subagents at work`,
        commands: (count: number) => `${count} commands at work`,
        working: "the engine is working",
        waiting: (count: number) => (count === 1 ? "1 action waiting" : `${count} actions waiting`),
        speaking: "local voice",
    },
    it: {
        idle: "Parla o scrivi un comando",
        listening: "microfono acceso · premi di nuovo per inviare",
        subagents: (count: number) => `${count} sub-agenti al lavoro`,
        commands: (count: number) => `${count} comandi al lavoro`,
        working: "il motore lavora",
        waiting: (count: number) =>
            count === 1 ? "1 azione in attesa" : `${count} azioni in attesa`,
        speaking: "voce locale",
    },
});

/**
 * The commands running together, as moons of the sphere (like subagents):
 * with one the sphere itself is the command; from two on, each has its moon,
 * named by the start of its text.
 */
export function commandMoons(commands: { id: string; task: string | null }[]): Moon[] {
    if (commands.length < 2) {
        return [];
    }
    return commands.map((command, index) => {
        const text = (command.task ?? "").trim();
        return {
            id: `command:${command.id}`,
            label: text ? (text.length > 14 ? `${text.slice(0, 13)}…` : text) : `#${index + 1}`,
        };
    });
}

export function modeDetail(
    mode: OrbMode,
    state: NucleoState,
    lang: Lang = "en",
    commands = 0
): string {
    const t = MODE_TEXT[lang];
    if (mode === "thinking" && commands > 1) {
        return state.moons.length
            ? `${t.commands(commands)} · ${t.subagents(state.moons.length)}`
            : t.commands(commands);
    }
    switch (mode) {
        case "idle":
            return t.idle;
        case "listening":
            return t.listening;
        case "thinking":
            return state.moons.length
                ? t.subagents(state.moons.length)
                : state.modelName || t.working;
        case "tool":
            return state.toolName;
        case "approval":
            return t.waiting(state.waiting);
        case "speaking":
            return t.speaking;
    }
}

/**
 * The answer of a run resumed after an approval, when `run.resumed` carries
 * one as text; null otherwise (the log still shows the event).
 */
export function resumedReply(data: Record<string, unknown>): string | null {
    const result = data.result;
    if (typeof result === "string") {
        return result || null;
    }
    if (!result || typeof result !== "object") {
        return null;
    }
    const record = result as Record<string, unknown>;
    if (typeof record.result === "string" && record.result) {
        return record.result;
    }
    const messages = record.messages;
    if (Array.isArray(messages) && messages.length) {
        const lastMessage = messages[messages.length - 1] as { content?: unknown } | string;
        const content = typeof lastMessage === "string" ? lastMessage : lastMessage?.content;
        if (typeof content === "string" && content) {
            return content;
        }
    }
    return null;
}
