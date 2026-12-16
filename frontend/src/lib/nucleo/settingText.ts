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
            label: "Model for the roles without their own",
            help: "OpenAI model of the roles that have no models of their own.",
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
            label: "How much the models think",
            help: 'Before answering: low, medium, high, very high, maximum. More thinking gives better answers on hard tasks, but slower and dearer. Automatic: the lowest that does each step well, by role, one level higher when a step comes back. Quick calls (the spoken reply, "Done: …") always think little.',
        },
        AEHUB_FORCE_ROLE: {
            label: "Always use one role",
            help: "Every task goes to this role instead of the one Aurora picks from the text. Empty: Aurora picks (recommended).",
        },
        AEHUB_LOCAL_BASE_URL: {
            label: "Address of your local models",
            help: "Address of the OpenAI-compatible server of the local provider (Ollama, LM Studio, vLLM).",
        },
        AEHUB_MODEL_PRICES: {
            label: "Prices (JSON)",
            help: 'Model → {"input": USD, "output": USD} per 1M tokens. The price table writes it.',
        },
        AEHUB_PRICE_UPDATES: {
            label: "Read the published prices every day",
            help: "on: once a day ÆHub reads the prices the providers publish (LiteLLM's public table) and uses them for the models you gave no price. off: nothing is downloaded.",
        },
        AEHUB_DEFAULT_MODEL_PRICE: {
            label: "Price assumed for a model with no known price",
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
            label: "Warn me when this share of the budget is spent",
            help: "Between 0 and 1: 0.8 warns at 80% of the monthly budget.",
        },
        AEHUB_RUN_TIMEOUT_SECONDS: {
            label: "Longest working time of a run (seconds)",
            help: "Waiting for an approval does not count. 0 removes the limit.",
        },
        AEHUB_RUN_MAX_FAILED_TOOL_CALLS: {
            label: "Tool errors before a run stops",
            help: "The run stops after this many errors of its tools. 0 removes the limit.",
        },
        AEHUB_RUN_MAX_FILES_MODIFIED: {
            label: "Files a run may change",
            help: "The run stops after changing this many files. 0 removes the limit.",
        },
        AEHUB_RUN_MAX_SUBAGENTS: {
            label: "Helpers a run may start (subagents)",
            help: "How many subagents a run can start with delegate_task. Their cost counts for the run. 0 turns delegation off.",
        },
        AEHUB_PLAN_CONFIRM_COST: {
            label: "Ask me before a plan that costs more than (USD)",
            help: "A long task whose plan is estimated to cost more asks before starting. 0 never asks for the cost.",
        },
        AEHUB_PLAN_CONFIRM_MINUTES: {
            label: "Ask me before a plan that takes longer than (minutes)",
            help: "A long task whose plan is estimated to take longer asks before starting. 0 never asks for the time.",
        },
        AEHUB_APPROVAL_TTL_SECONDS: {
            label: "Time to answer an approval (seconds)",
            help: "An approval not decided within this time is denied. Applies to new requests.",
        },
        AEHUB_BREAKER_THRESHOLD: {
            label: "Errors in a row before trying the next model",
            help: "After this many errors in a row a model of the chain is set aside for a while, and the next one answers.",
        },
        AEHUB_BREAKER_COOLDOWN_SECONDS: {
            label: "How long a failing model is set aside (seconds)",
            help: "How long a failing model stays skipped before it is tried again.",
        },
        AEHUB_CONTEXT_BUDGET: {
            label: "Text sent to the model in one request (tokens)",
            help: "Tokens of one request to the model, split among the context levels L0–L5.",
        },
        AEHUB_SNAPSHOT_EVERY: {
            label: "Steps before the oldest are summarized",
            help: "The oldest calls leave the recent window and are summarized (10–20).",
        },
        AEHUB_CONTEXT_COMPACT_AT: {
            label: "Tidy up the conversation when the model's memory is this full",
            help: "Share of the model's context window (0.3–0.95): a task that fills more compacts its conversation as soon as it ends, never in the middle.",
        },
        AEHUB_MODEL_CONTEXT: {
            label: "Memory size of each model (JSON)",
            help: 'Model name or name start → tokens, over the known windows: {"qwen3:8b": 32768}. For a local server, its own setting (Ollama: OLLAMA_CONTEXT_LENGTH).',
        },
        AEHUB_TERSE_STYLE: {
            label: "Short, direct answers",
            help: "Aurora answers first, without filler, keeps code, numbers and errors exactly, and writes warnings, irreversible actions and questions in full sentences.",
        },
        AEHUB_PROMPT_CACHE: {
            label: "Reuse what the model already read (cheaper)",
            help: "The provider keeps the tools, the instructions and the conversation so far: the next request reads them back at about a tenth of the price.",
        },
        AEHUB_INSTANT_COMMANDS: {
            label: "Recognize simple commands without the model",
            help: "Simple commands (open an app or a folder, a light on or off, lock a door) run at once, without the model. Anything else goes to the engine.",
        },
        AEHUB_APPS: {
            label: "Apps ÆHub may open",
            help: 'JSON: the name you say → the program, e.g. {"spotify": "spotify", "code": ["code", "--new-window"]}. Only these can be opened, and only when ÆHub runs on this computer (not in Docker).',
        },
    },
    it: {
        OPENAI_MODEL: {
            label: "Modello dei ruoli senza modelli propri",
            help: "Modello OpenAI dei ruoli che non hanno modelli propri.",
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
            label: "Quanto ragionano i modelli",
            help: "Prima di rispondere: basso, medio, alto, molto alto, massimo. Più ragionamento dà risposte migliori sui compiti difficili, ma più lente e care. Automatico: il minimo che basta per ogni passo, per ruolo, un livello in più quando un passo torna indietro. Le chiamate rapide (la risposta parlata, «Fatto: …») ragionano sempre poco.",
        },
        AEHUB_FORCE_ROLE: {
            label: "Usa sempre lo stesso ruolo",
            help: "Ogni compito va a questo ruolo invece di quello che Aurora sceglie dal testo. Vuoto: sceglie Aurora (consigliato).",
        },
        AEHUB_LOCAL_BASE_URL: {
            label: "Indirizzo dei tuoi modelli locali",
            help: "Indirizzo del server compatibile OpenAI del provider locale (Ollama, LM Studio, vLLM).",
        },
        AEHUB_MODEL_PRICES: {
            label: "Prezzi (JSON)",
            help: 'Modello → {"input": USD, "output": USD} per 1M di token. Lo scrive la tabella dei prezzi.',
        },
        AEHUB_PRICE_UPDATES: {
            label: "Leggi ogni giorno i prezzi pubblicati",
            help: "on: una volta al giorno ÆHub legge i prezzi che pubblicano i provider (la tabella pubblica di LiteLLM) e li usa per i modelli a cui non hai dato un prezzo. off: non scarica nulla.",
        },
        AEHUB_DEFAULT_MODEL_PRICE: {
            label: "Prezzo supposto per un modello senza prezzo noto",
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
            label: "Avvisami quando ho speso questa parte del budget",
            help: "Tra 0 e 1: 0.8 avvisa all'80% del budget mensile.",
        },
        AEHUB_RUN_TIMEOUT_SECONDS: {
            label: "Tempo massimo di lavoro di una run (secondi)",
            help: "L'attesa di un'approvazione non conta. 0 toglie il limite.",
        },
        AEHUB_RUN_MAX_FAILED_TOOL_CALLS: {
            label: "Errori degli strumenti prima che una run si fermi",
            help: "La run si ferma dopo questi errori dei suoi strumenti. 0 toglie il limite.",
        },
        AEHUB_RUN_MAX_FILES_MODIFIED: {
            label: "File che una run può modificare",
            help: "La run si ferma dopo aver modificato questi file. 0 toglie il limite.",
        },
        AEHUB_RUN_MAX_SUBAGENTS: {
            label: "Aiutanti che una run può avviare (sub-agenti)",
            help: "Quanti sub-agenti una run può avviare con delegate_task. Il loro costo conta per la run. 0 spegne la delega.",
        },
        AEHUB_PLAN_CONFIRM_COST: {
            label: "Chiedimi prima di un piano che costa più di (USD)",
            help: "Un compito lungo il cui piano costa, secondo la stima, di più chiede prima di partire. 0 non chiede mai per il costo.",
        },
        AEHUB_PLAN_CONFIRM_MINUTES: {
            label: "Chiedimi prima di un piano che dura più di (minuti)",
            help: "Un compito lungo il cui piano richiede, secondo la stima, più tempo chiede prima di partire. 0 non chiede mai per il tempo.",
        },
        AEHUB_APPROVAL_TTL_SECONDS: {
            label: "Tempo per rispondere a un'approvazione (secondi)",
            help: "Un'approvazione non decisa entro questo tempo viene negata. Vale per le nuove richieste.",
        },
        AEHUB_BREAKER_THRESHOLD: {
            label: "Errori di fila prima di provare il modello successivo",
            help: "Dopo questi errori di fila un modello della catena viene messo da parte per un po', e risponde il successivo.",
        },
        AEHUB_BREAKER_COOLDOWN_SECONDS: {
            label: "Per quanto un modello che sbaglia resta da parte (secondi)",
            help: "Quanto resta saltato un modello che sbaglia prima di riprovarlo.",
        },
        AEHUB_CONTEXT_BUDGET: {
            label: "Testo mandato al modello in una richiesta (token)",
            help: "Token di una richiesta al modello, divisi tra i livelli di contesto L0–L5.",
        },
        AEHUB_SNAPSHOT_EVERY: {
            label: "Passi prima di riassumere i più vecchi",
            help: "Le chiamate più vecchie escono dalla finestra recente e vengono riassunte (10–20).",
        },
        AEHUB_CONTEXT_COMPACT_AT: {
            label: "Riordina la conversazione quando la memoria del modello è piena al",
            help: "Quota della finestra di contesto del modello (0,3–0,95): un compito che la riempie di più compatta la conversazione appena finisce, mai a metà.",
        },
        AEHUB_MODEL_CONTEXT: {
            label: "Memoria di ogni modello (JSON)",
            help: 'Nome del modello o suo inizio → token, sopra le finestre note: {"qwen3:8b": 32768}. Per un server locale, il suo valore (Ollama: OLLAMA_CONTEXT_LENGTH).',
        },
        AEHUB_TERSE_STYLE: {
            label: "Risposte brevi e dirette",
            help: "Aurora risponde subito, senza riempitivi, riporta codice, numeri ed errori esatti, e scrive avvisi, azioni irreversibili e domande in frasi complete.",
        },
        AEHUB_PROMPT_CACHE: {
            label: "Riusa quello che il modello ha già letto (costa meno)",
            help: "Il provider conserva gli strumenti, le istruzioni e la conversazione fin qui: la richiesta dopo li rilegge a circa un decimo del prezzo.",
        },
        AEHUB_INSTANT_COMMANDS: {
            label: "Riconosci i comandi semplici senza il modello",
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
