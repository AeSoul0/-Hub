/**
 * @file frontend/src/components/nucleo/modelText.ts
 * @description The texts of the model chosen in the Nucleo (roadmap point 6).
 */
import { catalog } from "@/lib/i18n";

export const MODEL_TEXT = catalog("nucleo.MODEL_TEXT", {
    en: {
        label: "Model for the next messages",
        automatic: "Automatic (by role)",
        switched: (from: string, to: string) =>
            `Model changed: from ${from} to ${to}. The conversation goes on with ${to}: it gets the recent turns and the summary of the older ones, as much as its context window holds. Files attached to earlier messages do not go over: attach them again if they are needed.`,
        switchedBefore: (from: string, to: string) => `Model changed here: from ${from} to ${to}.`,
    },
    it: {
        label: "Modello per i prossimi messaggi",
        automatic: "Automatico (per ruolo)",
        switched: (from: string, to: string) =>
            `Modello cambiato: da ${from} a ${to}. La conversazione continua con ${to}: riceve i turni recenti e il riassunto di quelli più vecchi, quanto ne contiene la sua finestra di contesto. I file allegati ai messaggi precedenti non passano: allegali di nuovo se servono.`,
        switchedBefore: (from: string, to: string) =>
            `Qui il modello è cambiato: da ${from} a ${to}.`,
    },
});
