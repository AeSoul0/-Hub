/**
 * @file frontend/src/lib/api/startupParameters.ts
 * @description SYSTEM's startup parameters in plain words (F9, ADR-030): what
 * each one is for, its value as a person reads it ("On this computer, port
 * 5432"), and the themes they are grouped by. Pure functions.
 */

import type { Schemas } from "@/lib/api/types";
import { catalog, type Lang } from "@/lib/i18n";

export type StartupParameter = Schemas["StartupParameter"];

export const PARAMETER_LABELS = catalog<Record<string, string>>("system.PARAMETER_LABELS", {
    en: {
        POSTGRES_URL: "Database",
        REDIS_URL: "Message broker (Redis)",
        AEHUB_EVENT_BUS: "Live updates",
        AEHUB_HOST: "Who can connect",
        AEHUB_ALLOWED_HOSTS: "Other names for ÆHub",
        FRONTEND_URL: "Address of the interface",
        AEHUB_ALLOWED_ORIGINS: "Other sites allowed in",
        AEHUB_DATA_DIR: "Data folder",
        AEHUB_ALLOWED_DIRS: "Agent's working folder",
        AEHUB_VOICE_MODELS_DIR: "Voice models",
        AEHUB_SKILL_INDEX_PATH: "Tool search index",
        AEHUB_FLIGHT_RECORDER_PATH: "Run log",
        AEHUB_HOME_DEVICES: "Home devices file",
        AEHUB_PG_BIN: "Database programs",
        AEHUB_FRONTEND_DIR: "Interface files",
        AEHUB_TELEMETRY_CONSOLE: "Technical traces in the log",
        ENVIRONMENT: "Mode",
        OPENAI_BASE_URL: "OpenAI service",
        OPENROUTER_BASE_URL: "OpenRouter service",
    },
    it: {
        POSTGRES_URL: "Database",
        REDIS_URL: "Smistamento messaggi (Redis)",
        AEHUB_EVENT_BUS: "Aggiornamenti in diretta",
        AEHUB_HOST: "Chi può collegarsi",
        AEHUB_ALLOWED_HOSTS: "Altri nomi di ÆHub",
        FRONTEND_URL: "Indirizzo dell'interfaccia",
        AEHUB_ALLOWED_ORIGINS: "Altri siti ammessi",
        AEHUB_DATA_DIR: "Cartella dei dati",
        AEHUB_ALLOWED_DIRS: "Cartella di lavoro dell'agente",
        AEHUB_VOICE_MODELS_DIR: "Modelli vocali",
        AEHUB_SKILL_INDEX_PATH: "Indice per cercare gli strumenti",
        AEHUB_FLIGHT_RECORDER_PATH: "Registro delle esecuzioni",
        AEHUB_HOME_DEVICES: "File dei dispositivi di casa",
        AEHUB_PG_BIN: "Programmi del database",
        AEHUB_FRONTEND_DIR: "File dell'interfaccia",
        AEHUB_TELEMETRY_CONSOLE: "Tracce tecniche nel log",
        ENVIRONMENT: "Modalità",
        OPENAI_BASE_URL: "Servizio OpenAI",
        OPENROUTER_BASE_URL: "Servizio OpenRouter",
    },
});

