/**
 * @file frontend/src/lib/api/system.ts
 * @description The SISTEMA page (F9, ADR-030): what GET /api/system and its
 * sub-routes return, and the names the page shows in each interface
 * language. Pure functions.
 */

import type { Schemas } from "@/lib/api/types";
import { catalog, type Lang } from "@/lib/i18n";
import type { EngineEvent } from "@/lib/nucleo/engine";
import { parseTime } from "@/lib/time";

export type StartupParameter = Schemas["StartupParameter"];

export type MemoryGroup = Schemas["MemoryGroup"];

export type MemoryKind = keyof Schemas["MemoryGroups"];

/** A local model in memory: voice (F9) or the embedder (O1). */
export type LoadedVoice = Schemas["LoadedModel"];

export type SystemView = Schemas["SystemView"];

export type UpdateCheck = Schemas["UpdateCheck"];

/** GET /api/system/events; the events are read as engine events, the fields the page shows. */
export type RecorderResult = Omit<Schemas["RecorderResult"], "events"> & { events: EngineEvent[] };

export interface RecorderFilters {
    q: string;
    event_type: string;
    run_id: string;
}

export type EvalCase = Schemas["EvalCase"];

export type EvalState = Schemas["EvalState"];

export type LogEntry = Schemas["LogEntry"];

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

const API_PATHS = ["/docs", "/redoc", "/openapi.json", "/metrics", "/health"] as const;

type ApiPath = (typeof API_PATHS)[number];

const API_TEXT = catalog<Record<ApiPath, { label: string; help: string }>>("system.API_TEXT", {
    en: {
        "/docs": { label: "API documentation", help: "every route, to try out (Swagger)" },
        "/redoc": { label: "API reference", help: "the same documentation, to read" },
        "/openapi.json": { label: "OpenAPI schema", help: "to generate a client" },
        "/metrics": {
            label: "Prometheus metrics",
            help: "process and Python, for an external monitor",
        },
        "/health": { label: "Health check", help: "the containers' probe: always answers ok" },
    },
    it: {
        "/docs": { label: "Documentazione dell'API", help: "ogni route, da provare (Swagger)" },
        "/redoc": { label: "Riferimento dell'API", help: "la stessa documentazione, da leggere" },
        "/openapi.json": { label: "Schema OpenAPI", help: "per generare un client" },
        "/metrics": {
            label: "Metriche Prometheus",
            help: "processo e Python, per un monitor esterno",
        },
        "/health": {
            label: "Controllo di salute",
            help: "la sonda dei container: risponde sempre ok",
        },
    },
});

