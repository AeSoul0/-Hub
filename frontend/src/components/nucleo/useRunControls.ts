/**
 * @file frontend/src/components/nucleo/useRunControls.ts
 * @description The runs of the Nucleo and what governs them (F2): the
 * pending approvals and their decision, the month's spending against the
 * budget, the live runs (GET /api/runs/live) and their stop: one run
 * (POST /api/runs/{id}/cancel), all of them after a second click
 * (/api/runs/stop-all) and the restart (/api/runs/resume).
 */
import { useCallback, useEffect, useReducer, useRef, useState, type Dispatch } from "react";

import type { ApprovalRequest, Decision } from "@/components/control-plane/ApprovalCard";
import { getJson, postJson } from "@/lib/api/client";
import type { NucleoAction } from "@/lib/nucleo/engine";
import { recallNucleo } from "@/lib/nucleo/keep";
import { type LiveView } from "@/lib/nucleo/runTypes";
import { initialRuns, runsReducer } from "@/lib/nucleo/runs";
import { useText } from "@/lib/i18n";

import { CONFIRM_MS, errorOf, LIVE_REFRESH_MS, TEXT, type Say } from "./nucleoText";

export function useRunControls(say: Say, dispatch: Dispatch<NucleoAction>) {
    const t = useText(TEXT);
    const [approvals, setApprovals] = useState<ApprovalRequest[]>([]);
    const [deciding, setDeciding] = useState(false);
    const [runs, runsDispatch] = useReducer(
        runsReducer,
        initialRuns,
        (initial) => recallNucleo()?.runs ?? initial
    );
    const [confirmStop, setConfirmStop] = useState(false);
    const liveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
    const liveRequest = useRef(0);

    const refreshApprovals = useCallback(async () => {
        try {
            const pending = await getJson<ApprovalRequest[]>("/api/approvals");
            setApprovals(pending);
            dispatch({ type: "approvals", count: pending.length });
        } catch {
            // The stream reconnects and refreshes again.
        }
    }, [dispatch]);

    const refreshLive = useCallback(async () => {
        const request = ++liveRequest.current;
        try {
            const view = await getJson<LiveView>("/api/runs/live");
            if (liveRequest.current !== request) return;
            runsDispatch({ type: "live", view, now: Date.now() });
            dispatch({ type: "liveRuns", ids: view.runs.map((run) => run.run_id) });
        } catch {
            // The meters keep following the live events.
        }
    }, [dispatch]);

    // A burst of run events reads the live runs once.
    const refreshLiveSoon = useCallback(() => {
        liveRequest.current += 1;
        if (liveTimer.current) {
            clearTimeout(liveTimer.current);
        }
        liveTimer.current = setTimeout(() => {
            liveTimer.current = null;
            void refreshLive();
        }, LIVE_REFRESH_MS);
    }, [refreshLive]);

    useEffect(() => {
        if (recallNucleo()?.nucleo.activeRuns.length) void refreshLive();
        return () => {
            liveRequest.current += 1;
            if (liveTimer.current) clearTimeout(liveTimer.current);
        };
    }, [refreshLive]);

    // "Stop all" asks for a second click, then forgets it.
    useEffect(() => {
        if (!confirmStop) {
            return;
        }
        const timer = setTimeout(() => setConfirmStop(false), CONFIRM_MS);
        return () => clearTimeout(timer);
    }, [confirmStop]);

    const decide = async (id: string, decision: Decision) => {
        setDeciding(true);
        try {
            await postJson(`/api/approvals/${encodeURIComponent(id)}`, { decision });
        } catch (error) {
            say("system", `${t.decisionFailed} ${errorOf(error)}`);
        } finally {
            setDeciding(false);
            void refreshApprovals();
        }
    };

    const stopRun = async (runId: string) => {
        runsDispatch({ type: "cancelling", runId });
        try {
            await postJson(`/api/runs/${encodeURIComponent(runId)}/cancel`, {});
        } catch (error) {
            say("system", `${t.stopFailed} ${errorOf(error)}`);
        } finally {
            void refreshLive();
        }
    };

    const stopAll = async () => {
        setConfirmStop(false);
        try {
            await postJson("/api/runs/stop-all", {});
            runsDispatch({ type: "halt", halted: true });
            say("system", t.halted);
        } catch (error) {
            say("system", `${t.stopAllFailed} ${errorOf(error)}`);
        } finally {
            void refreshLive();
        }
    };

    const resumeAll = async () => {
        try {
            await postJson("/api/runs/resume", {});
            runsDispatch({ type: "halt", halted: false });
        } catch (error) {
            say("system", `${t.resumeFailed} ${errorOf(error)}`);
        } finally {
            void refreshLive();
        }
    };

    /** The first click on "stop all" asks to confirm, the second stops. */
    const askStopAll = () => (confirmStop ? void stopAll() : setConfirmStop(true));

    return {
        approvals,
        deciding,
        runs,
        runsDispatch,
        confirmStop,
        refreshApprovals,
        refreshLive,
        refreshLiveSoon,
        decide,
        stopRun,
        askStopAll,
        resumeAll,
    };
}
