/**
 * @file frontend/src/components/nucleo/CommandDock.tsx
 * @description The dock at the bottom of the Nucleo: the microphone, the
 * role of the next commands (auto lets the triage choose, F8), the command
 * field, and the state of the wake word (N2) when one is chosen.
 */
"use client";

import React, { useState } from "react";

import { roleName } from "@/lib/nucleo/engineLog";
import { IMPLEMENTER_ROLES } from "@/lib/nucleo/models";
import type { ListenerStatus } from "@/lib/nucleo/wakeListener";
import { useText } from "@/lib/i18n";

import { TEXT } from "./nucleoText";
import styles from "./dock.module.css";

interface Props {
    listening: boolean;
    /** Only recording blocks a new command: more can be sent while others run. */
    busy: boolean;
    role: string;
    onRole: (role: string) => void;
    onMic: () => void;
    onSend: (command: string) => void;
    wake: { label: string } | null;
    wakeStatus: { status: ListenerStatus; detail: string } | null;
}

export default function CommandDock(props: Props) {
    const t = useText(TEXT);
    const [text, setText] = useState("");
    const { listening, busy, wake, wakeStatus } = props;
    return (
        <footer className={styles.dock}>
            <div className={styles.bar}>
                <button
                    type="button"
                    className={styles.mic}
                    aria-pressed={listening}
                    aria-label={listening ? t.sendVoice : t.speak}
                    onClick={props.onMic}
                >
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                        <rect x="9" y="3" width="6" height="12" rx="3" />
                        <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
                    </svg>
                </button>
                <form
                    className={styles.ask}
                    onSubmit={(event) => {
                        event.preventDefault();
                        const command = text.trim();
                        if (command && !busy) {
                            setText("");
                            props.onSend(command);
                        }
                    }}
                >
                    <select
                        aria-label={t.roleLabel}
                        title={t.roleTitle}
                        className={styles.role}
                        value={props.role}
                        onChange={(event) => props.onRole(event.target.value)}
                    >
                        <option value="">auto</option>
                        {IMPLEMENTER_ROLES.map((item) => (
                            <option key={item} value={item}>
                                {roleName(item)}
                            </option>
                        ))}
                    </select>
                    <input
                        aria-label={t.command}
                        autoComplete="off"
                        placeholder={t.placeholder}
                        value={text}
                        onChange={(event) => setText(event.target.value)}
                    />
                    <button type="submit" disabled={busy || !text.trim()}>
                        {t.send}
                    </button>
                </form>
            </div>
            {wake && wakeStatus && (
                <div
                    className={styles.wake}
                    data-testid="wake-status"
                    data-status={wakeStatus.status}
                    role="status"
                >
                    <span className={styles.wakeDot} aria-hidden="true" />
                    {wakeStatus.status === "error"
                        ? t.wake.error(wake.label, wakeStatus.detail)
                        : t.wake[wakeStatus.status](wake.label)}
                </div>
            )}
            <div className={styles.hint}>{t.hint}</div>
        </footer>
    );
}
