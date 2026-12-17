/**
 * @file frontend/src/components/nucleo/CommandDock.tsx
 * @description The dock at the bottom of the Nucleo: the voice switch
 * (ADR-087: off, the answers come written only and the microphone rests),
 * the microphone, the "+" menu, the command field, and the wake word (N2).
 * Files also arrive by a drag onto the dock or a paste in the field, and a
 * long pasted text becomes a text file (roadmap point 4): each refused file
 * says why. The attached files show above the field, where the text is typed.
 * A "/" at the start of the field opens the slash commands' menu (roadmap
 * point 13, ADR-113). Next to "+", the agent switch (ADR-117).
 */
"use client";

import React, { Suspense, lazy, useEffect, useEffectEvent, useId, useRef, useState } from "react";

import type { UploadProgress } from "@/lib/api/upload";
import {
    ACCEPTED_TYPES,
    filesOf,
    intake,
    pastedTextBecomesFile,
    pastedTextFile,
    type Refusal,
} from "@/lib/nucleo/attachmentIntake";
import type { CommandAttachment } from "@/lib/nucleo/attachments";
import type { ListenerStatus } from "@/lib/nucleo/wakeListener";
import { useInterface, useText } from "@/lib/i18n";

import { AgentButton, AgentProposal, type AgentSwitch } from "./AgentSwitch";
import AttachmentStrip from "./AttachmentStrip";
import SlashMenu from "./SlashMenu";
import { ATTACH_TEXT } from "./attachText";
import attach from "./attachments.module.css";
import { TEXT } from "./nucleoText";
import styles from "./dock.module.css";
import { useImageReader } from "./useImageReader";

// The "+" menu, its folders and its search load the first time it opens:
// the Nucleo's first paint does not carry them (Lighthouse floor, ADR-077).
const AttachmentPicker = lazy(() => import("./AttachmentPicker"));
import { useSlash } from "./useSlash";

interface Props {
    listening: boolean;
    /** Only recording blocks a new command: more can be sent while others run. */
    busy: boolean;
    onMic: () => void;
    /** The answers are also spoken; off: written only (ADR-087). */
    voiceOn: boolean;
    onVoice: (on: boolean) => void;
    /** Chat or the agents, and Chat's proposal of the agents (ADR-117). */
    agent?: AgentSwitch;
    /** `alternate`: Alt+Enter, the other of queue and steer (roadmap point 5). */
    onSend: (command: string, attachments: CommandAttachment[], alternate: boolean) => void;
    /** Shown above everything else: the queue of messages (roadmap point 5). */
    above?: React.ReactNode;
    wake: { label: string } | null;
    wakeStatus: { status: ListenerStatus; detail: string } | null;
    /** The files of the commands on their way up, when they are large. */
    upload?: UploadProgress | null;
    /** "/nuova": a new conversation, done by the app itself. */
    onNewConversation?: () => void;
}

const DEFAULT_LIMITS = { max_files: 4, max_file_mb: 5, max_total_mb: 10 };

