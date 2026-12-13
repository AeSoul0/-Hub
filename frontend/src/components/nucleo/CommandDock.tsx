/**
 * @file frontend/src/components/nucleo/CommandDock.tsx
 * @description The dock at the bottom of the Nucleo: the voice switch
 * (ADR-087: off, the answers come written only and the microphone rests),
 * the microphone, the role of the next commands (auto lets the triage
 * choose, F8), the command field, and the state of the wake word (N2) when
 * one is chosen.
 */
"use client";

import React, { useRef, useState } from "react";

import { roleName } from "@/lib/nucleo/engineLog";
import { IMPLEMENTER_ROLES } from "@/lib/nucleo/models";
import type { ListenerStatus } from "@/lib/nucleo/wakeListener";
import { useInterface, useText } from "@/lib/i18n";

import { TEXT } from "./nucleoText";
import styles from "./dock.module.css";

interface Props {
    listening: boolean;
    /** Only recording blocks a new command: more can be sent while others run. */
    busy: boolean;
    role: string;
    onRole: (role: string) => void;
    onMic: () => void;
    /** The answers are also spoken; off: written only (ADR-087). */
    voiceOn: boolean;
    onVoice: (on: boolean) => void;
    onSend: (command: string, attachments: File[]) => void;
    wake: { label: string } | null;
    wakeStatus: { status: ListenerStatus; detail: string } | null;
}

const ATTACHMENT_TYPES =
    ".png,.jpg,.jpeg,.webp,.txt,.md,.markdown,.pdf,.docx,.xlsx,.pptx,.csv,.tsv,.json,.log";
const MEGABYTE = 1024 * 1024;
const DEFAULT_LIMITS = { max_files: 4, max_file_mb: 5, max_total_mb: 10 };

export default function CommandDock(props: Props) {
    const t = useText(TEXT);
    const [text, setText] = useState("");
    const [attachments, setAttachments] = useState<File[]>([]);
    const [attachmentError, setAttachmentError] = useState(false);
    const picker = useRef<HTMLInputElement>(null);
    const { listening, busy, wake, wakeStatus } = props;
    const limits = useInterface()?.attachments ?? DEFAULT_LIMITS;
    const exceedsLimits = (files: File[]) =>
        files.length > limits.max_files ||
        files.some((file) => file.size > limits.max_file_mb * MEGABYTE) ||
        files.reduce((total, file) => total + file.size, 0) > limits.max_total_mb * MEGABYTE;
    const invalidSelection = exceedsLimits(attachments);
    const canSend = !busy && !invalidSelection && (text.trim() || attachments.length > 0);
    return (
        <footer className={styles.dock}>
            <div className={styles.bar}>
                <button
                    type="button"
                    className={`${styles.mic} ${styles.voice}`}
                    aria-pressed={props.voiceOn}
                    aria-label={props.voiceOn ? t.voiceOn : t.voiceOff}
                    title={props.voiceOn ? t.voiceOn : t.voiceOff}
                    data-testid="voice-switch"
                    onClick={() => props.onVoice(!props.voiceOn)}
                >
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                        <path d="M4 9h4l5-4v14l-5-4H4z" />
                        {props.voiceOn ? (
                            <path d="M16 8.5a5 5 0 0 1 0 7M18.5 6a8.5 8.5 0 0 1 0 12" />
                        ) : (
                            <path d="M16 9l5 6M21 9l-5 6" />
                        )}
                    </svg>
                </button>
                <button
                    type="button"
                    className={styles.mic}
                    aria-pressed={listening}
                    aria-label={!props.voiceOn ? t.micOff : listening ? t.sendVoice : t.speak}
                    disabled={!props.voiceOn && !listening}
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
                        if (canSend) {
                            props.onSend(text.trim() || t.attachmentPrompt, attachments);
                            setText("");
                            setAttachments([]);
                            setAttachmentError(false);
                        }
                    }}
                >
                    <input
                        ref={picker}
                        type="file"
                        aria-label={t.attach}
                        accept={ATTACHMENT_TYPES}
                        multiple
                        hidden
                        onChange={(event) => {
                            const next = [
                                ...attachments,
                                ...Array.from(event.currentTarget.files ?? []),
                            ];
                            event.currentTarget.value = "";
                            const tooLarge = exceedsLimits(next);
                            setAttachmentError(tooLarge);
                            if (!tooLarge) setAttachments(next);
                        }}
                    />
                    <button
                        type="button"
                        className={styles.attach}
                        aria-label={t.attach}
                        title={t.attach}
                        disabled={busy}
                        onClick={() => picker.current?.click()}
                    >
                        <svg viewBox="0 0 24 24" aria-hidden="true">
                            <path d="M12 5v14M5 12h14" />
                        </svg>
                    </button>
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
                    <button type="submit" disabled={!canSend}>
                        {t.send}
                    </button>
                </form>
            </div>
            {attachments.length > 0 && (
                <ul className={styles.attachments} aria-label={t.attachments}>
                    {attachments.map((file, index) => (
                        <li key={`${file.name}:${file.lastModified}:${index}`}>
                            <span title={file.name}>{file.name}</span>
                            <button
                                type="button"
                                aria-label={t.removeAttachment(file.name)}
                                onClick={() => {
                                    setAttachments(
                                        attachments.filter((_, position) => position !== index)
                                    );
                                    setAttachmentError(false);
                                }}
                            >
                                ×
                            </button>
                        </li>
                    ))}
                </ul>
            )}
            {(attachmentError || invalidSelection) && (
                <p className={styles.attachmentError} role="alert">
                    {t.attachmentLimit(limits.max_files, limits.max_file_mb, limits.max_total_mb)}
                </p>
            )}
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
