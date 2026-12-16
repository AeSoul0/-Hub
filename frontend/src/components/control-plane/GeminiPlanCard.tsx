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

import CliPlanCard from "@/components/control-plane/CliPlanCard";
import { getJson, postJson } from "@/lib/api/client";
import type { Schemas } from "@/lib/api/types";
import { catalog, useLanguage } from "@/lib/i18n";

export type GeminiPlanStatus = Schemas["GeminiPlanStatus"];
const provider = {
    read: (refresh: boolean) =>
        refresh
            ? getJson<GeminiPlanStatus>("/api/models/gemini-plan?refresh=true")
            : getJson<GeminiPlanStatus>("/api/models/gemini-plan"),
    signIn: () => postJson<Schemas["GeminiPlanLogin"]>("/api/models/gemini-plan/login", {}),
};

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

export default function GeminiPlanCard({ onChange }: { onChange?: () => void }) {
    const lang = useLanguage();
    const t = TEXT[lang];
    return <CliPlanCard provider={provider} text={t} onChange={onChange} />;
}
