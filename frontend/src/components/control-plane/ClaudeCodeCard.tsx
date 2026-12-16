/**
 * @file frontend/src/components/control-plane/ClaudeCodeCard.tsx
 * @description The owner's Claude plan through Claude Code (ADR-100), on
 * SETTINGS: whether Claude Code is installed and signed in with a Claude
 * plan, "Sign in" (a terminal with `claude auth login`, or the command to
 * type), the plan's windows when Claude Code reported them, "Manage usage".
 *
 * ÆHub never sees the Claude password or token: the sign-in is Claude
 * Code's own. After "Sign in" the card asks again every few seconds, for a
 * while, so the page changes by itself when the sign-in is done.
 */
"use client";

import { useSignInReturn } from "@/lib/signInReturn";
import React, { useCallback, useEffect, useRef, useState } from "react";

import styles from "@/components/control-plane/control.module.css";
import Badge from "@/components/ui/Badge";
import Button from "@/components/ui/Button";
import Card from "@/components/ui/Card";
import { getJson, postJson } from "@/lib/api/client";
import type { Schemas } from "@/lib/api/types";
import { catalog, useLanguage } from "@/lib/i18n";

export type ClaudeCodeStatus = Schemas["ClaudeCodeStatus"];
type Window = ClaudeCodeStatus["windows"][number];

const POLL_MS = 4000;
const POLL_TRIES = 45;

const TEXT = catalog("ClaudeCodeCard.TEXT", {
    en: {
        title: "Claude plan (Claude Code)",
        help: "Use your Claude plan (Pro or Max) for the models through Claude Code, Anthropic's own program: requests count toward your plan's limits, not toward a bill. ÆHub never sees your Claude password or token: you sign in inside Claude Code. Add claude_code models to the roles below once signed in.",
        checking: "Checking Claude Code…",
        missing: "Claude Code is not installed on this computer.",
        install: "How to install it",
        installed: (version: string) =>
            `Claude Code ${version} is installed, but not signed in with a Claude plan.`,
        otherMethod: (method: string) =>
            `Claude Code is signed in with ${method}, which is billed per token: sign in with your Claude plan to use it here.`,
        connected: (version: string) => `Using Claude plan · Claude Code ${version}`,
        error: (code: string) => `Claude Code did not answer (${code}).`,
        signIn: "Sign in",
        recheck: "Check again",
        opened: "A terminal opened with Claude Code's sign-in: finish it there. This card updates by itself.",
        typeIt: "Type this in a terminal, finish the sign-in, then check again:",
        copy: "Copy",
        copied: "Copied",
        limits: "Limits",
        limitsHelp:
            "The plan's five-hour and weekly limits apply, shared with your other Claude apps. Anthropic gives apps no way to read what is left: the windows appear here once Claude Code reports them during a run.",
        limit: {
            limit: (at: string) =>
                `Plan limit reached at ${at}: runs moved to the next model of each chain.`,
            signed_out: (at: string) =>
                `At ${at} Claude Code was no longer signed in: sign in again.`,
            error: (at: string) =>
                `At ${at} Claude Code could not answer a turn: runs moved to the next model.`,
            not_installed: (at: string) => `At ${at} Claude Code was not found on this computer.`,
        },
        window: (minutes: number | null): string =>
            minutes === 300 ? "5 hours" : minutes === 10080 ? "Week" : "Window",
        used: (percent: number) => `${Math.round(percent)}% used`,
        resets: (seconds: number) =>
            seconds >= 86400
                ? `resets in ${Math.round(seconds / 86400)} d`
                : `resets in ${Math.max(1, Math.round(seconds / 3600))} h`,
        reportedAt: (at: string) => `as reported at ${at}`,
        manage: "Manage usage",
        failed: "Not done:",
    },
    it: {
        title: "Piano Claude (Claude Code)",
        help: "Usa il tuo piano Claude (Pro o Max) per i modelli tramite Claude Code, il programma di Anthropic: le richieste contano sui limiti del piano, non su una fattura. ÆHub non vede mai la tua password o il tuo token di Claude: l'accesso lo fai dentro Claude Code. Dopo l'accesso, aggiungi i modelli claude_code ai ruoli qui sotto.",
        checking: "Controllo Claude Code…",
        missing: "Claude Code non è installato su questo computer.",
        install: "Come installarlo",
        installed: (version: string) =>
            `Claude Code ${version} è installato, ma non ha fatto l'accesso con un piano Claude.`,
        otherMethod: (method: string) =>
            `Claude Code ha fatto l'accesso con ${method}, che si paga a token: accedi con il tuo piano Claude per usarlo qui.`,
        connected: (version: string) => `Piano Claude in uso · Claude Code ${version}`,
        error: (code: string) => `Claude Code non ha risposto (${code}).`,
        signIn: "Accedi",
        recheck: "Ricontrolla",
        opened: "Si è aperto un terminale con l'accesso di Claude Code: completalo lì. Questa scheda si aggiorna da sola.",
        typeIt: "Scrivi questo in un terminale, completa l'accesso, poi ricontrolla:",
        copy: "Copia",
        copied: "Copiato",
        limits: "Limiti",
        limitsHelp:
            "Valgono i limiti di cinque ore e settimanali del piano, condivisi con le altre app Claude. Anthropic non dà alle app un modo di leggere quanto resta: le finestre compaiono qui quando Claude Code le riporta durante una run.",
        limit: {
            limit: (at: string) =>
                `Limite del piano raggiunto alle ${at}: le run sono passate al modello successivo di ogni catena.`,
            signed_out: (at: string) =>
                `Alle ${at} Claude Code non aveva più l'accesso: accedi di nuovo.`,
            error: (at: string) =>
                `Alle ${at} Claude Code non ha saputo rispondere a un turno: le run sono passate al modello successivo.`,
            not_installed: (at: string) => `Alle ${at} Claude Code non era su questo computer.`,
        },
        window: (minutes: number | null): string =>
            minutes === 300 ? "5 ore" : minutes === 10080 ? "Settimana" : "Finestra",
        used: (percent: number) => `${Math.round(percent)}% usato`,
        resets: (seconds: number) =>
            seconds >= 86400
                ? `si azzera tra ${Math.round(seconds / 86400)} g`
                : `si azzera tra ${Math.max(1, Math.round(seconds / 3600))} h`,
        reportedAt: (at: string) => `come riportato alle ${at}`,
        manage: "Gestisci l'uso",
        failed: "Non fatto:",
    },
});

