/**
 * @file frontend/src/components/nucleo/attachText.ts
 * @description The texts of the Nucleo's attachments (roadmap point 4): the
 * "+" menu, the attached files, why a file was refused, the upload.
 */
import { catalog } from "@/lib/i18n";

export const ATTACH_TEXT = catalog("nucleo.ATTACH_TEXT", {
    en: {
        menu: "Add to the command",
        upload: "Upload from this device",
        uploadHint: "Images, PDFs, Office documents and text files",
        search: "Search indexed documents",
        searchHint: "The files ÆHub has already read",
        folders: "Browse allowed folders",
        foldersHint: "Pick a file from the folders ÆHub may open",
        back: "Back to the menu",
        drop: "Drop files here to attach them",
        image: "Image",
        document: "Document",
        preview: (name: string) => `Preview of ${name}`,
        dismiss: "Hide these messages",
        refused: {
            type: (name: string) =>
                `«${name}»: ÆHub cannot read this type of file. It reads images (PNG, JPG, WebP) and documents (PDF, Word, Excel, PowerPoint, text, CSV, JSON).`,
            empty: (name: string) => `«${name}» is empty.`,
            size: (name: string, limit: number) => `«${name}» is larger than ${limit} MB.`,
            count: (name: string, limit: number) =>
                `«${name}» not attached: at most ${limit} files per command.`,
            total: (name: string, limit: number) =>
                `«${name}» not attached: together the files would pass ${limit} MB.`,
            twice: (name: string) => `«${name}» is already attached.`,
        },
        pasted: (name: string) => `The long text you pasted is attached as «${name}».`,
        uploading: (percent: number) => `Uploading the attachments: ${percent}%`,
        imagesUnread: (model: string) =>
            `This message goes to ${model}, which cannot read images: it gets only their names. Settings → Which model does what can give this role a model that reads them.`,
    },
    it: {
        menu: "Aggiungi al comando",
        upload: "Carica da questo dispositivo",
        uploadHint: "Immagini, PDF, documenti Office e file di testo",
        search: "Cerca nei documenti indicizzati",
        searchHint: "I file che ÆHub ha già letto",
        folders: "Sfoglia le cartelle consentite",
        foldersHint: "Scegli un file dalle cartelle che ÆHub può aprire",
        back: "Torna al menu",
        drop: "Rilascia qui i file per allegarli",
        image: "Immagine",
        document: "Documento",
        preview: (name: string) => `Anteprima di ${name}`,
        dismiss: "Nascondi questi messaggi",
        refused: {
            type: (name: string) =>
                `«${name}»: ÆHub non sa leggere questo tipo di file. Legge immagini (PNG, JPG, WebP) e documenti (PDF, Word, Excel, PowerPoint, testo, CSV, JSON).`,
            empty: (name: string) => `«${name}» è vuoto.`,
            size: (name: string, limit: number) => `«${name}» supera ${limit} MB.`,
            count: (name: string, limit: number) =>
                `«${name}» non allegato: al massimo ${limit} file per comando.`,
            total: (name: string, limit: number) =>
                `«${name}» non allegato: insieme i file supererebbero ${limit} MB.`,
            twice: (name: string) => `«${name}» è già allegato.`,
        },
        pasted: (name: string) => `Il testo lungo che hai incollato è allegato come «${name}».`,
        uploading: (percent: number) => `Invio degli allegati: ${percent}%`,
        imagesUnread: (model: string) =>
            `Questo messaggio va a ${model}, che non legge le immagini: ne riceve solo il nome. In Impostazioni → Quale modello fa cosa puoi dare a questo ruolo un modello che le legge.`,
    },
});
