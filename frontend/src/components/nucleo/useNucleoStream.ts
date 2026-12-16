/**
 * @file frontend/src/components/nucleo/useNucleoStream.ts
 * @description What the Nucleo hears from the workspace stream: the engine's
 * events and the state of the runs (to the sphere, the log and the runs
 * pane), the approvals, a run resumed after one (F3, spoken again when it
 * was asked by voice), reminders (ADR-037), and the life of a live command:
 * what it looks like (answer.class), its draft (answer.delta, answer.reset)
 * and its end when its request no longer brings it (answer.final,
 * answer.failed). On every (re)connection the approvals and the live runs
 * are read again, and the stream's first event (stream.open) tells
 * whether ÆHub restarted meanwhile (Z4).
 */
import { useEffect, useRef, useState, type Dispatch } from "react";

import { getJson, putJson } from "@/lib/api/client";
import { useWorkspaceEvents, type ControlEventType } from "@/lib/api/events";
import type { Schemas } from "@/lib/api/types";
import { chime } from "@/lib/nucleo/audio";
import { resumedReply, toEngineEvent, type NucleoAction } from "@/lib/nucleo/engine";
import { liveCommands, streamOpened } from "@/lib/nucleo/keep";
import { startLine, stepToSay } from "@/lib/nucleo/progressVoice";
import type { RunsAction } from "@/lib/nucleo/runs";
import { toPlan } from "@/lib/nucleo/runTypes";
import { resumedByVoice } from "@/lib/nucleo/voice";
import { notifyNow } from "@/lib/notify";
import { useInterface, useLanguage } from "@/lib/i18n";

import {
    TEXT,
    isDraftState,
    type Announced,
    type DraftState,
    type Reply,
    type Say,
} from "./nucleoText";

export const NUCLEO_EVENTS: readonly ControlEventType[] = [
    "engine.event",
    "run.state",
    "approval.requested",
    "approval.decided",
    "run.resumed",
    "answer.class",
    "answer.delta",
    "answer.reset",
    "answer.state",
    "answer.speak",
    "answer.hush",
    "answer.final",
    "answer.failed",
    "answer.steered",
    "answer.steer_unread",
    "reminder.due",
    "stream.open",
];

interface Handlers {
    say: Say;
    dispatch: Dispatch<NucleoAction>;
    runsDispatch: Dispatch<RunsAction>;
    /** Time moved: the sphere and the "so far" follow. */
    setNow: (now: number) => void;
    finish: (commandId: string) => boolean;
    /** The stream is back: after a restart of ÆHub, or on the same start (Z4). */
    streamBack: (restarted: boolean) => void;
    handleReply: (reply: Reply) => Promise<void>;
    announce: (commandId: string, item: Announced) => void;
    draft: (commandId: string, text: string | null) => void;
    /** Messages sent to a running answer: read by it, or back unread (point 5). */
    steered: (kind: "read" | "unread", notes: string[]) => void;
    /** The state of a command's draft: processing, refining or final (ADR-079). */
    draftState: (commandId: string, state: DraftState) => void;
    /** A sentence of a final answer, said while the rest is written (ADR-079). */
    speakLive: (commandId: string, sentence: string) => void;
    /** Stop the live voice of a command: the rest is said at the end, or not at all. */
    hushLive: (commandId: string) => void;
    speakText: (reply: string) => Promise<void>;
    /** A line of progress (Z2b), said only when nothing else is being said. */
    announceAloud: (line: string) => Promise<void>;
    refreshApprovals: () => Promise<void>;
    refreshLive: () => Promise<void>;
    refreshLiveSoon: () => void;
}

