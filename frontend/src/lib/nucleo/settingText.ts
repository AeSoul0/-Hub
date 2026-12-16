/**
 * @file frontend/src/lib/nucleo/settingText.ts
 * @description The name and the help of every setting of ÆHub, in Italian and
 * English, as the settings pages show them.
 */
import { type SettingField } from "@/lib/api/settings";
import { catalog, type Lang } from "@/lib/i18n";

type SettingText = Record<string, { label: string; help: string }>;

/** Label and help of each setting; the backend's text is the fallback. */
export const SETTING_TEXT = catalog<SettingText>("settingText.SETTING_TEXT", {
    en: {
        OPENAI_MODEL: {
            label: "Default model",
            help: "OpenAI model of the roles without a chain of their own.",
        },
        AEHUB_CHECKER_MODEL: {
            label: "Default Critic",
            help: "Model that checks the result when the Critic has no chain of its own. It must differ from the others.",
        },
        AEHUB_MODEL_ROLES: {
            label: "Role chains (JSON)",
            help: 'Role → list of "provider:model", tried in order. The role editor writes it.',
        },
        AEHUB_MODEL_EFFORT: {
            label: "Model effort",
            help: 'How hard the models think before answering: low, medium, high, xhigh, max. More effort, better answers on hard tasks, but slower and dearer. auto: the lowest that does each step well, by role, one level higher when a step comes back. Quick calls (the spoken reply, "Done: …") always use low.',
        },
        AEHUB_FORCE_ROLE: {
            label: "Forced role",
            help: "Every task uses this role instead of choosing it from the text. Empty: by rules.",
        },
        AEHUB_LOCAL_BASE_URL: {
            label: "Local server",
            help: "Address of the OpenAI-compatible server of the local provider (Ollama, LM Studio, vLLM).",
        },
        AEHUB_MODEL_PRICES: {
            label: "Prices (JSON)",
            help: 'Model → {"input": USD, "output": USD} per 1M tokens. The price table writes it.',
        },
        AEHUB_DEFAULT_MODEL_PRICE: {
            label: "Price of a model without a price",
            help: "input,output in USD per 1M tokens. High on purpose: without a price the spend is overestimated.",
        },
        AEHUB_RUN_MAX_COST: {
            label: "Maximum cost of a run (USD)",
            help: "The run stops when it reaches this cost. 0 removes the limit.",
        },
        AEHUB_BUSY_MESSAGES: {
            label: "While Aurora works, a new message",
            help: "queue: waits in a queue you can edit, reorder, pause or send all at once, and goes when the answer ends. steer: reaches the answer being written, which takes it into account (a message with files waits in the queue). parallel: starts its own answer at once. Alt+Enter sends with the other of queue and steer.",
        },
        AEHUB_ATTACHMENTS_MAX_FILES: {
            label: "Maximum attachments per message",
            help: "How many files can go in one message.",
        },
        AEHUB_ATTACHMENTS_MAX_FILE_MB: {
            label: "Maximum size of one attachment (MB)",
            help: "The limit for each image or document.",
        },
        AEHUB_ATTACHMENTS_MAX_TOTAL_MB: {
            label: "Maximum size of all attachments (MB)",
            help: "The combined limit for one message.",
        },
        AEHUB_MONTHLY_BUDGET: {
            label: "Monthly budget (USD)",
            help: "Once this is spent in the month, new runs are refused. 0 removes the limit.",
        },
        AEHUB_BUDGET_WARNING_RATIO: {
            label: "Budget warning threshold",
            help: "Share of the monthly budget that triggers the warning (between 0 and 1).",
        },
        AEHUB_RUN_TIMEOUT_SECONDS: {
            label: "Active time of a run (seconds)",
            help: "Waiting for an approval does not count. 0 removes the limit.",
        },
        AEHUB_RUN_MAX_FAILED_TOOL_CALLS: {
            label: "Failed tools per run",
            help: "The run stops after this many tool errors. 0 removes the limit.",
        },
        AEHUB_RUN_MAX_FILES_MODIFIED: {
            label: "Files modified per run",
            help: "The run stops after modifying this many files. 0 removes the limit.",
        },
        AEHUB_RUN_MAX_SUBAGENTS: {
            label: "Subagents per run",
            help: "How many subagents a run can start with delegate_task. Their cost counts for the run. 0 turns delegation off.",
        },
        AEHUB_PLAN_CONFIRM_COST: {
            label: "Confirm a plan estimated over (USD)",
            help: "A long task whose plan is estimated to cost more asks before starting. 0 never asks for the cost.",
        },
        AEHUB_PLAN_CONFIRM_MINUTES: {
            label: "Confirm a plan estimated over (minutes)",
            help: "A long task whose plan is estimated to take longer asks before starting. 0 never asks for the time.",
        },
        AEHUB_APPROVAL_TTL_SECONDS: {
            label: "Lifetime of an approval (seconds)",
            help: "An approval not decided within this time is denied. Applies to new requests.",
        },
        AEHUB_BREAKER_THRESHOLD: {
            label: "Errors before skipping a model",
            help: "After this many errors in a row a model of the chain is skipped for a while.",
        },
        AEHUB_BREAKER_COOLDOWN_SECONDS: {
            label: "Pause of a skipped model (seconds)",
            help: "How long a failing model stays skipped before it is tried again.",
        },
        AEHUB_CONTEXT_BUDGET: {
            label: "Context budget (tokens)",
            help: "Tokens of one request to the model, split among the context levels L0–L5.",
        },
        AEHUB_SNAPSHOT_EVERY: {
            label: "Calls between two summaries",
            help: "The oldest calls leave the recent window and are summarized (10–20).",
        },
        AEHUB_CONTEXT_COMPACT_AT: {
            label: "Compact the conversation at",
            help: "Share of the model's context window (0.3–0.95): a task that fills more compacts its conversation as soon as it ends, never in the middle.",
        },
        AEHUB_MODEL_CONTEXT: {
            label: "Context windows (JSON)",
            help: 'Model name or name start → tokens, over the known windows: {"qwen3:8b": 32768}. For a local server, its own setting (Ollama: OLLAMA_CONTEXT_LENGTH).',
        },
        AEHUB_TERSE_STYLE: {
            label: "Short writing",
            help: "Aurora answers first, without filler, keeps code, numbers and errors exactly, and writes warnings, irreversible actions and questions in full sentences.",
        },
        AEHUB_PROMPT_CACHE: {
            label: "Prompt cache",
            help: "The provider keeps the tools, the instructions and the conversation so far: the next request reads them back at about a tenth of the price.",
        },
        AEHUB_INSTANT_COMMANDS: {
            label: "Instant commands",
            help: "Simple commands (open an app or a folder, a light on or off, lock a door) run at once, without the model. Anything else goes to the engine.",
        },
        AEHUB_APPS: {
            label: "Apps ÆHub may open",
            help: 'JSON: the name you say → the program, e.g. {"spotify": "spotify", "code": ["code", "--new-window"]}. Only these can be opened, and only when ÆHub runs on this computer (not in Docker).',
        },
    },
    it: {
        OPENAI_MODEL: {
            label: "Modello predefinito",
            help: "Modello OpenAI dei ruoli che non hanno una catena propria.",
        },
        AEHUB_CHECKER_MODEL: {
            label: "Critic predefinito",
            help: "Modello che controlla il risultato quando il Critic non ha una catena propria. Deve essere diverso dagli altri.",
        },
        AEHUB_MODEL_ROLES: {
            label: "Catene dei ruoli (JSON)",
            help: 'Ruolo → elenco di "provider:modello", provati in ordine. Lo scrive l\'editor dei ruoli.',
        },
        AEHUB_MODEL_EFFORT: {
            label: "Impegno dei modelli",
            help: "Quanto ragionano i modelli prima di rispondere: low, medium, high, xhigh, max. Più impegno, risposte migliori sui compiti difficili, ma più lente e care. auto: il minimo che basta per ogni passo, per ruolo, un livello in più quando un passo torna indietro. Le chiamate rapide (la risposta parlata, «Fatto: …») usano sempre low.",
        },
        AEHUB_FORCE_ROLE: {
            label: "Ruolo forzato",
            help: "Ogni compito usa questo ruolo invece di sceglierlo dal testo. Vuoto: per regole.",
        },
        AEHUB_LOCAL_BASE_URL: {
            label: "Server locale",
            help: "Indirizzo del server compatibile OpenAI del provider locale (Ollama, LM Studio, vLLM).",
        },
        AEHUB_MODEL_PRICES: {
            label: "Prezzi (JSON)",
            help: 'Modello → {"input": USD, "output": USD} per 1M di token. Lo scrive la tabella dei prezzi.',
        },
        AEHUB_DEFAULT_MODEL_PRICE: {
            label: "Prezzo di un modello senza prezzo",
            help: "input,output in USD per 1M di token. Alto apposta: senza prezzo la spesa si sovrastima.",
        },
        AEHUB_RUN_MAX_COST: {
            label: "Costo massimo di una run (USD)",
            help: "La run si ferma quando arriva a questo costo. 0 toglie il limite.",
        },
        AEHUB_BUSY_MESSAGES: {
            label: "Mentre Aurora lavora, un nuovo messaggio",
            help: "queue: aspetta in una coda che puoi modificare, riordinare, mettere in pausa o inviare tutta insieme, e parte quando la risposta finisce. steer: arriva alla risposta in corso, che ne tiene conto (un messaggio con file aspetta in coda). parallel: avvia subito una risposta a sé. Alt+Invio invia con l'altra modalità tra queue e steer.",
        },
        AEHUB_ATTACHMENTS_MAX_FILES: {
            label: "Numero massimo di allegati per messaggio",
            help: "Quanti file puoi inviare in un messaggio.",
        },
        AEHUB_ATTACHMENTS_MAX_FILE_MB: {
            label: "Dimensione massima per singolo allegato (MB)",
            help: "Il limite per ogni immagine o documento.",
        },
        AEHUB_ATTACHMENTS_MAX_TOTAL_MB: {
            label: "Dimensione massima di tutti gli allegati (MB)",
            help: "Il limite complessivo per un messaggio.",
        },
        AEHUB_MONTHLY_BUDGET: {
            label: "Budget mensile (USD)",
            help: "Raggiunta questa spesa nel mese, le nuove run vengono rifiutate. 0 toglie il limite.",
        },
        AEHUB_BUDGET_WARNING_RATIO: {
            label: "Soglia di avviso del budget",
            help: "Frazione del budget mensile che fa scattare l'avviso (tra 0 e 1).",
        },
        AEHUB_RUN_TIMEOUT_SECONDS: {
            label: "Tempo attivo di una run (secondi)",
            help: "L'attesa di un'approvazione non conta. 0 toglie il limite.",
        },
        AEHUB_RUN_MAX_FAILED_TOOL_CALLS: {
            label: "Tool falliti per run",
            help: "La run si ferma dopo questi errori dei tool. 0 toglie il limite.",
        },
        AEHUB_RUN_MAX_FILES_MODIFIED: {
            label: "File modificati per run",
            help: "La run si ferma dopo aver modificato questi file. 0 toglie il limite.",
        },
        AEHUB_RUN_MAX_SUBAGENTS: {
            label: "Sub-agenti per run",
            help: "Quanti sub-agenti una run può avviare con delegate_task. Il loro costo conta per la run. 0 spegne la delega.",
        },
        AEHUB_PLAN_CONFIRM_COST: {
            label: "Conferma un piano stimato oltre (USD)",
            help: "Un compito lungo il cui piano costa, secondo la stima, di più chiede prima di partire. 0 non chiede mai per il costo.",
        },
        AEHUB_PLAN_CONFIRM_MINUTES: {
            label: "Conferma un piano stimato oltre (minuti)",
            help: "Un compito lungo il cui piano richiede, secondo la stima, più tempo chiede prima di partire. 0 non chiede mai per il tempo.",
        },
        AEHUB_APPROVAL_TTL_SECONDS: {
            label: "Durata di un'approvazione (secondi)",
            help: "Un'approvazione non decisa entro questo tempo viene negata. Vale per le nuove richieste.",
        },
        AEHUB_BREAKER_THRESHOLD: {
            label: "Errori prima di saltare un modello",
            help: "Dopo questi errori di fila un modello della catena viene saltato per un po'.",
        },
        AEHUB_BREAKER_COOLDOWN_SECONDS: {
            label: "Pausa di un modello saltato (secondi)",
            help: "Quanto resta saltato un modello che sbaglia prima di riprovarlo.",
        },
        AEHUB_CONTEXT_BUDGET: {
            label: "Budget di contesto (token)",
            help: "Token di una richiesta al modello, divisi tra i livelli di contesto L0–L5.",
        },
        AEHUB_SNAPSHOT_EVERY: {
            label: "Chiamate tra due riassunti",
            help: "Le chiamate più vecchie escono dalla finestra recente e vengono riassunte (10–20).",
        },
        AEHUB_CONTEXT_COMPACT_AT: {
            label: "Compatta la conversazione al",
            help: "Quota della finestra di contesto del modello (0,3–0,95): un compito che la riempie di più compatta la conversazione appena finisce, mai a metà.",
        },
        AEHUB_MODEL_CONTEXT: {
            label: "Finestre di contesto (JSON)",
            help: 'Nome del modello o suo inizio → token, sopra le finestre note: {"qwen3:8b": 32768}. Per un server locale, il suo valore (Ollama: OLLAMA_CONTEXT_LENGTH).',
        },
        AEHUB_TERSE_STYLE: {
            label: "Scrittura sintetica",
            help: "Aurora risponde subito, senza riempitivi, riporta codice, numeri ed errori esatti, e scrive avvisi, azioni irreversibili e domande in frasi complete.",
        },
        AEHUB_PROMPT_CACHE: {
            label: "Cache del prompt",
            help: "Il provider conserva gli strumenti, le istruzioni e la conversazione fin qui: la richiesta dopo li rilegge a circa un decimo del prezzo.",
        },
        AEHUB_INSTANT_COMMANDS: {
            label: "Comandi istantanei",
            help: "I comandi semplici (aprire un'app o una cartella, accendere o spegnere una luce, chiudere a chiave una porta) partono subito, senza il modello. Tutto il resto va al motore.",
        },
        AEHUB_APPS: {
            label: "App che ÆHub può aprire",
            help: 'JSON: il nome che dici → il programma, ad esempio {"spotify": "spotify", "code": ["code", "--new-window"]}. Si aprono solo queste, e solo quando ÆHub gira su questo computer (non in Docker).',
        },
    },
});

export function settingText(field: SettingField, lang: Lang): { label: string; help: string } {
    return SETTING_TEXT[lang][field.name] ?? { label: field.label, help: field.help };
}
