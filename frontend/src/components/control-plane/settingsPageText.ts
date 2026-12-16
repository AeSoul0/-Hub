/**
 * @file frontend/src/components/control-plane/settingsPageText.ts
 * @description Labels and messages for the Settings page, in everyday words
 * (roadmap point 14): each section says what it is for.
 */
import { catalog } from "@/lib/i18n";

export const TEXT = catalog("control-plane.settings.page.TEXT", {
    en: {
        saved: "Saved: the next run uses these settings.",
        notSaved: "Not saved.",
        loading: "Loading the settings…",
        title: "SETTINGS",
        firstRun: "Finish the first start →",
        limitsMoved: "What is left with each provider, and what ÆHub has used, is on USAGE →",
        ready: "ready",
        blocked: "runs are blocked",
        language: "Language",
        languageHelp: "The language of the pages. Aurora can change it too, if you ask her.",
        languageSaved: "The interface is in English.",
        voiceNotice: "Warn me when the chosen voice speaks another language than the interface",
        voiceNoticeHelp: "The voice speaks the language of the voice you choose on the Voice page.",
        noticeOn: "The voice language notice is on.",
        noticeOff: "The voice language notice is off.",
        check: "What needs fixing",
        providers: "AI services and models",
        keys: "AI service keys",
        editKeys: "Add or replace keys",
        keysHelp:
            "The keys of the services you pay per use. A plan you already pay for can stand in for a key, below.",
        roles: "Which model does what",
        rolesHelp:
            "Aurora gives each kind of work to a role: the Architect plans, Research looks things up, the Fast Worker does quick jobs, the Triage sorts the requests, the Critic checks the answers. Each role tries its models in order.",
        answers: "How Aurora answers",
        answersHelp: "How much the models think, and how Aurora writes.",
        prices: "Model prices",
        pricesHelp:
            "Your price first; without it, the price the provider publishes (from LiteLLM's table, read once a day). Enter both amounts to use yours, clear both to go back. With neither, the price is unknown and the cost is estimated high, so the budget stops runs early rather than late.",
        limits: "Spending",
        limitsHelp:
            "How much Aurora may spend in a month and in one run, and when she asks you first.",
        attachments: "Message attachments",
        attachmentsHelp: "How many files, and how large, can go with one message.",
        busyMessages: "Messages written while Aurora works",
        apps: "Apps",
        appsHelp:
            'The apps you can open by saying their name ("open Spotify"), at once and without the model. Only these, and only when ÆHub runs on this computer, not in Docker.',
        workspace: "Working folder",
        exists: "exists",
        missing: "missing",
        workspaceHelp: "The agent reads and writes files only here. The folder is chosen with",
        advancedLink: "Advanced",
        advanced: "ADVANCED",
        advancedHelp:
            "Technical settings. Their automatic values work for most people: change them only if you know why.",
        advModels: "Models and local server",
        advModelsHelp:
            "The model of the roles that have none, the default Critic, a role for every task, your local models' address, and the price assumed for an unknown model.",
        advSafety: "Safety limits of a run",
        advSafetyHelp:
            "When a run stops by itself: time, errors, changed files, helpers, and how long an approval waits for you.",
        advMemory: "The model's working memory",
        advMemoryHelp: "How much of the conversation reaches the model, and when it is summarized.",
        advFailing: "Models that fail",
        advFailingHelp: "When a model that keeps failing is set aside, and for how long.",
        advJson: "Roles, prices and apps as JSON",
        advJsonHelp:
            "What the role editor, the price table and the app list write, to copy or edit by hand.",
        advOther: "Other",
    },
    it: {
        saved: "Salvato: la prossima run usa queste impostazioni.",
        notSaved: "Non salvato.",
        loading: "Carico le impostazioni…",
        title: "IMPOSTAZIONI",
        firstRun: "Completa il primo avvio →",
        limitsMoved: "Quanto resta con ogni provider, e quanto ha usato ÆHub, è in UTILIZZO →",
        ready: "pronto",
        blocked: "le run sono bloccate",
        language: "Lingua",
        languageHelp: "La lingua delle pagine. Può cambiarla anche Aurora, se glielo chiedi.",
        languageSaved: "L'interfaccia è in italiano.",
        voiceNotice: "Avvisami quando la voce scelta parla un'altra lingua dell'interfaccia",
        voiceNoticeHelp: "La voce parla la lingua della voce che scegli nella pagina Voce.",
        noticeOn: "L'avviso sulla lingua della voce è acceso.",
        noticeOff: "L'avviso sulla lingua della voce è spento.",
        check: "Cosa sistemare",
        providers: "Servizi AI e modelli",
        keys: "Chiavi dei servizi AI",
        editKeys: "Aggiungi o sostituisci chiavi",
        keysHelp:
            "Le chiavi dei servizi che paghi a consumo. Un abbonamento che paghi già può sostituire una chiave, qui sotto.",
        roles: "Quale modello fa cosa",
        rolesHelp:
            "Aurora affida ogni tipo di lavoro a un ruolo: l'Architect pianifica, Research cerca, il Fast Worker fa i lavori rapidi, il Triage smista le richieste, il Critic controlla le risposte. Ogni ruolo prova i suoi modelli in ordine.",
        answers: "Come risponde Aurora",
        answersHelp: "Quanto ragionano i modelli, e come scrive Aurora.",
        prices: "Prezzi dei modelli",
        pricesHelp:
            "Prima il tuo prezzo; senza, quello che pubblica il provider (dalla tabella di LiteLLM, letta una volta al giorno). Inserisci entrambi gli importi per usare il tuo, svuotali per tornare indietro. Senza nessuno dei due il prezzo è sconosciuto e il costo si stima alto, così il budget ferma le run prima e non dopo.",
        limits: "Spesa",
        limitsHelp: "Quanto Aurora può spendere in un mese e in una run, e quando ti chiede prima.",
        attachments: "Allegati dei messaggi",
        attachmentsHelp: "Quanti file, e quanto grandi, possono andare con un messaggio.",
        busyMessages: "Messaggi scritti mentre Aurora lavora",
        apps: "App",
        appsHelp:
            'Le app che apri dicendone il nome ("apri Spotify"), subito e senza il modello. Solo queste, e solo quando ÆHub gira su questo computer, non in Docker.',
        workspace: "Cartella di lavoro",
        exists: "esiste",
        missing: "mancante",
        workspaceHelp: "L'agente legge e scrive file solo qui. La cartella si sceglie con",
        advancedLink: "Avanzate",
        advanced: "AVANZATE",
        advancedHelp:
            "Impostazioni tecniche. I valori automatici vanno bene per quasi tutti: cambiali solo se sai perché.",
        advModels: "Modelli e server locale",
        advModelsHelp:
            "Il modello dei ruoli che non ne hanno uno, il Critic predefinito, un ruolo per ogni compito, l'indirizzo dei tuoi modelli locali e il prezzo supposto per un modello sconosciuto.",
        advSafety: "Limiti di sicurezza di una run",
        advSafetyHelp:
            "Quando una run si ferma da sola: tempo, errori, file modificati, aiutanti, e quanto un'approvazione ti aspetta.",
        advMemory: "La memoria di lavoro del modello",
        advMemoryHelp: "Quanta conversazione arriva al modello, e quando viene riassunta.",
        advFailing: "Modelli che sbagliano",
        advFailingHelp:
            "Quando un modello che continua a sbagliare viene messo da parte, e per quanto.",
        advJson: "Ruoli, prezzi e app in JSON",
        advJsonHelp:
            "Quello che scrivono l'editor dei ruoli, la tabella dei prezzi e l'elenco delle app, da copiare o modificare a mano.",
        advOther: "Altro",
    },
});
