/**
 * @file frontend/src/components/control-plane/voice/VoiceExtras.tsx
 * @description The last sections of the VOCE page: a preview of the saved
 * voice in its language (ADR-034, POST /api/voice/speak with preview=true),
 * and the speech models already on disk.
 */
"use client";

import React, { useState } from "react";

import styles from "@/components/control-plane/control.module.css";
import { postJson } from "@/lib/api/client";
import { playReply } from "@/lib/nucleo/audio";
import { useLanguage, useText } from "@/lib/i18n";
import { formatBytes, type VoiceStatus } from "@/lib/nucleo/voice";

import { message, TEXT } from "./voiceText";

interface PreviewProps {
    /** The sample sentence in the language of the chosen voice. */
    sample: string;
    /** Unsaved changes: the preview speaks with the saved voice, so save first. */
    dirty: boolean;
    status: VoiceStatus | null;
    refreshStatus: () => Promise<void>;
}

export function PreviewCard({ sample, dirty, status, refreshStatus }: PreviewProps) {
    const t = useText(TEXT);
    // null: the sample sentence in the language of the chosen voice.
    const [previewText, setPreviewText] = useState<string | null>(null);
    const [previewing, setPreviewing] = useState(false);
    const [previewError, setPreviewError] = useState<string | null>(null);

    const preview = async () => {
        setPreviewing(true);
        setPreviewError(null);
        try {
            const spoken = await postJson<{ audio_base64: string; audio_mime: string }>(
                "/api/voice/speak",
                {
                    text: (previewText ?? "").trim() || sample,
                    preview: true,
                }
            );
            if (spoken.audio_base64) {
                await playReply(spoken.audio_base64, () => undefined);
            }
            void refreshStatus();
        } catch (err) {
            setPreviewError(message(err));
        } finally {
            setPreviewing(false);
        }
    };

    return (
        <section className={styles.card}>
            <h2 className={styles.h2}>{t.preview}</h2>
            <div className={styles.filters}>
                <label className={`${styles.field} ${styles.grow}`}>
                    {t.sentence}
                    <input
                        value={previewText ?? sample}
                        maxLength={300}
                        onChange={(event) => setPreviewText(event.target.value)}
                    />
                </label>
                <button
                    type="button"
                    className={styles.btn}
                    onClick={preview}
                    disabled={previewing || dirty || !status?.enabled}
                >
                    {previewing ? t.speaking : t.listen}
                </button>
            </div>
            <p className={styles.muted}>{dirty ? t.saveFirst : t.firstTime}</p>
            {previewError && (
                <p className={styles.error} role="alert">
                    {previewError}
                </p>
            )}
        </section>
    );
}

export function DownloadedCard({ status }: { status: VoiceStatus | null }) {
    const lang = useLanguage();
    const t = TEXT[lang];
    return (
        <section className={styles.card}>
            <h2 className={styles.h2}>{t.downloaded}</h2>
            {status && (status.downloaded.whisper.length || status.downloaded.piper.length) ? (
                <ul className={styles.lines}>
                    {status.downloaded.whisper.map((model) => (
                        <li key={`w-${model.name}`}>
                            <span>
                                {t.recognitionModel} · {model.name}
                            </span>
                            <b>{formatBytes(model.bytes, lang)}</b>
                        </li>
                    ))}
                    {status.downloaded.piper.map((model) => (
                        <li key={`p-${model.name}`}>
                            <span>
                                {t.piperModel} · {model.name}
                            </span>
                            <b>{formatBytes(model.bytes, lang)}</b>
                        </li>
                    ))}
                </ul>
            ) : (
                <p className={styles.muted}>{t.none}</p>
            )}
        </section>
    );
}