export default function CommandDock(props: Props) {
    const t = useText(TEXT);
    const a = useText(ATTACH_TEXT);
    const [text, setText] = useState("");
    const [attachments, setAttachments] = useState<CommandAttachment[]>([]);
    const [refused, setRefused] = useState<Refusal[]>([]);
    const [pasted, setPasted] = useState<string | null>(null);
    // Point 4b: the model that would get these images and cannot read them.
    const imagesUnread = useImageReader(text, attachments);
    const [pickerOpen, setPickerOpen] = useState(false);
    const [dragging, setDragging] = useState(false);
    const dragDepth = useRef(0);
    const alternate = useRef(false);
    const picker = useRef<HTMLInputElement>(null);
    const pickerGroup = useRef<HTMLDivElement>(null);
    const pickerButton = useRef<HTMLButtonElement>(null);
    const pickerId = useId();
    const slashId = useId();
    const { listening, busy, wake, wakeStatus, upload } = props;
    const limits = useInterface()?.attachments ?? DEFAULT_LIMITS;
    const canSend = !busy && (text.trim() || attachments.length > 0);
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

    /** Take what can be taken; say why for the rest. True when all went in. */
    const addAttachments = (added: CommandAttachment[]) => {
        const { accepted, refused: no } = intake(attachments, added, limits);
        setAttachments([...attachments, ...accepted]);
        setRefused(no);
        setPasted(null);
        return no.length === 0;
    };

    // Files dragged anywhere on the page attach to the command: the dock
    // shows where they go. An effect event, so a drop sees what is attached.
    const dropFiles = useEffectEvent((files: File[]) => addAttachments(files));
    useEffect(() => {
        if (busy) return;
        const files = (event: DragEvent) =>
            Array.from(event.dataTransfer?.types ?? []).includes("Files");
        const enter = (event: DragEvent) => {
            if (!files(event)) return;
            event.preventDefault();
            dragDepth.current += 1;
            setDragging(true);
        };
        const over = (event: DragEvent) => {
            if (!files(event)) return;
            event.preventDefault();
            if (event.dataTransfer) event.dataTransfer.dropEffect = "copy";
        };
        const leave = (event: DragEvent) => {
            if (!files(event)) return;
            dragDepth.current = Math.max(0, dragDepth.current - 1);
            if (dragDepth.current === 0) setDragging(false);
        };
        const drop = (event: DragEvent) => {
            if (!files(event)) return;
            event.preventDefault();
            dragDepth.current = 0;
            setDragging(false);
            dropFiles(filesOf(event.dataTransfer));
        };
        document.addEventListener("dragenter", enter);
        document.addEventListener("dragover", over);
        document.addEventListener("dragleave", leave);
        document.addEventListener("drop", drop);
        return () => {
            document.removeEventListener("dragenter", enter);
            document.removeEventListener("dragover", over);
            document.removeEventListener("dragleave", leave);
            document.removeEventListener("drop", drop);
            dragDepth.current = 0;
            setDragging(false);
        };
    }, [busy]);

    const send = (command: string) => {
        props.agent?.setProposal(null);
        props.onSend(command, attachments, alternate.current);
        alternate.current = false;
        setText("");
        setAttachments([]);
        setRefused([]);
        setPasted(null);
        setPickerOpen(false);
    };

    const slash = useSlash({
        text,
        setText,
        send: (command) => !busy && send(command),
        onNew: props.onNewConversation,
        voiceOn: props.voiceOn,
        onVoice: props.onVoice,
    });

    const onPaste = (event: React.ClipboardEvent<HTMLInputElement>) => {
        const files = filesOf(event.clipboardData);
        if (files.length > 0) {
            event.preventDefault();
            addAttachments(files);
            return;
        }
        const pastedText = event.clipboardData.getData("text/plain");
        if (pastedTextBecomesFile(pastedText)) {
            event.preventDefault();
            const file = pastedTextFile(pastedText, attachments);
            if (addAttachments([file])) setPasted(file.name);
        }
    };

    return (
        <footer
            className={`${styles.dock} ${dragging ? attach.dropping : ""}`}
            data-dragging={dragging || undefined}
        >
            {props.agent && <AgentProposal agent={props.agent} onSend={props.onSend} />}
            {props.above}
            {dragging && (
                <p className={attach.dropHint} role="status">
                    {a.drop}
                </p>
            )}
            <AttachmentStrip
                attachments={attachments}
                refused={refused}
                onRemove={(index) => {
                    setAttachments(attachments.filter((_, position) => position !== index));
                    setRefused([]);
                    setPasted(null);
                }}
                onDismiss={() => setRefused([])}
            />
            {pasted && (
                <p className={attach.note} role="status">
                    {a.pasted(pasted)}
                </p>
            )}
            {imagesUnread && (
                <p className={attach.warning} role="status">
                    {a.imagesUnread(imagesUnread)}
                </p>
            )}
            {upload && upload.total > 0 && <UploadBar upload={upload} label={a.uploading} />}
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
                        if (canSend && !slash.runLocal(text)) {
                            send(text.trim() || t.attachmentPrompt);
                        }
                    }}
                >
                    <input
                        ref={picker}
                        type="file"
                        aria-label={t.attach}
                        accept={ACCEPTED_TYPES}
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
                            // Fetched as the pointer or the focus reaches "+": open at once.
                            onPointerEnter={() => void import("./AttachmentPicker")}
                            onFocus={() => void import("./AttachmentPicker")}
                        >
                            <svg viewBox="0 0 24 24" aria-hidden="true">
                                <path d="M12 5v14M5 12h14" />
                            </svg>
                        </button>
                        {pickerOpen && !busy && (
                            <Suspense fallback={null}>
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
                            </Suspense>
                        )}
                    </div>
                    {props.agent && <AgentButton agent={props.agent} />}
                    {slash.open && (
                        <SlashMenu
                            id={slashId}
                            choices={slash.choices}
                            active={slash.active}
                            modelProblem={slash.modelProblem}
                            onPick={slash.pick}
                            onHover={slash.setActive}
                        />
                    )}
                    <input
                        aria-label={t.command}
                        autoComplete="off"
                        placeholder={t.placeholder}
                        value={text}
                        aria-autocomplete="list"
                        aria-controls={slash.open && slash.choices.length > 0 ? slashId : undefined}
                        aria-activedescendant={
                            slash.open && slash.choices[slash.active]
                                ? `${slashId}-${slash.choices[slash.active].command.id}`
                                : undefined
                        }
                        onChange={(event) => setText(event.target.value)}
                        onKeyDown={(event) => {
                            slash.onKeyDown(event);
                            if (event.key === "Enter") alternate.current = event.altKey;
                        }}
                        onPaste={onPaste}
                    />
                    <button type="submit" disabled={!canSend}>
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

function UploadBar({
    upload,
    label,
}: {
    upload: UploadProgress;
    label: (percent: number) => string;
}) {
    const percent = Math.min(100, Math.round((upload.loaded / upload.total) * 100));
    return (
        <div className={attach.upload}>
            <span id="nucleo-upload">{label(percent)}</span>
            <progress aria-labelledby="nucleo-upload" max={100} value={percent} />
        </div>
    );
}
