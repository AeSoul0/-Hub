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
        help: "Use your Mistral plan for the models through Vibe, Mistral's own program: requests count toward your plan, not toward a bill. ÆHub never reads your key: you sign in inside Vibe, on this computer. Add vibe models to the roles below once signed in.",
        checking: "Checking Vibe…",
        missing: "Vibe is not installed on this computer.",
        install: "How to install it",
        installed: (version: string) =>
            `Vibe ${version} is installed, but has no Mistral key to answer with.`,
        connected: (version: string) => `Using Mistral plan · Vibe ${version}`,
        error: (code: string) => `Vibe did not answer (${code}).`,
        signIn: "Sign in",
        recheck: "Check again",
        opened: "A terminal opened with Vibe's sign-in: finish it there. This card updates by itself.",
        typeIt: "Type this in a terminal, finish the sign-in, then check again:",
        copy: "Copy",
        copied: "Copied",
        limitsHelp:
            "The plan's limits apply, shared with your other Mistral apps. Mistral gives apps no way to read what is left, so no window is shown here; the runs stop on the budget you set below.",
        manage: "Manage usage",
        failed: "Not done:",
    },
    it: {
        title: "Piano Mistral (Vibe)",
        help: "Usa il tuo piano Mistral per i modelli tramite Vibe, il programma di Mistral: le richieste contano sul piano, non su una fattura. ÆHub non legge mai la tua chiave: l'accesso lo fai dentro Vibe, su questo computer. Dopo l'accesso, aggiungi i modelli vibe ai ruoli qui sotto.",
        checking: "Controllo Vibe…",
        missing: "Vibe non è installato su questo computer.",
        install: "Come installarlo",
        installed: (version: string) =>
            `Vibe ${version} è installato, ma non ha una chiave Mistral per rispondere.`,
        connected: (version: string) => `Piano Mistral in uso · Vibe ${version}`,
        error: (code: string) => `Vibe non ha risposto (${code}).`,
        signIn: "Accedi",
        recheck: "Ricontrolla",
        opened: "Si è aperto un terminale con l'accesso di Vibe: completalo lì. Questa scheda si aggiorna da sola.",
        typeIt: "Scrivi questo in un terminale, completa l'accesso, poi ricontrolla:",
        copy: "Copia",
        copied: "Copiato",
        limitsHelp:
            "Valgono i limiti del piano, condivisi con le altre app Mistral. Mistral non dà alle app un modo di leggere quanto resta, quindi qui non c'è nessuna finestra; le run si fermano sul budget che imposti qui sotto.",
        manage: "Gestisci l'uso",
        failed: "Non fatto:",
    },
});

export default function VibeCard({ onChange }: { onChange?: () => void }) {
    const lang = useLanguage();
    const t = TEXT[lang];
    return <CliPlanCard provider={provider} text={t} onChange={onChange} />;
}
