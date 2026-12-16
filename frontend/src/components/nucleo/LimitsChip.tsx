/**
 * @file frontend/src/components/nucleo/LimitsChip.tsx
 * @description Provider quota and credit, grouped by the models configured for each provider.
 */
"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useState } from "react";

import { getJson } from "@/lib/api/client";
import type { Schemas } from "@/lib/api/types";
import { PROVIDER_LABELS } from "@/lib/nucleo/models";
import { catalog, useLanguage } from "@/lib/i18n";
import { useDocumentVisible } from "@/lib/useDocumentVisible";

import styles from "./top.module.css";

type ProviderLimits = Schemas["ProviderLimits"];
type SettingsView = Schemas["SettingsView"];

const POLL_MS = 60_000;

/** The roles' chains, whose first entry is the model in use for that role. */
const ROLES = ["architect", "research", "critic", "fast_worker", "triage"] as const;

const TEXT = catalog("LimitsChip.TEXT", {
    en: {
        limits: "Limits",
        window: (minutes: number | null): string =>
            minutes === 300
                ? "5 hours"
                : minutes === 10080
                  ? "Week"
                  : minutes === 43200 || minutes === 44640
                    ? "Month"
                    : "Window",
        used: (percent: number) => `${Math.max(0, Math.round(100 - percent))}%`,
        resets: (seconds: number) =>
            seconds >= 86_400
                ? `resets in ${Math.max(1, Math.round(seconds / 86_400))} d`
                : seconds >= 3_600
                  ? `resets in ${Math.max(1, Math.round(seconds / 3_600))} h`
                  : `resets in ${Math.max(1, Math.round(seconds / 60))} min`,
        limited: "limited",
        signed_out: "signed out",
        unauthorized: "key refused",
        offline: "offline",
        unavailable: "no way to read it",
        unexpected: "unreadable answer",
        noWindow: (name: string) => `${name}: the provider does not report a window`,
        balance: (remaining: number, limit: number) =>
            `$${remaining.toFixed(2)} left of $${limit.toFixed(2)}`,
        balanceUsed: (used: number) => `$${used.toFixed(2)} used`,
        counts: (remaining: number, limit: number) => `${remaining} of ${limit} left`,
        resetsAt: (time: string) => `resets at ${time}`,
        plan: "Subscription",
        key: "API key",
        manage: "manage",
        noProviders: "No usage data available yet",
        unknown: "Remaining usage unavailable",
        checked: "Last read",
        remaining: "remaining",
        refresh: "refresh now",
        refreshing: "refreshing\u2026",
        allUsage: "All providers and usage \u2192",
    },
    it: {
        limits: "Limiti",
        window: (minutes: number | null): string =>
            minutes === 300
                ? "5 ore"
                : minutes === 10080
                  ? "Settimana"
                  : minutes === 43200 || minutes === 44640
                    ? "Mese"
                    : "Finestra",
        used: (percent: number) => `${Math.max(0, Math.round(100 - percent))}%`,
        resets: (seconds: number) =>
            seconds >= 86_400
                ? `si azzera tra ${Math.max(1, Math.round(seconds / 86_400))} g`
                : seconds >= 3_600
                  ? `si azzera tra ${Math.max(1, Math.round(seconds / 3_600))} h`
                  : `si azzera tra ${Math.max(1, Math.round(seconds / 60))} min`,
        limited: "limitato",
        signed_out: "accesso finito",
        unauthorized: "chiave rifiutata",
        offline: "offline",
        unavailable: "non leggibile",
        unexpected: "risposta illeggibile",
        noWindow: (name: string) => `${name}: il provider non riporta una finestra`,
        balance: (remaining: number, limit: number) =>
            `$${remaining.toFixed(2)} su $${limit.toFixed(2)}`,
        balanceUsed: (used: number) => `$${used.toFixed(2)} usati`,
        counts: (remaining: number, limit: number) => `${remaining} su ${limit} rimanenti`,
        resetsAt: (time: string) => `si azzera alle ${time}`,
        plan: "Abbonamento",
        key: "Chiave API",
        manage: "gestisci",
        noProviders: "Nessun dato di utilizzo disponibile",
        unknown: "Residuo non disponibile",
        checked: "Ultima lettura",
        remaining: "residuo",
        refresh: "aggiorna ora",
        refreshing: "aggiorno\u2026",
        allUsage: "Tutti i provider e l'utilizzo \u2192",
    },
});

/** The limit states the chip can name, in the interface language. */
const STATE_KEYS = [
    "limited",
    "signed_out",
    "unauthorized",
    "offline",
    "unavailable",
    "unexpected",
] as const;
type StateKey = (typeof STATE_KEYS)[number];

function clock(value: string | number | null, lang: string): string | null {
    if (value == null) return null;
    const time = new Date(typeof value === "number" ? value * 1000 : value);
    return Number.isNaN(time.getTime())
        ? null
        : time.toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit" });
}

