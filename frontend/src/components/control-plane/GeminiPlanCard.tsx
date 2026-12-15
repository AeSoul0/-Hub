/**
 * @file frontend/src/components/control-plane/GeminiPlanCard.tsx
 * @description The owner's Gemini plan through the Antigravity CLI (ADR-102),
 * on SETTINGS: whether `agy` is installed and has a sign-in cached, "Sign
 * in" (a terminal with an interactive `agy` session, or the command to
 * type), "Manage usage".
 *
 * ÆHub never reads the Google credentials: the sign-in is the program's own
 * (they stay in the computer's keyring, cached when the owner signs in
 * inside the interactive session). After "Sign in" the card asks again every
 * few seconds, for a while, so the page changes by itself when the sign-in
 * is done. The plan's quota windows, when the program reports them, are what
 * the limits chip shows.
 */
"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";

import styles from "@/components/control-plane/control.module.css";
import Badge from "@/components/ui/Badge";
import Button from "@/components/ui/Button";
import Card from "@/components/ui/Card";
import { getJson, postJson } from "@/lib/api/client";
import type { Schemas } from "@/lib/api/types";
import { catalog, useLanguage } from "@/lib/i18n";

export type GeminiPlanStatus = Schemas["GeminiPlanStatus"];

const POLL_MS = 4000;
const POLL_TRIES = 45;

const TEXT = catalog("GeminiPlanCard.TEXT", {
    en: {
        title: "Gemini plan (Antigravity)",
        help: "Use your Gemini plan through Antigravity, Google's own program: requests count toward your plan, not toward a bill. ÆHub never reads your credentials: you sign in inside Antigravity, on this computer. Add gemini_plan models to the roles below once signed in.",
        checking: "Checking Antigravity\u2026",
        missing: "The Antigravity CLI (agy) is not installed on this computer.",
        install: "How to install it",
        installed: (version: string) =>
            `Antigravity ${version} is installed, but has no sign-in cached to answer with.`,
        connected: (version: string) => `Using Gemini plan \u00b7 Antigravity ${version}`,
        error: (code: string) => `Antigravity did not answer (${code}).`,
        signIn: "Sign in",
        recheck: "Check again",
        opened: "A terminal opened with Antigravity: sign in there, then leave it. This card updates by itself.",
        typeIt: "Type this in a terminal, sign in inside the session, then check again:",
        copy: "Copy",
        copied: "Copied",
        limitsHelp:
            "The plan's limits apply, shared with your other Gemini apps. When Antigravity reports what is left of the quota, the limits chip shows it; otherwise the runs stop on the budget you set below.",
        manage: "Manage usage",
        failed: "Not done:",
    },
    it: {
        title: "Piano Gemini (Antigravity)",
        help: "Usa il tuo piano Gemini tramite Antigravity, il programma di Google: le richieste contano sul piano, non su una fattura. \u00c6Hub non legge mai le tue credenziali: l'accesso lo fai dentro Antigravity, su questo computer. Dopo l'accesso, aggiungi i modelli gemini_plan ai ruoli qui sotto.",
        checking: "Controllo Antigravity\u2026",
        missing: "La CLI di Antigravity (agy) non \u00e8 installata su questo computer.",
        install: "Come installarla",
        installed: (version: string) =>
            `Antigravity ${version} \u00e8 installata, ma non ha un accesso memorizzato per rispondere.`,
        connected: (version: string) => `Piano Gemini in uso \u00b7 Antigravity ${version}`,
        error: (code: string) => `Antigravity non ha risposto (${code}).`,
        signIn: "Accedi",
        recheck: "Ricontrolla",
        opened: "Si \u00e8 aperto un terminale con Antigravity: fai l'accesso l\u00ec, poi chiudi. Questa scheda si aggiorna da sola.",
        typeIt: "Scrivi questo in un terminale, fai l'accesso nella sessione, poi ricontrolla:",
        copy: "Copia",
        copied: "Copiato",
        limitsHelp:
            "Valgono i limiti del piano, condivisi con le altre app Gemini. Quando Antigravity dice quanto resta della quota, la chip dei limiti lo mostra; altrimenti le run si fermano sul budget che imposti qui sotto.",
        manage: "Gestisci l'uso",
        failed: "Non fatto:",
    },
});

function errorText(error: unknown): string {
    return error instanceof Error ? error.message : String(error);
}

