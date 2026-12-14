/**
 * @file frontend/src/components/nucleo/CommandDock.tsx
 * @description The dock at the bottom of the Nucleo: the voice switch
 * (ADR-087: off, the answers come written only and the microphone rests),
 * the microphone, file selection, the command field, and the wake word (N2).
 */
"use client";

import React, { useEffect, useId, useRef, useState } from "react";

import { attachmentName, type CommandAttachment } from "@/lib/nucleo/attachments";
import type { ListenerStatus } from "@/lib/nucleo/wakeListener";
import { useInterface, useText } from "@/lib/i18n";

import AttachmentPicker from "./AttachmentPicker";
import { TEXT } from "./nucleoText";
import styles from "./dock.module.css";

interface Props {
    listening: boolean;
    /** Only recording blocks a new command: more can be sent while others run. */
    busy: boolean;
    onMic: () => void;
    /** The answers are also spoken; off: written only (ADR-087). */
    voiceOn: boolean;
    onVoice: (on: boolean) => void;
    onSend: (command: string, attachments: CommandAttachment[]) => void;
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
    const [attachments, setAttachments] = useState<CommandAttachment[]>([]);
    const [attachmentError, setAttachmentError] = useState(false);
    const [pickerOpen, setPickerOpen] = useState(false);
    const picker = useRef<HTMLInputElement>(null);
    const pickerGroup = useRef<HTMLDivElement>(null);
    const pickerButton = useRef<HTMLButtonElement>(null);
    const pickerId = useId();
    const { listening, busy, wake, wakeStatus } = props;
    const limits = useInterface()?.attachments ?? DEFAULT_LIMITS;
    const exceedsLimits = (files: CommandAttachment[]) =>
        files.length > limits.max_files ||
        files.some((file) => file.size > limits.max_file_mb * MEGABYTE) ||
        files.reduce((total, file) => total + file.size, 0) > limits.max_total_mb * MEGABYTE;
    const invalidSelection = exceedsLimits(attachments);
    const canSend = !busy && !invalidSelection && (text.trim() || attachments.length > 0);
    // Indexed and picked files alike, so the popup greys out what is already attached.
    const chosenPaths = new Set(
        attachments.flatMap((file) => (file instanceof File ? [] : [file.path]))
    );

    useEffect(() => {
        if (!pickerOpen) return;
        const dismissOutside = (event: PointerEvent) => {
            if (event.target instanceof Node && !pickerGroup.current?.contains(event.target)) {
                setPickerOpen(false);
            }
        };
        document.addEventListener("pointerdown", dismissOutside);
        return () => document.removeEventListener("pointerdown", dismissOutside);
    }, [pickerOpen]);

    const closePicker = () => {
        setPickerOpen(false);
        pickerButton.current?.focus();
    };

    const addAttachments = (added: CommandAttachment[]) => {
        const next = [...attachments, ...added];
        const tooLarge = exceedsLimits(next);
        setAttachmentError(tooLarge);
        if (!tooLarge) setAttachments(next);
        return !tooLarge;
    };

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
                            setPickerOpen(false);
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
                            addAttachments(Array.from(event.currentTarget.files ?? []));
                            event.currentTarget.value = "";
                        }}
                    />
                    <div
                        ref={pickerGroup}
                        className={styles.attachGroup}
                        onKeyDown={(event) => {
                            if (event.key === "Escape" && pickerOpen) {
                                event.stopPropagation();
                                closePicker();
                            }
                        }}
                    >
                        <button
                            ref={pickerButton}
                            type="button"
                            className={styles.attach}
                            aria-label={t.attach}
                            aria-haspopup="dialog"
                            aria-expanded={pickerOpen && !busy}
                            aria-controls={pickerOpen && !busy ? pickerId : undefined}
                            title={t.attach}
                            disabled={busy}
                            onClick={() => setPickerOpen(!pickerOpen)}
                        >
                            <svg viewBox="0 0 24 24" aria-hidden="true">
                                <path d="M12 5v14M5 12h14" />
                            </svg>
                        </button>
                        {pickerOpen && !busy && (
                            <AttachmentPicker
                                id={pickerId}
                                selected={chosenPaths}
                                onBrowse={() => {
                                    closePicker();
                                    picker.current?.click();
                                }}
                                onSelect={(file) => {
                                    if (addAttachments([file])) closePicker();
                                }}
                            />
                        )}
                    </div>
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
                        <li key={`${attachmentName(file)}:${index}`}>
                            <span title={attachmentName(file)}>{attachmentName(file)}</span>
                            <button
                                type="button"
                                aria-label={t.removeAttachment(attachmentName(file))}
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
