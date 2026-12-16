/**
 * @file frontend/src/components/control-plane/usage/usageText.ts
 * @description The texts of the USAGE page (roadmap point 7).
 */
import { catalog } from "@/lib/i18n";

export const USAGE_TEXT = catalog("usage.USAGE_TEXT", {
    en: {
        title: "USAGE",
        intro: "What is left with each provider, as the provider itself reports it, and what ÆHub has used. Nothing here is guessed: where a provider says nothing, it says not available.",
        used: "Used through ÆHub",
        lastDays: (days: number) => `last ${days} days`,
        usedHelp:
            "Calls and tokens as the providers' answers reported them; the cost at the prices in SETTINGS.",
        provider: "Provider",
        model: "Model",
        calls: "Calls",
        tokens: "Tokens (input / total)",
        cost: "Cost",
        lastUsed: "Last used",
        inPlan: "in the plan",
        unknownPrice: "price unknown",
        notAvailable: "not available",
        none: "No model has been asked anything in this period.",
        month: (spent: string, budget: string) => `This month: ${spent} of the ${budget} budget.`,
        monthUnread: "This month: not available (the spending ledger could not be read).",
        readAt: (time: string) => `read at ${time}`,
        refresh: "Read again",
        loadFailed: "The usage could not be read.",
        days: "Period",
    },
    it: {
        title: "UTILIZZO",
        intro: "Quanto resta con ogni provider, come lo dice il provider stesso, e quanto ha usato ÆHub. Qui non si indovina niente: dove un provider non dice nulla, c'è scritto non disponibile.",
        used: "Usato da ÆHub",
        lastDays: (days: number) => `ultimi ${days} giorni`,
        usedHelp:
            "Chiamate e token come li hanno riportati le risposte dei provider; il costo ai prezzi delle IMPOSTAZIONI.",
        provider: "Provider",
        model: "Modello",
        calls: "Chiamate",
        tokens: "Token (input / totale)",
        cost: "Costo",
        lastUsed: "Ultimo uso",
        inPlan: "nel piano",
        unknownPrice: "prezzo sconosciuto",
        notAvailable: "non disponibile",
        none: "In questo periodo nessun modello è stato chiamato.",
        month: (spent: string, budget: string) => `Questo mese: ${spent} del budget di ${budget}.`,
        monthUnread:
            "Questo mese: non disponibile (il registro delle spese non si è potuto leggere).",
        readAt: (time: string) => `letto alle ${time}`,
        refresh: "Leggi di nuovo",
        loadFailed: "Non è stato possibile leggere l'utilizzo.",
        days: "Periodo",
    },
});
