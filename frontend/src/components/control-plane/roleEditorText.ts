/**
 * @file frontend/src/components/control-plane/roleEditorText.ts
 * @description The texts of the role editor of the MODELLI page, in English
 * and Italian.
 */
import { catalog } from "@/lib/i18n";

export const TEXT = catalog("roleEditorText.TEXT", {
    en: {
        intro: "The role of each task is chosen by rules from its text, without calling a model. Each role tries its models in order: the first, then the fallbacks if the first does not answer.",
        noList: (providers: string) => `No model list for ${providers}: type the name by hand.`,
        custom: "custom",
        default: "default",
        providerOf: (index: number, role: string) => `Provider ${index} of ${role}`,
        modelOf: (index: number, role: string) => `Model ${index} of ${role}`,
        modelName: "model name",
        theModel: "the model",
        moveUp: (model: string) => `Move up ${model}`,
        moveDown: (model: string) => `Move down ${model}`,
        remove: (model: string) => `Remove ${model}`,
        keyMissing: (providers: string) => `The key of ${providers} is missing.`,
        addFallback: "+ fallback model",
        backToDefault: "back to the default",
        customize: "Customize",
        criticClash: (clashes: string) =>
            `The Critic must use models different from the other roles: ${clashes}.`,
        clash: (model: string, role: string) => `${model} is also in ${role}`,
        noModel: (roles: string) => `No model in: ${roles}.`,
        save: "Save the models",
        cancel: "Cancel",
        json: "JSON that will be saved",
        noCustom: "(no custom role)",
    },
    it: {
        intro: "Il ruolo di ogni compito si sceglie per regole dal testo, senza chiamare un modello. Ogni ruolo prova i suoi modelli in ordine: il primo, poi le riserve se il primo non risponde.",
        noList: (providers: string) =>
            `Elenco dei modelli non disponibile per ${providers}: scrivi il nome a mano.`,
        custom: "personalizzato",
        default: "predefinito",
        providerOf: (index: number, role: string) => `Provider ${index} di ${role}`,
        modelOf: (index: number, role: string) => `Modello ${index} di ${role}`,
        modelName: "nome del modello",
        theModel: "il modello",
        moveUp: (model: string) => `Sposta su ${model}`,
        moveDown: (model: string) => `Sposta giù ${model}`,
        remove: (model: string) => `Togli ${model}`,
        keyMissing: (providers: string) => `Manca la chiave di ${providers}.`,
        addFallback: "+ modello di riserva",
        backToDefault: "torna al predefinito",
        customize: "Personalizza",
        criticClash: (clashes: string) =>
            `Il Critic deve usare modelli diversi dagli altri ruoli: ${clashes}.`,
        clash: (model: string, role: string) => `${model} è anche in ${role}`,
        noModel: (roles: string) => `Manca il modello in: ${roles}.`,
        save: "Salva i modelli",
        cancel: "Annulla",
        json: "JSON che verrà salvato",
        noCustom: "(nessun ruolo personalizzato)",
    },
});
