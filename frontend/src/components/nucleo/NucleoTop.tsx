/**
 * @file frontend/src/components/nucleo/NucleoTop.tsx
 * @description The top bar of the Nucleo: the panels shown, the engine's
 * state ("Engine Online" while its event stream is open, "Engine Offline"
 * when it drops), the active runs and their stop (after a second click) or the
 * restart of a stopped engine, the month's spending against the budget, and
 * the way to the Control Plane.
 */
"use client";

import Link from "next/link";
import React, { forwardRef } from "react";

import type { ConnectionState } from "@/lib/api/events";
import { useText } from "@/lib/i18n";

import { TEXT, type Budget } from "./nucleoText";
import runs from "./runs.module.css";
import styles from "./top.module.css";

interface Props {
    showChat: boolean;
    showEvents: boolean;
    onToggleChat: () => void;
    onToggleEvents: () => void;
    connection: ConnectionState;
    running: number;
    halted: boolean;
    confirmStop: boolean;
    onStopAll: () => void;
    onResume: () => void;
    budget: Budget | null;
}

const NucleoTop = forwardRef<HTMLElement, Props>(function NucleoTop(props, ref) {
    const t = useText(TEXT);
    const { budget, running, connection } = props;
    const spent = budget?.month_spent;
    return (
        <header ref={ref} className={styles.top}>
            <div className={styles.mark}>
                ÆHUB<small>NUCLEO</small>
            </div>
            <div className={styles.toggles} role="group" aria-label={t.panels}>
                <button
                    type="button"
                    className={styles.toggle}
                    aria-pressed={props.showChat}
                    aria-controls="nucleo-chat"
                    onClick={props.onToggleChat}
                >
                    {t.conversation}
                </button>
                <button
                    type="button"
                    className={styles.toggle}
                    aria-pressed={props.showEvents}
                    aria-controls="nucleo-events"
                    onClick={props.onToggleEvents}
                >
                    {t.engine}
                </button>
            </div>
            <div className={styles.chips}>
                <span className={styles.chip} role="status" data-testid="engine-state">
                    <span className={styles.dot} data-state={connection} aria-hidden="true" />
                    <b>
                        {connection === "live"
                            ? t.engineOnline
                            : connection === "offline"
                              ? t.engineOffline
                              : t.engineConnecting}
                    </b>
                </span>
                <span className={styles.chip}>
                    {t.activeRuns} <b>{running}</b>
                </span>
                {props.halted ? (
                    <button
                        type="button"
                        className={`${styles.toggle} ${styles.halted}`}
                        onClick={props.onResume}
                    >
                        {t.haltedButton}
                    </button>
                ) : (
                    running > 0 && (
                        <button
                            type="button"
                            className={`${styles.toggle} ${styles.danger}`}
                            onClick={props.onStopAll}
                        >
                            {props.confirmStop ? t.confirmStop : t.stopAll}
                        </button>
                    )
                )}
                {budget && spent != null && (
                    <span className={styles.chip}>
                        {t.month} <b>${spent.toFixed(2)}</b> / ${budget.monthly_budget.toFixed(2)}
                        <span className={styles.meter} aria-hidden="true">
                            <i
                                style={{
                                    width: `${Math.min(100, (spent / Math.max(budget.monthly_budget, 0.01)) * 100)}%`,
                                }}
                            />
                        </span>
                    </span>
                )}
                <Link className={`${styles.chip} ${runs.link}`} href="/control-plane">
                    Control Plane
                </Link>
            </div>
        </header>
    );
});

export default NucleoTop;
