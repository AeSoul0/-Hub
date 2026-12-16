/**
 * @file frontend/src/components/control-plane/voice/piperText.ts
 * @description The texts of the Piper voice browser on the VOCE page
 * (roadmap point 11, ADR-111), in English and Italian.
 */
import { catalog, localeOf, type Lang } from "@/lib/i18n";

/** Megabytes with one decimal, in the language's own way: 26.5 / 26,5. */
export function megabytes(bytes: number, lang: Lang): string {
    const value = bytes / 1024 ** 2;
    return value.toLocaleString(localeOf(lang), {
        minimumFractionDigits: 1,
        maximumFractionDigits: 1,
    });
}

/** The country of a voice in the interface's language (it_IT → Italia), else the catalogue's. */
export function countryName(code: string, fallback: string, lang: Lang): string {
    const region = code.split("_")[1];
    try {
        return (
            (region && new Intl.DisplayNames([localeOf(lang)], { type: "region" }).of(region)) ||
            fallback
        );
    } catch {
        return fallback;
    }
}

export const PIPER_TEXT = catalog("voiceText.PIPER_TEXT", {
    en: {
        title: "Piper voices",
        help: "Every voice of the Piper catalogue. A voice is downloaded once (checked against the catalogue) and then speaks on this computer, offline.",
        search: "Search",
        searchPlaceholder: "Name, language or country",
        language: "Language",
        allLanguages: "All languages",
        quality: "Quality",
        allQualities: "Any quality",
        qualities: { x_low: "very low", low: "low", medium: "medium", high: "high" } as Record<
            string,
            string
        >,
        onlyInstalled: "Only installed",
        count: (shown: number, total: number) =>
            shown === total ? `${total} voices` : `${shown} of ${total} voices`,
        none: "No voice matches.",
        loading: "Reading the Piper catalogue…",
        unavailable: "The Piper catalogue cannot be read",
        offline: (when: string, reason: string) =>
            `Offline copy of ${when}: ${reason} Downloads need the connection.`,
        reload: "Read again",
        speakers: (count: number) => `${count} speakers`,
        installed: "installed",
        inUse: "in use",
        chosen: "chosen, not saved",
        use: "Use",
        useLabel: (name: string) => `Use ${name}`,
        download: "Download",
        downloadLabel: (name: string, size: string) => `Download ${name} (${size} MB)`,
        remove: "Delete",
        removeLabel: (name: string) => `Delete ${name}`,
        removeTitle: (name: string) => `Delete ${name}?`,
        removeBody: (size: string) =>
            `The voice's files (${size} MB) leave this computer. You can download it again at any time.`,
        removed: (name: string) => `${name} deleted.`,
        picked: (name: string) => `${name} chosen: save to make it speak the replies.`,
        downloading: (name: string) => `Downloading ${name}`,
        progress: (percent: number, done: string, total: string) =>
            `${percent}% · ${done} of ${total} MB`,
        file: "File",
        states: {
            running: "Downloading…",
            done: "Downloaded and checked.",
            failed: "Not downloaded: nothing was kept.",
            cancelled: "Cancelled: nothing was kept.",
        } as Record<string, string>,
        cancel: "Cancel",
        retry: "Retry",
        dismiss: "Close",
    },
    it: {
        title: "Voci Piper",
        help: "Tutte le voci del catalogo Piper. Una voce si scarica una volta (controllata con il catalogo) e poi parla su questo computer, anche offline.",
        search: "Cerca",
        searchPlaceholder: "Nome, lingua o paese",
        language: "Lingua",
        allLanguages: "Tutte le lingue",
        quality: "Qualità",
        allQualities: "Qualsiasi qualità",
        qualities: { x_low: "molto bassa", low: "bassa", medium: "media", high: "alta" },
        onlyInstalled: "Solo installate",
        count: (shown: number, total: number) =>
            shown === total ? `${total} voci` : `${shown} di ${total} voci`,
        none: "Nessuna voce corrisponde.",
        loading: "Leggo il catalogo Piper…",
        unavailable: "Non riesco a leggere il catalogo Piper",
        offline: (when: string, reason: string) =>
            `Copia offline del ${when}: ${reason} Per scaricare serve la connessione.`,
        reload: "Rileggi",
        speakers: (count: number) => `${count} voci parlanti`,
        installed: "installata",
        inUse: "in uso",
        chosen: "scelta, da salvare",
        use: "Usa",
        useLabel: (name: string) => `Usa ${name}`,
        download: "Scarica",
        downloadLabel: (name: string, size: string) => `Scarica ${name} (${size} MB)`,
        remove: "Elimina",
        removeLabel: (name: string) => `Elimina ${name}`,
        removeTitle: (name: string) => `Eliminare ${name}?`,
        removeBody: (size: string) =>
            `I file della voce (${size} MB) lasciano questo computer. Puoi riscaricarla quando vuoi.`,
        removed: (name: string) => `${name} eliminata.`,
        picked: (name: string) => `${name} scelta: salva perché legga le risposte.`,
        downloading: (name: string) => `Scarico ${name}`,
        progress: (percent: number, done: string, total: string) =>
            `${percent}% · ${done} di ${total} MB`,
        file: "File",
        states: {
            running: "Download in corso…",
            done: "Scaricata e controllata.",
            failed: "Non scaricata: non è stato tenuto nulla.",
            cancelled: "Annullato: non è stato tenuto nulla.",
        },
        cancel: "Annulla",
        retry: "Riprova",
        dismiss: "Chiudi",
    },
});