export default function GeminiPlanCard({ onChange }: { onChange?: () => void }) {
    const lang = useLanguage();
    const t = TEXT[lang];
    const [status, setStatus] = useState<GeminiPlanStatus | null>(null);
    const [note, setNote] = useState("");
    const [busy, setBusy] = useState(false);
    const [command, setCommand] = useState("");
    const [copied, setCopied] = useState(false);
    const [polls, setPolls] = useState(0);
    const wasPlan = useRef<boolean | null>(null);

    const load = useCallback(
        async (refresh: boolean) => {
            try {
                const next = refresh
                    ? await getJson<GeminiPlanStatus>("/api/models/gemini-plan?refresh=true")
                    : await getJson<GeminiPlanStatus>("/api/models/gemini-plan");
                // Signed in or out since the last look: the roles may offer it now.
                if (wasPlan.current !== null && wasPlan.current !== next.check.signed_in)
                    onChange?.();
                wasPlan.current = next.check.signed_in;
                setStatus(next);
                if (next.check.signed_in) {
                    // Signed in: the sign-in's instructions are done with.
                    setPolls(0);
                    setCommand("");
                    setNote("");
                }
            } catch (error) {
                setNote(`${TEXT[lang].failed} ${errorText(error)}`);
            }
        },
        [lang, onChange]
    );

    useEffect(() => {
        const first = setTimeout(() => void load(false), 0);
        return () => clearTimeout(first);
    }, [load]);

    // After "Sign in": ask again for a while, until a sign-in is cached.
    useEffect(() => {
        if (polls <= 0) return;
        const next = setTimeout(() => {
            setPolls((left) => left - 1);
            void load(true);
        }, POLL_MS);
        return () => clearTimeout(next);
    }, [polls, load]);

    const signIn = async () => {
        setBusy(true);
        setNote("");
        try {
            const done = await postJson<Schemas["GeminiPlanLogin"]>(
                "/api/models/gemini-plan/login",
                {}
            );
            setCommand(done.opened ? "" : done.command);
            setNote(done.opened ? t.opened : "");
            setPolls(POLL_TRIES);
        } catch (error) {
            setNote(`${t.failed} ${errorText(error)}`);
        } finally {
            setBusy(false);
        }
    };

    const recheck = async () => {
        setBusy(true);
        await load(true);
        setBusy(false);
    };

    const copy = async () => {
        try {
            await navigator.clipboard.writeText(command);
            setCopied(true);
        } catch {
            setCopied(false);
        }
    };

    const check = status?.check;
    const manage = status && (
        <a className={styles.link} href={status.usage_page} target="_blank" rel="noreferrer">
            {t.manage}
        </a>
    );
    const version = check?.version ?? "";

    return (
        <Card as="section" aria-label={t.title}>
            <h2 className={styles.h2}>{t.title}</h2>
            <p className={styles.help}>{t.help}</p>
            {!status && (
                <p className={styles.skeleton}>
                    <span className="visuallyHidden">{t.checking}</span>
                </p>
            )}
            {status && check && !check.installed && (
                <p className={styles.warn}>
                    {check.error ? t.error(check.error) : t.missing}{" "}
                    <a
                        className={styles.link}
                        href={status.install_page}
                        target="_blank"
                        rel="noreferrer"
                    >
                        {t.install}
                    </a>
                </p>
            )}
            {check?.installed && !check.signed_in && (
                <p className={styles.warn}>
                    {check.error ? t.error(check.error) : t.installed(version)}
                </p>
            )}
            {status && check?.signed_in && (
                <div className={styles.stack}>
                    <p className={styles.muted}>
                        <Badge tone="ok">{t.connected(version)}</Badge>
                    </p>
                    <p className={styles.help}>
                        {t.limitsHelp} {manage}
                    </p>
                </div>
            )}
            {command && (
                <div className={styles.stack}>
                    <span className={styles.help}>{t.typeIt}</span>
                    <div className={styles.row}>
                        <code className={styles.mono}>{command}</code>
                        <Button onClick={() => void copy()}>{copied ? t.copied : t.copy}</Button>
                    </div>
                </div>
            )}
            {status && (
                <div className={styles.row}>
                    {check?.installed && !check.signed_in && (
                        <Button variant="go" disabled={busy} onClick={() => void signIn()}>
                            {t.signIn}
                        </Button>
                    )}
                    <Button disabled={busy} onClick={() => void recheck()}>
                        {t.recheck}
                    </Button>
                </div>
            )}
            {note && (
                <p className={styles.help} role="status">
                    {note}
                </p>
            )}
        </Card>
    );
}
