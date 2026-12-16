/**
 * @file frontend/src/components/control-plane/ProviderLimitsCard.tsx
 * @description What is left of each model provider in use (ADR-099), on
 * SETTINGS: the ChatGPT plan's five-hour and weekly windows, OpenRouter's
 * key credit, Anthropic's rate limits, or "not available" when the
 * provider has no official way to tell an app. Never a guessed number.
 *
 * The backend asks only official endpoints, with the keys in the keyring;
 * "Check again" asks them again instead of the minute-old answer.
 */
"use client";

import React, { useCallback, useEffect, useState } from "react";

import styles from "@/components/control-plane/control.module.css";
import Badge from "@/components/ui/Badge";
import Button from "@/components/ui/Button";
import Card from "@/components/ui/Card";
import { getJson } from "@/lib/api/client";
import type { Schemas } from "@/lib/api/types";
import { catalog, useLanguage } from "@/lib/i18n";
import { errorMessage } from "@/lib/errors";

export type ProviderLimits = Schemas["ProviderLimits"];
type Limit = ProviderLimits["providers"][number];
type LimitWindow = Limit["windows"][number];

const TEXT = catalog("ProviderLimitsCard.TEXT", {
    en: {
        title: "Limits per provider",
        help: "What is left of each provider you use, from each provider's official endpoint. When a provider does not tell apps, it says so: check its own site.",
        none: "No provider in use yet: add a key, or connect the ChatGPT or Claude plan.",
        refresh: "Check again",
        names: {
            chatgpt: "ChatGPT plan",
            claude_code: "Claude plan (Claude Code)",
            anthropic: "Anthropic",
            openai: "OpenAI",
            openrouter: "OpenRouter",
            groq: "Groq",
            google: "Google Gemini",
            mistral: "Mistral",
        },
        state: {
            ok: "ok",
            unavailable: "not available",
            offline: "offline",
            unauthorized: "key refused",
            signed_out: "signed out",
            limited: "limit reached",
            unexpected: "unexpected answer",
        },
        reason: {
            no_official_endpoint:
                "OpenAI gives apps no endpoint for the five-hour and weekly limits: they appear here only when OpenAI's answers carry them. ChatGPT's usage page always has them.",
            no_balance_endpoint: "This provider has no official endpoint for the credit left.",
            no_key_limit:
                "This key has no spending limit: the account's credit needs a management key, which ÆHub does not keep.",
            plan_use_not_allowed: "Plan use was not allowed: continue with ChatGPT again.",
            offline: "Not reachable now: checked again later.",
            unauthorized: "The key was refused or has expired: change it under Keys.",
            signed_out: "OpenAI ended the sign-in: continue with ChatGPT again.",
            limited: "The plan refused a request: runs moved to the next model.",
            unexpected: "The provider answered in a way ÆHub cannot read.",
            claude_windows_unreported:
                "Anthropic gives apps no endpoint for the plan's usage: the five-hour and weekly windows appear here once Claude Code reports them during a run. Claude's usage page always has them.",
            claude_signed_out:
                "Claude Code is no longer signed in: sign in again under Claude plan.",
            claude_limited:
                "The Claude plan's limit was reached: runs moved to the next model until it resets.",
        },
        anthropicRates: "Rate limits from the last answer (Anthropic SDK):",
        window: (name: string, minutes: number | null) =>
            minutes === 300
                ? "5 hours"
                : minutes === 10080
                  ? "Week"
                  : minutes
                    ? `${Math.round(minutes / 60)} h`
                    : name === "requests"
                      ? "Requests per minute"
                      : name === "tokens"
                        ? "Tokens per minute"
                        : name === "input-tokens"
                          ? "Input tokens per minute"
                          : name === "output-tokens"
                            ? "Output tokens per minute"
                            : name,
        used: (percent: number) => `${Math.round(percent)}% used`,
        left: (remaining: string, limit: string) => `${remaining} of ${limit} left`,
        resetsIn: (seconds: number) =>
            seconds >= 86400
                ? `resets in ${Math.round(seconds / 86400)} d`
                : `resets in ${Math.max(1, Math.round(seconds / 3600))} h`,
        resetsAt: (at: string) => `resets at ${at}`,
        credit: (remaining: string, limit: string) => `${remaining} left of ${limit}`,
        creditUsed: (used: string) => `${used} used`,
        creditMonth: (used: string) => `${used} this month`,
        checkedAt: (at: string) => `as of ${at}`,
        manage: "Manage usage",
        failed: "Not loaded:",
    },
    it: {
        title: "Limiti per provider",
        help: "Quanto resta di ogni provider che usi, dall'endpoint ufficiale di ciascuno. Quando un provider non lo dice alle app, lo trovi scritto: controlla il suo sito.",
        none: "Nessun provider in uso: aggiungi una chiave, o collega il piano ChatGPT o Claude.",
        refresh: "Controlla di nuovo",
        names: {
            chatgpt: "Piano ChatGPT",
            claude_code: "Piano Claude (Claude Code)",
            anthropic: "Anthropic",
            openai: "OpenAI",
            openrouter: "OpenRouter",
            groq: "Groq",
            google: "Google Gemini",
            mistral: "Mistral",
        },
        state: {
            ok: "ok",
            unavailable: "non disponibile",
            offline: "offline",
            unauthorized: "chiave rifiutata",
            signed_out: "accesso chiuso",
            limited: "limite raggiunto",
            unexpected: "risposta inattesa",
        },
        reason: {
            no_official_endpoint:
                "OpenAI non dà alle app un endpoint per i limiti di cinque ore e settimanali: compaiono qui solo quando le risposte di OpenAI li riportano. La pagina d'uso di ChatGPT li ha sempre.",
            no_balance_endpoint:
                "Questo provider non ha un endpoint ufficiale per il credito residuo.",
            no_key_limit:
                "Questa chiave non ha un limite di spesa: il credito dell'account richiede una chiave di gestione, che ÆHub non tiene.",
            plan_use_not_allowed:
                "L'uso del piano non è stato consentito: continua di nuovo con ChatGPT.",
            offline: "Non raggiungibile ora: riprova più tardi.",
            unauthorized: "La chiave è stata rifiutata o è scaduta: cambiala in Chiavi.",
            signed_out: "OpenAI ha chiuso l'accesso: continua di nuovo con ChatGPT.",
            limited:
                "Il piano ha rifiutato una richiesta: le run sono passate al modello successivo.",
            unexpected: "Il provider ha risposto in un modo che ÆHub non sa leggere.",
            claude_windows_unreported:
                "Anthropic non dà alle app un endpoint per l'uso del piano: le finestre di cinque ore e settimanali compaiono qui quando Claude Code le riporta durante una run. La pagina d'uso di Claude le ha sempre.",
            claude_signed_out: "Claude Code non ha più l'accesso: rifallo in Piano Claude.",
            claude_limited:
                "Il limite del piano Claude è stato raggiunto: le run passano al modello successivo finché non si azzera.",
        },
        anthropicRates: "Limiti di frequenza dall'ultima risposta (SDK Anthropic):",
        window: (name: string, minutes: number | null) =>
            minutes === 300
                ? "5 ore"
                : minutes === 10080
                  ? "Settimana"
                  : minutes
                    ? `${Math.round(minutes / 60)} h`
                    : name === "requests"
                      ? "Richieste al minuto"
                      : name === "tokens"
                        ? "Token al minuto"
                        : name === "input-tokens"
                          ? "Token in ingresso al minuto"
                          : name === "output-tokens"
                            ? "Token in uscita al minuto"
                            : name,
        used: (percent: number) => `${Math.round(percent)}% usato`,
        left: (remaining: string, limit: string) => `restano ${remaining} su ${limit}`,
        resetsIn: (seconds: number) =>
            seconds >= 86400
                ? `si azzera tra ${Math.round(seconds / 86400)} g`
                : `si azzera tra ${Math.max(1, Math.round(seconds / 3600))} h`,
        resetsAt: (at: string) => `si azzera alle ${at}`,
        credit: (remaining: string, limit: string) => `restano ${remaining} su ${limit}`,
        creditUsed: (used: string) => `${used} usati`,
        creditMonth: (used: string) => `${used} questo mese`,
        checkedAt: (at: string) => `aggiornato alle ${at}`,
        manage: "Gestisci l'uso",
        failed: "Non caricato:",
    },
});