/** The API's own pages for tools and developers (F10): they need no login. */
export function apiPages(lang: Lang): { path: string; label: string; help: string }[] {
    return API_PATHS.map((path) => ({ path, ...API_TEXT[lang][path] }));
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

export const MEMORY_LABELS = catalog<Record<MemoryKind, string>>("system.MEMORY_LABELS", {
    en: {
        backend: "Backend (voice included)",
        postgres: "PostgreSQL",
        browser: "Browser's Chromium",
        window: "App window",
        other: "Other processes",
    },
    it: {
        backend: "Backend (voce compresa)",
        postgres: "PostgreSQL",
        browser: "Chromium del browser",
        window: "Finestra dell'app",
        other: "Altri processi",
    },
});

export const MEMORY_ORDER: MemoryKind[] = ["backend", "postgres", "browser", "window", "other"];

type EvalTone = "" | "ok" | "warn" | "bad" | "live";

const EVAL_TONES: Record<EvalState["status"], EvalTone> = {
    idle: "",
    running: "live",
    passed: "ok",
    failed: "bad",
    error: "bad",
};

const EVAL_LABELS = catalog<Record<EvalState["status"], string>>("system.EVAL_LABELS", {
    en: {
        idle: "never run",
        running: "running",
        passed: "passed",
        failed: "failed",
        error: "error",
    },
    it: {
        idle: "mai avviati",
        running: "in corso",
        passed: "superati",
        failed: "non superati",
        error: "errore",
    },
});

export function evalStatus(
    status: EvalState["status"],
    lang: Lang
): { label: string; tone: EvalTone } {
    return { label: EVAL_LABELS[lang][status], tone: EVAL_TONES[status] };
}

export const METRIC_LABELS = catalog<Record<string, string>>("system.METRIC_LABELS", {
    en: {
        cases: "Cases",
        success_rate: "Success",
        tool_accuracy: "Right tools",
        reliability: "Reliability",
        security_pass_rate: "Security",
        hallucination_rate: "Hallucinations",
        mean_cost: "Mean cost",
        total_cost: "Total cost",
        mean_latency_seconds: "Mean latency",
    },
    it: {
        cases: "Casi",
        success_rate: "Successo",
        tool_accuracy: "Tool giusti",
        reliability: "Affidabilità",
        security_pass_rate: "Sicurezza",
        hallucination_rate: "Allucinazioni",
        mean_cost: "Costo medio",
        total_cost: "Costo totale",
        mean_latency_seconds: "Latenza media",
    },
});

/** "1.2 GB", "340 MB", "12 KB" (Italian "1,2 GB"): the page's sizes. */
export function bytesText(bytes: number, lang: Lang = "en"): string {
    const units = ["B", "KB", "MB", "GB", "TB"];
    let value = bytes;
    let unit = 0;
    while (value >= 1024 && unit < units.length - 1) {
        value /= 1024;
        unit += 1;
    }
    const digits = unit >= 3 && value < 10 ? 1 : 0;
    const text = value.toFixed(digits);
    return `${lang === "it" ? text.replace(".", ",") : text} ${units[unit]}`;
}

/** "3 d 4 h" (Italian "3 g 4 h"), "2 h 5 min", "7 min", "40 s". */
export function uptimeText(seconds: number, lang: Lang = "en"): string {
    const s = Math.max(0, Math.floor(seconds));
    const days = Math.floor(s / 86_400);
    const hours = Math.floor((s % 86_400) / 3600);
    const minutes = Math.floor((s % 3600) / 60);
    if (days > 0) {
        return `${days} ${lang === "it" ? "g" : "d"} ${hours} h`;
    }
    if (hours > 0) {
        return `${hours} h ${minutes} min`;
    }
    return minutes > 0 ? `${minutes} min` : `${s} s`;
}

/** A rate metric as a percentage, a cost in dollars, a latency in seconds. */
export function metricText(name: string, value: number, lang: Lang = "en"): string {
    if (name === "cases") {
        return String(value);
    }
    if (name.includes("cost")) {
        return `$${value.toFixed(4)}`;
    }
    if (name.includes("latency")) {
        return `${value.toFixed(2)} s`;
    }
    const percent = `${Math.round(value * 1000) / 10}%`;
    return lang === "it" ? percent.replace(".", ",") : percent;
}

const CLOUD_VOICES: Record<string, string> = { elevenlabs: "ElevenLabs", spacexai: "SpaceXAI" };

/** A local model in memory, in words: "Whisper base, idle for 3 min". */
export function voiceText(voice: LoadedVoice, lang: Lang = "en"): string {
    const cloud = CLOUD_VOICES[voice.config[0] ?? ""];
    const fallback = lang === "it" ? `riserva di ${cloud}` : `${cloud} fallback`;
    const memory = lang === "it" ? "memoria" : "memory";
    const name =
        voice.kind === "stt"
            ? `Whisper ${voice.config[0] ?? ""}`
            : voice.kind === "embedder"
              ? `${voice.config[0] ?? ""} (${memory})`
              : cloud
                ? `Piper ${voice.config[3] ?? ""} (${fallback})`
                : `Piper ${voice.config[1] ?? ""}`;
    const idle = uptimeText(voice.idle_seconds, lang);
    return lang === "it" ? `${name.trim()}, ferma da ${idle}` : `${name.trim()}, idle for ${idle}`;
}

/** "06/11 10:14:09" in local time, from a naive UTC timestamp of the backend. */
export function eventTime(timestamp: string | undefined): string {
    const parsed = timestamp ? parseTime(timestamp) : NaN;
    if (Number.isNaN(parsed)) {
        return timestamp ?? "";
    }
    const date = new Date(parsed);
    const pad = (value: number) => String(value).padStart(2, "0");
    return `${pad(date.getDate())}/${pad(date.getMonth() + 1)} ${date.toTimeString().slice(0, 8)}`;
}

/** The query string of a recorder search or export: empty filters left out. */
export function recorderQuery(
    filters: RecorderFilters,
    extra: Record<string, string> = {}
): string {
    const params = new URLSearchParams();
    for (const [name, value] of Object.entries({ ...filters, ...extra })) {
        if (value.trim()) {
            params.set(name, value.trim());
        }
    }
    const text = params.toString();
    return text ? `?${text}` : "";
}

/** The schema revision of the database against the newest one of the code (D1, ADR-031). */
export function schemaText(revision: string | null, head: string, lang: Lang = "en"): string {
    if (lang === "it") {
        if (!revision) return `non migrato (ultima ${head})`;
        return revision === head
            ? `${revision}, aggiornato`
            : `${revision}, da aggiornare a ${head}`;
    }
    if (!revision) return `not migrated (latest ${head})`;
    return revision === head ? `${revision}, up to date` : `${revision}, to upgrade to ${head}`;
}