export function useNucleoStream(handlers: Handlers) {
    const lang = useLanguage();
    const voiceOn = useInterface()?.voice.enabled ?? false;
    const t = TEXT[lang];
    const { say, dispatch, runsDispatch, setNow, finish, handleReply, announce, draft } = handlers;
    // A flash of the sphere for each engine event, amber for an approval.
    const [spark, setSpark] = useState({ count: 0, amber: false });
    // The step of each run's plan said last (Z2b), so a step is said once.
    const saidSteps = useRef(new Map<string, number>());
    const receiving = useRef(false);
    const latest = useRef({ say, label: t.reminder });
    useEffect(() => {
        latest.current = { say, label: t.reminder };
    }, [say, t.reminder]);

    async function readReminders() {
        if (receiving.current) return;
        receiving.current = true;
        try {
            const notices = await getJson<Schemas["Notice"][]>("/api/v1/notifications", {
                params: { kind: "reminder" },
            });
            for (const notice of notices) {
                const receipt = await putJson<Schemas["NoticeReceipt"]>(
                    `/api/v1/notifications/${encodeURIComponent(notice.id)}/receipt`,
                    {}
                );
                if (receipt.accepted) {
                    latest.current.say("system", `${latest.current.label} ${notice.text}`);
                    notifyNow("ÆHub", notice.text);
                    void chime();
                }
            }
        } catch {
            // An unanswered inbox stays durable and is read again on reconnect.
        } finally {
            receiving.current = false;
        }
    }

    useEffect(() => {
        const poll = window.setInterval(() => void readReminders(), 30_000);
        return () => window.clearInterval(poll);
    }, []);

    const connection = useWorkspaceEvents(
        NUCLEO_EVENTS,
        (event) => {
            if (event.type === "stream.open") {
                const opened = streamOpened(String(event.data.boot ?? ""));
                if (opened !== "first") {
                    handlers.streamBack(opened === "restarted");
                }
                return;
            }
            if (event.type === "reminder.due") {
                void readReminders();
                return;
            }
            const commandId = String(event.data.command_id ?? "");
            if (event.type === "answer.final" || event.type === "answer.failed") {
                // A failed command ends on either transport. Finishing once
                // keeps its HTTP error and its event from showing twice.
                const command = liveCommands.get(commandId);
                if (
                    command &&
                    (command.adrift || event.type === "answer.failed") &&
                    finish(commandId)
                ) {
                    if (event.type === "answer.final") {
                        if (
                            typeof event.data.heard === "string" &&
                            event.data.heard &&
                            !command.heardShown
                        ) {
                            say("me", event.data.heard, "voice");
                        }
                        void handleReply(event.data.reply as Reply);
                    } else {
                        handlers.hushLive(commandId);
                        handlers.refreshLiveSoon();
                        say("system", `${t.commandFailed} ${String(event.data.detail ?? "")}`);
                    }
                }
                return;
            }
            if (event.type === "answer.steered" || event.type === "answer.steer_unread") {
                const notes = Array.isArray(event.data.notes) ? event.data.notes : [];
                handlers.steered(
                    event.type === "answer.steered" ? "read" : "unread",
                    notes.map((note) => String((note as { text?: unknown }).text ?? ""))
                );
                return;
            }
            if (event.type === "answer.class") {
                const guess = event.data.guess === "simple" ? "simple" : "long";
                announce(commandId, {
                    guess,
                    estimate: typeof event.data.estimate === "number" ? event.data.estimate : null,
                    since: Date.now(),
                });
                // Z2b: a long command is acknowledged aloud at once.
                const line = voiceOn && liveCommands.has(commandId) ? startLine(guess, lang) : null;
                if (line) {
                    void handlers.announceAloud(line);
                }
                return;
            }
            if (event.type === "answer.delta") {
                draft(commandId, String(event.data.text ?? ""));
                if (isDraftState(event.data.state)) {
                    handlers.draftState(commandId, event.data.state);
                }
                return;
            }
            if (event.type === "answer.state") {
                if (isDraftState(event.data.state)) {
                    handlers.draftState(commandId, event.data.state);
                }
                return;
            }
            if (event.type === "answer.speak") {
                const sentence = String(event.data.text ?? "");
                if (voiceOn && sentence && liveCommands.has(commandId)) {
                    handlers.speakLive(commandId, sentence);
                }
                return;
            }
            if (event.type === "answer.hush") {
                handlers.hushLive(commandId);
                return;
            }
            if (event.type === "answer.reset") {
                draft(commandId, null);
                handlers.hushLive(commandId);
                return;
            }

            const engineEvent = toEngineEvent(event);
            if (engineEvent) {
                const at = Date.now();
                dispatch({ type: "engine", event: engineEvent, now: at, lang });
                runsDispatch({ type: "event", event: engineEvent, now: at, lang });
                setNow(at);
                setSpark((current) => ({
                    count: current.count + 1,
                    amber: engineEvent.event_type === "tool.approval_required",
                }));
                if (
                    [
                        "run.started",
                        "subagent.spawned",
                        "run.completed",
                        "run.cancelled",
                        "checker.failed",
                    ].includes(engineEvent.event_type)
                ) {
                    handlers.refreshLiveSoon();
                }
                // Z2b: each step of the plan of a command's own run, aloud.
                if (
                    voiceOn &&
                    engineEvent.event_type === "plan.updated" &&
                    !engineEvent.parent_run_id
                ) {
                    const said = saidSteps.current.get(engineEvent.run_id) ?? -1;
                    const next = stepToSay(toPlan(engineEvent.details?.steps) ?? [], said, lang);
                    if (next) {
                        saidSteps.current.set(engineEvent.run_id, next.index);
                        void handlers.announceAloud(next.line);
                    }
                }
                return;
            }

            if (event.type === "run.state") {
                const runId = String(event.data.run_id ?? "");
                const runState = String(event.data.state ?? "");
                dispatch({ type: "runState", runId, state: runState });
                runsDispatch({ type: "runState", runId, state: runState, now: Date.now() });
                handlers.refreshLiveSoon();
                return;
            }

            if (event.type === "approval.decided") {
                const denied = event.data.decision === "deny";
                dispatch({
                    type: "note",
                    line: {
                        at: new Date().toTimeString().slice(0, 8),
                        name: "approval.decided",
                        detail: denied ? t.denied : t.allowed,
                        kind: denied ? "deny" : "approval",
                    },
                });
            }

            if (event.type === "run.resumed") {
                // A run asked by voice answers by voice also when it resumes after an
                // approval (F3). Best effort: the written reply is already in the chat.
                const reply = resumedReply(event.data);
                if (reply) {
                    say("aehub", reply);
                    if (resumedByVoice(event.data)) {
                        void handlers.speakText(reply);
                    }
                } else if (typeof event.data.error === "string") {
                    say("system", event.data.error);
                }
            }

            void handlers.refreshApprovals();
        },
        () => {
            void readReminders();
            void handlers.refreshApprovals();
            void handlers.refreshLive();
        }
    );

    return { connection, spark };
}