const TONE: Record<string, string> = {
    ok: "ok",
    unavailable: "",
    offline: "warn",
    limited: "warn",
    unexpected: "warn",
    unauthorized: "bad",
    signed_out: "bad",
};

function clock(at: number | string, lang: string): string {
    const date = typeof at === "number" ? new Date(at * 1000) : new Date(at);
    return Number.isNaN(date.getTime())
        ? ""
        : date.toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit" });
}

function money(value: number, currency: string, lang: string): string {
    return new Intl.NumberFormat(lang, { style: "currency", currency }).format(value);
}

function count(value: number, lang: string): string {
    return new Intl.NumberFormat(lang).format(value);
}

function WindowLine({ window, lang }: { window: LimitWindow; lang: "en" | "it" }) {
    const t = TEXT[lang];
    const label = t.window(window.name, window.window_minutes);
    const percent = window.used_percent;
    const parts = [label];
    if (window.remaining != null && window.limit != null) {
        parts.push(t.left(count(window.remaining, lang), count(window.limit, lang)));
    } else if (percent != null) {
        parts.push(t.used(percent));
    }
    if (window.resets_in_seconds != null) {
        parts.push(t.resetsIn(window.resets_in_seconds));
    } else if (window.resets_at && clock(window.resets_at, lang)) {
        parts.push(t.resetsAt(clock(window.resets_at, lang)));
    }
    return (
        <div className={styles.stack} style={{ gap: 4 }}>
            <span className={styles.muted}>{parts.join(" · ")}</span>
            {percent != null && (
                <progress max={100} value={percent} aria-label={`${label}: ${t.used(percent)}`} />
            )}
        </div>
    );
}

