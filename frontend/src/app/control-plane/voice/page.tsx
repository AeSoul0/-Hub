/**
 * @file frontend/src/app/control-plane/voice/page.tsx
 * @description Voice (F3, ADR-021, ADR-024): speech recognition model and
 * language, the voice of the replies (Piper on this computer or, optional,
 * ElevenLabs or SpaceXAI, ADR-038) and the language it speaks, a preview in that language
 * (ADR-034), the wake word (N2, ADR-041) and the speech models already on disk.
 *
 * Reads GET /api/voice and the "voice" group of GET /api/settings; saves
 * through PUT /api/settings (applied to the next sentence, no restart). The
 * ElevenLabs and SpaceXAI keys go to the OS keyring (PUT /api/desktop/secrets) and is
 *
 * Z2: each section is its own component in components/control-plane/voice/.
 */
"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";

import { useDesktopMode } from "@/components/control-plane/DesktopKeys";
import styles from "@/components/control-plane/control.module.css";
import ReplyVoice from "@/components/control-plane/voice/ReplyVoice";
import { DownloadedCard, PreviewCard } from "@/components/control-plane/voice/VoiceExtras";
import { StatusBadge } from "@/components/control-plane/voice/VoiceParts";
import VoiceSettings from "@/components/control-plane/voice/VoiceSettings";
import { TEXT } from "@/components/control-plane/voice/voiceText";
import { getJson } from "@/lib/api/client";
import { useSettings } from "@/lib/api/settings";
import { useLanguage } from "@/lib/i18n";
import { issueText } from "@/lib/nucleo/models";
import {
    piperLanguage,
    previewText as sampleSentence,
    voiceChanges,
    voiceForm,
    type VoiceForm,
    type VoiceStatus,
} from "@/lib/nucleo/voice";

export default function VoicePage() {
    const lang = useLanguage();
    const t = TEXT[lang];
    const { view, error, save } = useSettings();
    const desktop = useDesktopMode();
    const [status, setStatus] = useState<VoiceStatus | null>(null);
    const [form, setForm] = useState<VoiceForm | null>(null);
    const [errors, setErrors] = useState<Record<string, string>>({});
    const [note, setNote] = useState<string | null>(null);
    const [busy, setBusy] = useState(false);

    const saved = useMemo(() => (view ? voiceForm(view.settings) : null), [view]);
    const changes = useMemo(() => (saved && form ? voiceChanges(saved, form) : {}), [saved, form]);
    const dirty = Object.keys(changes).length > 0;

    const refreshStatus = useCallback(async () => {
        try {
            setStatus(await getJson<VoiceStatus>("/api/voice"));
        } catch {
            setStatus(null);
        }
    }, []);

    useEffect(() => {
        const first = setTimeout(refreshStatus, 0);
        return () => clearTimeout(first);
    }, [refreshStatus]);

    // The form starts from the saved values, and again after each save.
    useEffect(() => {
        if (saved) {
            const reset = setTimeout(() => setForm(saved), 0);
            return () => clearTimeout(reset);
        }
    }, [saved]);

    const set = (name: keyof VoiceForm, value: string) => {
        setForm((current) => (current ? { ...current, [name]: value } : current));
        setNote(null);
    };

    const submit = async (event: React.FormEvent) => {
        event.preventDefault();
        if (!dirty) {
            return;
        }
        setBusy(true);
        const outcome = await save(changes);
        setBusy(false);
        setErrors(outcome.errors);
        setNote(outcome.ok ? t.saved : (outcome.message ?? t.notSaved));
        if (outcome.ok) {
            void refreshStatus();
        }
    };

    const sample = sampleSentence(
        form?.AEHUB_TTS_ENGINE === "elevenlabs"
            ? null
            : form?.AEHUB_TTS_ENGINE === "spacexai"
              ? form.AEHUB_SPACEXAI_LANGUAGE
              : form
                ? piperLanguage(form.AEHUB_TTS_VOICE)
                : null,
        lang
    );

    if (error) {
        return (
            <main className={styles.page}>
                <p className={styles.error}>
                    {t.unavailable} {error}
                </p>
            </main>
        );
    }

    if (!view || !form) {
        return (
            <main className={styles.page}>
                <p className={styles.muted}>{t.loading}</p>
            </main>
        );
    }

    const voiceIssues = view.issues.filter((issue) => issue.code.startsWith("voice"));
    const sections = { form, set, errors, status };

    return (
        <main className={styles.page}>
            <div className={styles.head}>
                <h1 className={styles.title}>{t.title}</h1>
                <StatusBadge status={status} />
            </div>

            {voiceIssues.map((issue) => (
                <p
                    key={issue.code}
                    className={issue.severity === "error" ? styles.error : styles.warn}
                >
                    {issueText(issue, lang)}
                </p>
            ))}

            <form onSubmit={submit} className={styles.stack} aria-label={t.form}>
                <VoiceSettings {...sections} />

                <ReplyVoice
                    {...sections}
                    desktop={desktop}
                    busy={busy}
                    onBusy={setBusy}
                    onNote={setNote}
                    refreshStatus={refreshStatus}
                />

                <div className={styles.row}>
                    <button
                        type="submit"
                        className={`${styles.btn} ${styles.go}`}
                        disabled={busy || !dirty}
                    >
                        {t.save}
                    </button>
                    {dirty && (
                        <button
                            type="button"
                            className={styles.btn}
                            onClick={() => saved && setForm(saved)}
                        >
                            {t.cancel}
                        </button>
                    )}
                    {note && (
                        <span className={styles.muted} role="status">
                            {note}
                        </span>
                    )}
                </div>
            </form>

            <PreviewCard
                sample={sample}
                dirty={dirty}
                status={status}
                refreshStatus={refreshStatus}
            />

            <DownloadedCard status={status} />
        </main>
    );
}
