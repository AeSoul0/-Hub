/**
 * @file frontend/src/components/nucleo/LimitsChip.tsx
 * @description The limits chip of the Nucleo's top bar: the plan window of
 * the models in use that ends soonest, and a small menu with every chosen
 * model's windows at a glance (the chains' first entries only; a fallback
 * model's limits stay on SETTINGS, or Aurora can be asked for them).
 *
 * The backend reads the limits from the providers (ADR-099); the chip only
 * shows what arrived. It asks again every minute. With no window reported
 * yet, it is the month's spending against the budget, as before.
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
type Limit = ProviderLimits["providers"][number];
type LimitWindow = Limit["windows"][number];
type SettingsView = Schemas["SettingsView"];
type Budget = Pick<Schemas["Budget"], "month_spent" | "monthly_budget">;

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
        used: (percent: number) => `${Math.round(percent)}%`,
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
        balanceUsed: (used: number) => `$${used.toFixed(2)} used this month`,
        manage: "manage",
        month: "month",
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
        used: (percent: number) => `${Math.round(percent)}%`,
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
        balanceUsed: (used: number) => `$${used.toFixed(2)} usati questo mese`,
        manage: "gestisci",
        month: "mese",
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

/** One model's first window with something to show, or its state's reason. */
function windowScore(window: LimitWindow): number {
    // The window that ends soonest first: the fullest, then the nearest reset.
    const used = window.used_percent ?? 0;
    const reset = window.resets_in_seconds ?? Number.MAX_SAFE_INTEGER;
    return -used * 1_000_000_000 + reset;
}

export default function LimitsChip({ budget }: { budget: Budget | null }) {
    const lang = useLanguage();
    const t = TEXT[lang];
    const [limits, setLimits] = useState<ProviderLimits | null>(null);
    const [primary, setPrimary] = useState<string[]>([]);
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
            // The models in use: the first entry of each role's chain.
            const names: string[] = [];
            for (const role of ROLES) {
                const head = view.roles[role]?.chain[0] ?? "";
                const provider = head.split(":")[0].trim();
                if (provider && !names.includes(provider)) names.push(provider);
            }
            setPrimary(names);
            setLimits(next);
        } catch {
            // The chip stays the month's spending until the answers arrive.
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

    const chosen = (limits?.providers ?? []).filter((limit) => primary.includes(limit.provider));
    const windows = chosen.flatMap((limit) => limit.windows.map((window) => ({ limit, window })));
    const hasSomething =
        chosen.length > 0 && (windows.length > 0 || chosen.some((limit) => limit.balance));

    if (!hasSomething) {
        // The month's spending against the budget, until a window is reported.
        const spent = budget?.month_spent;
        if (!budget || spent == null) return null;
        return (
            <Link href="/control-plane/usage" className={styles.chip} title={t.allUsage}>
                {t.month} <b>${spent.toFixed(2)}</b> / ${budget.monthly_budget.toFixed(2)}
                <span className={styles.meter} aria-hidden="true">
                    <i
                        style={{
                            width: `${Math.min(100, (spent / Math.max(budget.monthly_budget, 0.01)) * 100)}%`,
                        }}
                    />
                </span>
            </Link>
        );
    }

    const nearest = [...windows].sort((a, b) => windowScore(a.window) - windowScore(b.window))[0];
    const nearestPercent = nearest?.window.used_percent;

    return (
        <details className={styles.limits}>
            <summary className={styles.chip} title={t.limits}>
                {nearest ? (
                    <>
                        {t.window(nearest.window.window_minutes)}{" "}
                        <b>{nearestPercent == null ? "—" : t.used(nearestPercent)}</b>
                        {nearest.window.resets_in_seconds != null && (
                            <span aria-hidden="true">
                                {" "}
                                · {t.resets(nearest.window.resets_in_seconds)}
                            </span>
                        )}
                    </>
                ) : (
                    t.limits
                )}
            </summary>
            <div className={styles.menu} role="menu">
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
                {chosen.map((limit) => {
                    const name =
                        PROVIDER_LABELS[lang][
                            limit.provider as keyof (typeof PROVIDER_LABELS)["en"]
                        ] ?? limit.provider;
                    const stateKey: StateKey | null = (STATE_KEYS as readonly string[]).includes(
                        limit.state
                    )
                        ? (limit.state as StateKey)
                        : null;
                    return (
                        <div key={limit.provider} className={styles.menuRow}>
                            <span className={styles.menuCell}>
                                <b>{name}</b>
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
                            {limit.windows.map((window, index) => (
                                <span key={index} className={styles.menuCell}>
                                    {t.window(window.window_minutes)} ·{" "}
                                    {window.used_percent == null
                                        ? "—"
                                        : t.used(window.used_percent)}
                                    {window.resets_in_seconds != null &&
                                        ` · ${t.resets(window.resets_in_seconds)}`}
                                </span>
                            ))}
                            {limit.windows.length === 0 && limit.balance && (
                                <span className={styles.menuCell}>
                                    {limit.balance.remaining != null && limit.balance.limit != null
                                        ? t.balance(limit.balance.remaining, limit.balance.limit)
                                        : limit.balance.used != null
                                          ? t.balanceUsed(limit.balance.used)
                                          : limit.balance.used_month != null
                                            ? t.balanceUsed(limit.balance.used_month)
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