function reasonText(limit: Limit, lang: "en" | "it"): string {
    const reasons = TEXT[lang].reason as Record<string, string>;
    return reasons[limit.reason] ?? reasons[limit.state] ?? "";
}

function ProviderLine({ limit, lang }: { limit: Limit; lang: "en" | "it" }) {
    const t = TEXT[lang];
    const name = (t.names as Record<string, string>)[limit.provider] ?? limit.provider;
    const state = (t.state as Record<string, string>)[limit.state] ?? limit.state;
    const balance = limit.balance;
    const reason = reasonText(limit, lang);
    return (
        <div className={styles.stack} aria-label={name} role="group">
            <p className={styles.muted}>
                <strong>{name}</strong> <Badge tone={TONE[limit.state]}>{state}</Badge>
                {limit.at != null && clock(limit.at, lang) && (
                    <span className={styles.help}> · {t.checkedAt(clock(limit.at, lang))}</span>
                )}
            </p>
            {balance && (
                <p className={styles.muted}>
                    {[
                        balance.remaining != null && balance.limit != null
                            ? t.credit(
                                  money(balance.remaining, balance.currency, lang),
                                  money(balance.limit, balance.currency, lang)
                              )
                            : null,
                        balance.used != null
                            ? t.creditUsed(money(balance.used, balance.currency, lang))
                            : null,
                        balance.used_month != null
                            ? t.creditMonth(money(balance.used_month, balance.currency, lang))
                            : null,
                    ]
                        .filter(Boolean)
                        .join(" · ")}
                </p>
            )}
            {limit.provider === "anthropic" && limit.windows.length > 0 && (
                <span className={styles.help}>{t.anthropicRates}</span>
            )}
            {limit.windows.map((window) => (
                <WindowLine key={window.name} window={window} lang={lang} />
            ))}
            {(reason || limit.manage_url) && (
                <p className={limit.state === "ok" ? styles.help : styles.warn}>
                    {reason}{" "}
                    {limit.manage_url && (
                        <a
                            className={styles.link}
                            href={limit.manage_url}
                            target="_blank"
                            rel="noreferrer"
                        >
                            {t.manage}
                        </a>
                    )}
                </p>
            )}
        </div>
    );
}

export default function ProviderLimitsCard() {
    const lang = useLanguage();
    const t = TEXT[lang];
    const [limits, setLimits] = useState<Limit[] | null>(null);
    const [note, setNote] = useState("");
    const [busy, setBusy] = useState(false);

    const load = useCallback(
        async (refresh: boolean) => {
            setBusy(true);
            try {
                const answer = refresh
                    ? await getJson<ProviderLimits>("/api/settings/provider-limits?refresh=true")
                    : await getJson<ProviderLimits>("/api/settings/provider-limits");
                setLimits(answer.providers);
                setNote("");
            } catch (error) {
                const text = errorMessage(error);
                setNote(`${TEXT[lang].failed} ${text}`);
            } finally {
                setBusy(false);
            }
        },
        [lang]
    );

    useEffect(() => {
        const first = setTimeout(() => void load(false), 0);
        return () => clearTimeout(first);
    }, [load]);

    return (
        <Card as="section" aria-label={t.title}>
            <h2 className={styles.h2}>{t.title}</h2>
            <p className={styles.help}>{t.help}</p>
            {limits && limits.length === 0 && <p className={styles.muted}>{t.none}</p>}
            {limits?.map((limit) => (
                <ProviderLine key={limit.provider} limit={limit} lang={lang} />
            ))}
            {note && (
                <p className={styles.warn} role="alert">
                    {note}
                </p>
            )}
            <div className={styles.row}>
                <Button disabled={busy} onClick={() => void load(true)}>
                    {t.refresh}
                </Button>
            </div>
        </Card>
    );
}