/** One line on what each parameter is for. */
export const PARAMETER_HELP = catalog<Record<string, string>>("system.PARAMETER_HELP", {
    en: {
        POSTGRES_URL: "Where conversations, memories and settings are saved.",
        REDIS_URL: "Carries the live events between the parts of ÆHub.",
        AEHUB_EVENT_BUS: "How the pages hear what the engine is doing.",
        AEHUB_HOST: "Which devices can reach ÆHub.",
        AEHUB_ALLOWED_HOSTS: "Addresses besides this computer that ÆHub answers to.",
        FRONTEND_URL: "Where the pages you are using come from.",
        AEHUB_ALLOWED_ORIGINS: "Other sites that may send requests to ÆHub.",
        AEHUB_DATA_DIR: "ÆHub's own files: database, logs, voice.",
        AEHUB_ALLOWED_DIRS: "Where the agent reads and writes files.",
        AEHUB_VOICE_MODELS_DIR: "Speech models, downloaded once.",
        AEHUB_SKILL_INDEX_PATH: "Lets each request find its tools quickly.",
        AEHUB_FLIGHT_RECORDER_PATH: "Every step of every run, for the history.",
        AEHUB_HOME_DEVICES: "The lights and devices ÆHub can control.",
        AEHUB_PG_BIN: "The programs that run the database.",
        AEHUB_FRONTEND_DIR: "The pages, when ÆHub serves them itself.",
        AEHUB_TELEMETRY_CONSOLE: "Detailed timings, for developers.",
        ENVIRONMENT: "How ÆHub is running.",
        OPENAI_BASE_URL: "Where requests to OpenAI's models go.",
        OPENROUTER_BASE_URL: "Where requests to OpenRouter's models go.",
    },
    it: {
        POSTGRES_URL: "Dove si salvano conversazioni, memorie e impostazioni.",
        REDIS_URL: "Porta gli eventi in diretta tra le parti di ÆHub.",
        AEHUB_EVENT_BUS: "Come le pagine sanno cosa sta facendo il motore.",
        AEHUB_HOST: "Quali dispositivi possono raggiungere ÆHub.",
        AEHUB_ALLOWED_HOSTS: "Indirizzi oltre a questo computer a cui ÆHub risponde.",
        FRONTEND_URL: "Da dove arrivano le pagine che stai usando.",
        AEHUB_ALLOWED_ORIGINS: "Altri siti che possono mandare richieste a ÆHub.",
        AEHUB_DATA_DIR: "I file di ÆHub: database, log, voce.",
        AEHUB_ALLOWED_DIRS: "Dove l'agente legge e scrive file.",
        AEHUB_VOICE_MODELS_DIR: "I modelli vocali, scaricati una volta.",
        AEHUB_SKILL_INDEX_PATH: "Fa trovare in fretta gli strumenti di ogni richiesta.",
        AEHUB_FLIGHT_RECORDER_PATH: "Ogni passo di ogni esecuzione, per lo storico.",
        AEHUB_HOME_DEVICES: "Le luci e i dispositivi che ÆHub può comandare.",
        AEHUB_PG_BIN: "I programmi che fanno girare il database.",
        AEHUB_FRONTEND_DIR: "Le pagine, quando le serve ÆHub stesso.",
        AEHUB_TELEMETRY_CONSOLE: "Tempi dettagliati, per gli sviluppatori.",
        ENVIRONMENT: "Come sta girando ÆHub.",
        OPENAI_BASE_URL: "Dove vanno le richieste ai modelli di OpenAI.",
        OPENROUTER_BASE_URL: "Dove vanno le richieste ai modelli di OpenRouter.",
    },
});

export type ParameterGroup = "data" | "access" | "engine" | "models";

/** The parameters by what they are about; one the page does not know goes under "engine". */
export const PARAMETER_GROUPS: { group: ParameterGroup; names: string[] }[] = [
    {
        group: "data",
        names: [
            "AEHUB_DATA_DIR",
            "POSTGRES_URL",
            "AEHUB_ALLOWED_DIRS",
            "AEHUB_VOICE_MODELS_DIR",
            "AEHUB_FLIGHT_RECORDER_PATH",
            "AEHUB_SKILL_INDEX_PATH",
            "AEHUB_HOME_DEVICES",
        ],
    },
    {
        group: "access",
        names: [
            "AEHUB_HOST",
            "FRONTEND_URL",
            "AEHUB_ALLOWED_HOSTS",
            "AEHUB_ALLOWED_ORIGINS",
            "ENVIRONMENT",
        ],
    },
    {
        group: "engine",
        names: [
            "AEHUB_EVENT_BUS",
            "REDIS_URL",
            "AEHUB_PG_BIN",
            "AEHUB_FRONTEND_DIR",
            "AEHUB_TELEMETRY_CONSOLE",
        ],
    },
    { group: "models", names: ["OPENAI_BASE_URL", "OPENROUTER_BASE_URL"] },
];

export const GROUP_LABELS = catalog<Record<ParameterGroup, string>>("system.GROUP_LABELS", {
    en: {
        data: "Your data",
        access: "Access",
        engine: "Inside the engine",
        models: "Model services",
    },
    it: {
        data: "I tuoi dati",
        access: "Accesso",
        engine: "Dentro il motore",
        models: "Servizi dei modelli",
    },
});

/** Each group's parameters, in the page's order. */
export function groupParameters(
    items: StartupParameter[]
): { group: ParameterGroup; items: StartupParameter[] }[] {
    const known = new Set(PARAMETER_GROUPS.flatMap((entry) => entry.names));
    return PARAMETER_GROUPS.map(({ group, names }) => ({
        group,
        items: [
            ...names.flatMap((name) => items.filter((item) => item.name === name)),
            ...(group === "engine" ? items.filter((item) => !known.has(item.name)) : []),
        ],
    })).filter((entry) => entry.items.length > 0);
}