export default function LimitsChip() {
    const lang = useLanguage();
    const t = TEXT[lang];
    const [limits, setLimits] = useState<ProviderLimits | null>(null);
    const [models, setModels] = useState<Record<string, string[]>>({});
    const [refreshing, setRefreshing] = useState(false);

    const load = useCallback(async (refresh = false) => {
        try {
            const [view, next] = await Promise.all([
                getJson<SettingsView>("/api/settings"),
                getJson<ProviderLimits>(
                    refresh
                        ? "/api/settings/provider-limits?refresh=true"
                        : "/api/settings/provider-limits"
                ),
            ]);
            const names: Record<string, string[]> = {};
            for (const role of ROLES) {
                for (const target of view.roles[role]?.chain ?? []) {
                    const colon = target.indexOf(":");
                    if (colon < 1) continue;
                    const provider = target.slice(0, colon);
                    const model = target.slice(colon + 1);
                    const namesForProvider = (names[provider] ??= []);
                    if (model && !namesForProvider.includes(model)) namesForProvider.push(model);
                }
            }
            setModels(names);
            setLimits(next);
        } catch {
            // Keep the last reading on a transient error.
        }
    }, []);

    // A hidden tab asks for nothing: the moment it is shown again the tick
    // restarts and brings the answers back.
    const visible = useDocumentVisible();

    useEffect(() => {
        const first = setTimeout(() => void load(), 0);
        return () => clearTimeout(first);
    }, [load]);

    useEffect(() => {
        if (!visible) return;
        const next = setInterval(() => void load(), POLL_MS);
        return () => clearInterval(next);
    }, [visible, load]);

    const reported = limits?.providers ?? [];
    const missing = Object.keys(models).filter(
        (provider) => !reported.some((row) => row.provider === provider)
    );
    const label = (provider: string) =>
        (PROVIDER_LABELS[lang] as Record<string, string>)[provider] ?? provider;
    return (
        <details className={styles.limits}>
            <summary className={styles.chip}>{t.limits}</summary>
            <div className={styles.menu}>
                <button
                    type="button"
                    className={styles.menuRefresh}
                    disabled={refreshing}
                    onClick={() => {
                        setRefreshing(true);
                        void load(true).finally(() => setRefreshing(false));
                    }}
                >
                    {refreshing ? t.refreshing : t.refresh}
                </button>
                {reported.length === 0 && missing.length === 0 && <span>{t.noProviders}</span>}
                {missing.map((provider) => (
                    <div className={styles.menuRow} key={provider}>
                        <span className={styles.menuCell}>
                            <b>{label(provider)}</b> · {t.unknown}
                        </span>
                        <span className={styles.menuCell}>{models[provider].join(", ")}</span>
                    </div>
                ))}
                {reported.map((limit) => {
                    const name = label(limit.provider);
                    const checkedAt = clock(limit.at, lang);
                    const stateKey: StateKey | null = (STATE_KEYS as readonly string[]).includes(
                        limit.state
                    )
                        ? (limit.state as StateKey)
                        : null;
                    return (
                        <div key={limit.provider} className={styles.menuRow}>
                            <span className={styles.menuCell}>
                                <b>{name}</b>
                                {` · ${limit.kind === "plan" ? t.plan : t.key}`}
                                {stateKey && ` · ${t[stateKey]}`}
                                {limit.manage_url && (
                                    <>
                                        {" · "}
                                        <a href={limit.manage_url} target="_blank" rel="noreferrer">
                                            {t.manage}
                                        </a>
                                    </>
                                )}
                            </span>
                            {models[limit.provider]?.length > 0 && (
                                <span className={styles.menuCell}>
                                    {models[limit.provider].join(", ")}
                                </span>
                            )}
                            {checkedAt && (
                                <span className={styles.menuCell}>
                                    {t.checked} · {checkedAt}
                                </span>
                            )}
                            {limit.windows.map((window, index) => {
                                const resetAt = clock(window.resets_at, lang);
                                const title =
                                    window.name &&
                                    (limit.provider === "gemini_plan" || limit.kind !== "plan")
                                        ? window.name
                                        : t.window(window.window_minutes);
                                const usage =
                                    window.used_percent != null
                                        ? `${t.used(window.used_percent)} ${t.remaining}`
                                        : window.remaining != null && window.limit != null
                                          ? t.counts(window.remaining, window.limit)
                                          : t.unknown;
                                const reset =
                                    window.resets_in_seconds != null
                                        ? t.resets(window.resets_in_seconds)
                                        : resetAt && t.resetsAt(resetAt);
                                return (
                                    <span key={index} className={styles.menuCell}>
                                        {window.model && `${window.model} · `}
                                        {title} · {usage}
                                        {reset && ` · ${reset}`}
                                    </span>
                                );
                            })}
                            {limit.windows.length === 0 && limit.balance && (
                                <span className={styles.menuCell}>
                                    {limit.balance.remaining != null && limit.balance.limit != null
                                        ? t.balance(limit.balance.remaining, limit.balance.limit)
                                        : limit.balance.used != null
                                          ? t.balanceUsed(limit.balance.used)
                                          : t.noWindow(name)}
                                </span>
                            )}
                            {limit.windows.length === 0 && !limit.balance && (
                                <span className={styles.menuCell}>{t.noWindow(name)}</span>
                            )}
                        </div>
                    );
                })}
                {/* Every provider, ÆHub's own use and when each was read (point 7). */}
                <div className={styles.menuRow}>
                    <Link href="/control-plane/usage" className={styles.menuCell}>
                        {t.allUsage}
                    </Link>
                </div>
            </div>
        </details>
    );
}
