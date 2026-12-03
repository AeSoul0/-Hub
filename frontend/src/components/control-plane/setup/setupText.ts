/**
 * @file frontend/src/components/control-plane/setup/setupText.ts
 * @description The texts of the SETUP page in English and Italian.
 */
import { catalog } from "@/lib/i18n";

export const TEXT = catalog("setupText.TEXT", {
    en: {
        steps: ["Model", "Folders", "Voice and check"],
        loading: "Loading…",
        doneTitle: "FIRST START DONE",
        done: "ÆHub is ready. Ask it something from the Nucleo: every risky action stops until you decide.",
        openNucleo: "Open the Nucleo",
        approvals: "Approvals",
        settings: "Settings",
        title: "FIRST START",
        intro: "Three steps, a few minutes. Prices, budget and the models of each role start from their defaults: they are in Settings when you want them.",
        stepsLabel: "Steps of the first start",
        language: "Language",
        languageHelp:
            "The language of the pages. It can be changed later in Settings, or by asking Aurora.",
        keys: "Model key",
        noModelKey:
            "A key of a model provider is still missing: the agent cannot start until you add one (or use a local server such as Ollama).",
        recheck: "Check again",
        continue: "Continue",
        models: "Models",
        modelsHelp:
            "The default model does the work; the Critic, the supervisor, checks the result and must be a different model.",
        saveContinue: "Save and continue",
        perRole: "ONE MODEL FOR EACH ROLE (OPTIONAL)",
        workspace: "Working folder",
        exists: "exists",
        missing: "missing",
        workspaceHelp:
            "Where the agent reads and writes files, and where screenshots and uploads go.",
        extraFolder: "Another folder for the agents (optional)",
        extraFolderHelp:
            "For example your Documents. More can be added on STRUMENTI; ÆHub's own files and hidden files stay out of reach.",
        folderInvalid: "Write a full path, such as C:\\Users\\me\\Documents or /home/me/Documents.",
        voice: "Voice",
        voiceHelp:
            "On: you speak to the Nucleo and it answers aloud, with models that run on this computer. The voice, the language and the wake word are on the VOCE page.",
        voiceOn: "On",
        voiceOff: "Off",
        voicePage: "Choose the voice",
        check: "Check",
        finish: "Finish the first start",
        solveFirst: "First solve what blocks the runs.",
    },
    it: {
        steps: ["Modello", "Cartelle", "Voce e controllo"],
        loading: "Carico…",
        doneTitle: "PRIMO AVVIO COMPLETATO",
        done: "ÆHub è pronto. Chiedigli qualcosa dal Nucleo: ogni azione rischiosa si ferma finché non decidi tu.",
        openNucleo: "Apri il Nucleo",
        approvals: "Approvazioni",
        settings: "Impostazioni",
        title: "PRIMO AVVIO",
        intro: "Tre passi, pochi minuti. Prezzi, budget e i modelli di ogni ruolo partono dai valori predefiniti: sono nelle Impostazioni quando li vuoi.",
        stepsLabel: "Passi del primo avvio",
        language: "Lingua",
        languageHelp:
            "La lingua delle pagine. Si cambia dopo nelle Impostazioni, o chiedendolo ad Aurora.",
        keys: "Chiave del modello",
        noModelKey:
            "Manca ancora una chiave di un provider di modelli: l'agente non può partire finché non ne aggiungi una (o non usi un server locale come Ollama).",
        recheck: "Ricontrolla",
        continue: "Continua",
        models: "Modelli",
        modelsHelp:
            "Il modello predefinito fa il lavoro; il Critic, il supervisore, controlla il risultato e deve essere un modello diverso.",
        saveContinue: "Salva e continua",
        perRole: "UN MODELLO PER OGNI RUOLO (FACOLTATIVO)",
        workspace: "Cartella di lavoro",
        exists: "esiste",
        missing: "mancante",
        workspaceHelp:
            "Dove l'agente legge e scrive file, e dove vanno gli screenshot e i caricamenti.",
        extraFolder: "Un'altra cartella per gli agenti (facoltativa)",
        extraFolderHelp:
            "Per esempio i tuoi Documenti. Altre si aggiungono su STRUMENTI; i file di ÆHub e i file nascosti restano fuori portata.",
        folderInvalid:
            "Scrivi un percorso completo, come C:\\Users\\me\\Documents o /home/me/Documents.",
        voice: "Voce",
        voiceHelp:
            "Accesa: parli al Nucleo e risponde a voce, con modelli che girano su questo computer. La voce, la lingua e la parola di attivazione sono nella pagina VOCE.",
        voiceOn: "Accesa",
        voiceOff: "Spenta",
        voicePage: "Scegli la voce",
        check: "Controllo",
        finish: "Finisci il primo avvio",
        solveFirst: "Prima risolvi quello che blocca le run.",
    },
});