const VALUE_TEXT = catalog("system.VALUE_TEXT", {
    en: {
        notSet: "Not set",
        none: "None",
        found: "Found by itself",
        notServed: "Not served by ÆHub",
        here: (port: string) => (port ? `On this computer, port ${port}` : "On this computer"),
        elsewhere: (host: string) => `On ${host}`,
        insideApp: "Inside the app, nothing else needed",
        throughRedis: "Through Redis",
        onlyHere: "Only this computer",
        network: "Every device on your network",
        on: "On",
        off: "Off",
        desktop: "Desktop app",
        production: "Production: cookies only over HTTPS",
        development: "Development",
        official: (service: string) => `${service}'s own service`,
        custom: (host: string) => `Your own address: ${host}`,
    },
    it: {
        notSet: "Non impostato",
        none: "Nessuno",
        found: "Trovati da soli",
        notServed: "Non serviti da ÆHub",
        here: (port: string) => (port ? `Su questo computer, porta ${port}` : "Su questo computer"),
        elsewhere: (host: string) => `Su ${host}`,
        insideApp: "Dentro l'app, non serve altro",
        throughRedis: "Tramite Redis",
        onlyHere: "Solo questo computer",
        network: "Ogni dispositivo della tua rete",
        on: "Attive",
        off: "Spente",
        desktop: "App desktop",
        production: "Produzione: cookie solo in HTTPS",
        development: "Sviluppo",
        official: (service: string) => `Il servizio di ${service}`,
        custom: (host: string) => `Un tuo indirizzo: ${host}`,
    },
});

const LOOPBACK = new Set(["127.0.0.1", "localhost", "::1", "[::1]"]);

function where(raw: string, lang: Lang): string {
    const text = VALUE_TEXT[lang];
    try {
        const url = new URL(raw);
        return LOOPBACK.has(url.hostname) ? text.here(url.port) : text.elsewhere(url.hostname);
    } catch {
        return raw;
    }
}

function service(raw: string, official: string, name: string, lang: Lang): string {
    const text = VALUE_TEXT[lang];
    try {
        const host = new URL(raw).hostname;
        return host === official ? text.official(name) : text.custom(host);
    } catch {
        return raw;
    }
}

/**
 * A parameter's value as a person reads it: "On this computer, port 5432"
 * for a database address, "Only this computer" for 127.0.0.1. Folders and
 * anything the page does not know are shown as they are.
 */
export function plainValue(item: StartupParameter, lang: Lang): string {
    const text = VALUE_TEXT[lang];
    const raw = item.value;

    if (raw === null || raw === "") {
        switch (item.name) {
            case "AEHUB_ALLOWED_HOSTS":
            case "AEHUB_ALLOWED_ORIGINS":
            case "AEHUB_HOME_DEVICES":
                return text.none;
            case "AEHUB_PG_BIN":
                return text.found;
            case "AEHUB_FRONTEND_DIR":
                return text.notServed;
            default:
                return text.notSet;
        }
    }

    switch (item.name) {
        case "POSTGRES_URL":
        case "FRONTEND_URL":
            return where(raw, lang);
        case "REDIS_URL":
            return raw.startsWith("memory:") ? text.insideApp : where(raw, lang);
        case "AEHUB_EVENT_BUS":
            return raw === "memory" ? text.insideApp : raw === "redis" ? text.throughRedis : raw;
        case "AEHUB_HOST":
            return LOOPBACK.has(raw)
                ? text.onlyHere
                : raw === "0.0.0.0" || raw === "::"
                  ? text.network
                  : raw;
        case "AEHUB_ALLOWED_HOSTS":
        case "AEHUB_ALLOWED_ORIGINS":
            return raw
                .split(",")
                .map((part) => part.trim())
                .filter(Boolean)
                .join(", ");
        case "AEHUB_TELEMETRY_CONSOLE":
            return raw === "0" ? text.off : text.on;
        case "ENVIRONMENT":
            return raw === "desktop" || raw === "production" || raw === "development"
                ? text[raw]
                : raw;
        case "OPENAI_BASE_URL":
            return service(raw, "api.openai.com", "OpenAI", lang);
        case "OPENROUTER_BASE_URL":
            return service(raw, "openrouter.ai", "OpenRouter", lang);
        default:
            return raw;
    }
}

export const SOURCE_LABELS = catalog<Record<StartupParameter["source"], string>>(
    "system.SOURCE_LABELS",
    {
        en: { environment: "set when ÆHub started", default: "ÆHub's default", unset: "not set" },
        it: {
            environment: "impostato all'avvio",
            default: "predefinito di ÆHub",
            unset: "non impostato",
        },
    }
);
