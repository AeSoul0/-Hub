/**
 * @file frontend/src/components/control-plane/VibeCard.tsx
 * @description The owner's Mistral plan through the Vibe program (ADR-101),
 * on SETTINGS: whether Vibe is installed and has a key to answer with, "Sign
 * in" (a terminal with `vibe --setup`, or the command to type), "Manage
 * usage".
 *
 * ÆHub never reads the Mistral key: the sign-in is Vibe's own (the
 * MISTRAL_API_KEY of this computer, or Vibe's own saved one). After "Sign
 * in" the card asks again every few seconds, for a while, so the page
 * changes by itself when the sign-in is done.
 */
"use client";

import CliPlanCard from "@/components/control-plane/CliPlanCard";
import { getJson, postJson } from "@/lib/api/client";
import type { Schemas } from "@/lib/api/types";
import { catalog, useLanguage } from "@/lib/i18n";

export type VibeStatus = Schemas["VibeStatus"];
const provider = {
    read: (refresh: boolean) =>
        refresh
            ? getJson<VibeStatus>("/api/models/vibe?refresh=true")
            : getJson<VibeStatus>("/api/models/vibe"),
    signIn: () => postJson<Schemas["VibeLogin"]>("/api/models/vibe/login", {}),
};

const TEXT = catalog("VibeCard.TEXT", {
    en: {
        title: "Mistral plan (Vibe)",
        help: "Use Vibe to connect your Mistral account. In Vibe's setup, choose Launch browser to use your plan or enter an API key. Add Vibe models to your roles once setup is complete.",
        checking: "Checking Vibe…",
        missing: "Vibe is not installed on this computer.",
        install: "How to install it",
        installed: (version: string) =>
            `Vibe ${version} is installed, but has no Mistral key to answer with.`,
        connected: (version: string) => `Vibe is configured · ${version}`,
        error: (code: string) => `Vibe did not answer (${code}).`,
        signIn: "Sign in",
        recheck: "Check again",
        opened: "A terminal opened with Vibe's sign-in: finish it there. This card updates by itself.",
        typeIt: "Type this in a terminal, finish the sign-in, then check again:",
        copy: "Copy",
        copied: "Copied",
        limitsHelp:
            "Check the remaining allowance and pay-as-you-go settings in your Mistral dashboard.",
        manage: "Manage usage",
        failed: "Not done:",
    },
    it: {
        title: "Piano Mistral (Vibe)",
        help: "Collega il tuo account Mistral tramite Vibe. Nella configurazione di Vibe scegli Launch browser per usare il piano oppure inserisci una chiave API. Poi puoi assegnare i modelli Vibe ai ruoli.",
        checking: "Controllo Vibe…",
        missing: "Vibe non è installato su questo computer.",
        install: "Come installarlo",
        installed: (version: string) =>
            `Vibe ${version} è installato, ma non ha una chiave Mistral per rispondere.`,
        connected: (version: string) => `Vibe configurato · ${version}`,
        error: (code: string) => `Vibe non ha risposto (${code}).`,
        signIn: "Accedi",
        recheck: "Ricontrolla",
        opened: "Si è aperto un terminale con l'accesso di Vibe: completalo lì. Questa scheda si aggiorna da sola.",
        typeIt: "Scrivi questo in un terminale, completa l'accesso, poi ricontrolla:",
        copy: "Copia",
        copied: "Copiato",
        limitsHelp:
            "Controlla la quota residua e le impostazioni del consumo a pagamento nel pannello Mistral.",
        manage: "Gestisci l'uso",
        failed: "Non fatto:",
    },
});

export default function VibeCard({ onChange }: { onChange?: () => void }) {
    const lang = useLanguage();
    const t = TEXT[lang];
    return <CliPlanCard provider={provider} text={t} onChange={onChange} />;
}