function errorText(error: unknown): string {
    return error instanceof Error ? error.message : String(error);
}

function clock(seconds: number, lang: string): string {
    return new Date(seconds * 1000).toLocaleTimeString(lang, {
        hour: "2-digit",
        minute: "2-digit",
    });
}

function UsageWindow({ window, lang }: { window: Window; lang: "en" | "it" }) {
    const t = TEXT[lang];
    const percent = window.used_percent ?? 0;
    const label = t.window(window.window_minutes);
    return (
        <div className={styles.stack} style={{ gap: 4 }}>
            <span className={styles.muted}>
                {label} · {window.used_percent == null ? "—" : t.used(percent)}
                {window.resets_in_seconds != null && ` · ${t.resets(window.resets_in_seconds)}`}
            </span>
            <progress max={100} value={percent} aria-label={`${label}: ${t.used(percent)}`} />
        </div>
    );
}

export default function ClaudeCodeCard({ onChange }: { onChange?: () => void }) {
    const lang = useLanguage();
    const t = TEXT[lang];
    const [status, setStatus] = useState<ClaudeCodeStatus | null>(null);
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
                    ? await getJson<ClaudeCodeStatus>("/api/models/claude-code?refresh=true")
                    : await getJson<ClaudeCodeStatus>("/api/models/claude-code");
                // Signed in or out since the last look: the roles may offer it now.
                if (wasPlan.current !== null && wasPlan.current !== next.check.plan) onChange?.();
                wasPlan.current = next.check.plan;
                setStatus(next);
                if (next.check.plan) {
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

    // After "Sign in": ask again for a while, until Claude Code is signed in.
    useEffect(() => {
        if (polls <= 0) return;
        const next = setTimeout(() => {
            setPolls((left) => left - 1);
            void load(true);
        }, POLL_MS);
        return () => clearTimeout(next);
    }, [polls, load]);

    const probeOnReturn = useCallback(() => {
        if (polls > 0) void load(true);
    }, [load, polls]);
    const signInLeft = useSignInReturn(probeOnReturn);

    const signIn = async () => {
        setBusy(true);
        setNote("");
        try {
            const done = await postJson<Schemas["ClaudeCodeLogin"]>(
                "/api/models/claude-code/login",
                {}
            );
            setCommand(done.opened ? "" : done.command);
            setNote(done.opened ? t.opened : "");
            signInLeft();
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
            {check?.installed && !check.plan && (
                <p className={styles.warn}>
                    {check.signed_in && check.auth_method
                        ? t.otherMethod(check.auth_method)
                        : check.error
                          ? t.error(check.error)
                          : t.installed(version)}
                </p>
            )}
            {status && check?.plan && (
                <div className={styles.stack}>
                    <p className={styles.muted}>
                        <Badge tone="ok">{t.connected(version)}</Badge>
                    </p>
                    <h3 className={styles.h2}>{t.limits}</h3>
                    {status.limit && (
                        <p className={styles.warn} role="alert">
                            {t.limit[status.limit.kind as keyof typeof t.limit]?.(
                                clock(status.limit.at, lang)
                            ) ?? status.limit.code}{" "}
                            {manage}
                        </p>
                    )}
                    {status.windows.map((window) => (
                        <UsageWindow key={window.name} window={window} lang={lang} />
                    ))}
                    {status.windows_at && (
                        <span className={styles.help}>
                            {t.reportedAt(clock(status.windows_at, lang))}
                        </span>
                    )}
                    <p className={styles.help}>
                        {t.limitsHelp} {!status.limit && manage}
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
                    {check?.installed && !check.plan && (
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
