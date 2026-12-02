/**
 * @file frontend/src/components/nucleo/nucleoText.ts
 * @description What the parts of the Nucleo share: its texts in Italian and
 * English, the shape of a command's reply, and a few small helpers.
 */
import { catalog } from "@/lib/i18n";
import type { ChatLine } from "@/lib/nucleo/keep";
import type { Schemas } from "@/lib/api/types";

export interface Reply {
    heard?: string;
    transcription?: string;
    audio_base64?: string;
    audio_mime?: string;
    // Set when the command ran at once, without the engine (ADR-035).
    instant?: { tool: string; ms: number; success: boolean };
    // "sentences": no audio here, the Nucleo speaks the answer piece by piece (N1).
    speak?: "sentences";
    // The run was stopped (by you, the global stop, a limit or the budget): a system line.
    stopped?: string;
    // Still running when the request stopped waiting (Z1): the answer follows as answer.final.
    working?: boolean;
    // The run that answered, and whether its history says more than this reply (Z2b).
    run_id?: string;
    full_in_run?: boolean;
}

/** A command as announced by answer.class (Z1-B). */
export interface Announced {
    guess: "simple" | "long";
    /** The median time of the past commands with the same guess, in seconds; null the first time. */
    estimate: number | null;
    since: number;
}

/** The month's spend the Nucleo shows, from GET /api/runs/stats. */
export type Budget = Pick<Schemas["Budget"], "month_spent" | "monthly_budget">;

export const TEXT = catalog({
    en: {
        denied: "denied · the call does not start",
        allowed: "allowed",
        commandFailed: "The command did not start:",
        stillWorking:
            "The connection was cut, but ÆHub is still working: the answer will appear here.",
        longTask: "This takes longer: ÆHub goes on working and the answer will appear here.",
        reminder: "⏰ Reminder:",
        instant: "instant",
        draft: "draft · being checked",
        fullInRun: "Full answer, step by step, in the run's history",
        working: {
            simple: "Answering",
            long: "Working on it: this may take several steps",
        },
        usually: "usually about {s}",
        soFar: "{s} so far",
        micUnavailable: "Microphone not available:",
        micMissing: "The microphone is not available in this browser.",
        nothingHeard: "I heard nothing: try again closer to the microphone.",
        voiceFailed: "The voice did not arrive:",
        decisionFailed: "Decision not recorded:",
        stopFailed: "The run did not stop:",
        halted: "Engine stopped: the running runs stop and new ones are refused until you resume.",
        stopAllFailed: "Stop failed:",
        resumeFailed: "The engine does not restart:",
        panels: "Panels",
        conversation: "CONVERSATION",
        engine: "ENGINE",
        engineChip: "engine",
        online: "online",
        offline: "offline",
        activeRuns: "active runs",
        haltedButton: "ENGINE STOPPED · RESUME",
        confirmStop: "SURE? STOP EVERYTHING",
        stopAll: "STOP EVERYTHING",
        month: "month",
        conversationTitle: "Conversation",
        conversationView: "Conversation view",
        chatTab: "CONVERSATION",
        historyTab: "HISTORY",
        openFailed: "The conversation did not open:",
        emptyChat: "Your commands and the answers appear here.",
        me: "You",
        system: "System",
        channels: { voice: "voice", text: "text" },
        engineTitle: "Engine",
        engineView: "Engine view",
        events: "EVENTS",
        runs: "RUNS",
        emptyLog: "Run events appear here while the engine works.",
        sendVoice: "Stop and send the voice",
        speak: "Speak",
        roleLabel: "Role of the command",
        roleTitle: "Who works on the command: auto lets the triage choose",
        command: "Command",
        placeholder: "Type a command…",
        send: "SEND",
        hint: "SPACE to speak · drag the edge of the panels to make them taller",
        wake: {
            loading: (word: string) => `Wake word: loading «${word}»…`,
            listening: (word: string) => `Listening for «${word}»`,
            paused: (word: string) => `«${word}» paused while I listen or answer`,
            blocked: (word: string) => `Touch the page to start listening for «${word}»`,
            error: (word: string, detail: string) => `«${word}» not available: ${detail}`,
            speak: "speak now · it ends when you stop",
        },
    },
    it: {
        denied: "negata · la chiamata non parte",
        allowed: "consentita",
        commandFailed: "Il comando non è partito:",
        stillWorking:
            "La connessione si è interrotta, ma ÆHub sta ancora lavorando: la risposta arriverà qui.",
        longTask: "Ci vuole più tempo: ÆHub continua a lavorare e la risposta arriverà qui.",
        reminder: "⏰ Promemoria:",
        instant: "istantaneo",
        draft: "bozza · in verifica",
        fullInRun: "Risposta completa, passo per passo, nello storico della run",
        working: {
            simple: "Sto rispondendo",
            long: "Ci lavoro: potrebbe richiedere più passi",
        },
        usually: "di solito circa {s}",
        soFar: "{s} finora",
        micUnavailable: "Microfono non disponibile:",
        micMissing: "Il microfono non è disponibile in questo browser.",
        nothingHeard: "Non ho sentito niente: riprova più vicino al microfono.",
        voiceFailed: "La voce non è arrivata:",
        decisionFailed: "Decisione non registrata:",
        stopFailed: "La run non si è fermata:",
        halted: "Motore fermato: le run in corso si fermano e le nuove sono rifiutate finché non riprendi.",
        stopAllFailed: "Stop non riuscito:",
        resumeFailed: "Il motore non riparte:",
        panels: "Pannelli",
        conversation: "CONVERSAZIONE",
        engine: "MOTORE",
        engineChip: "motore",
        online: "in linea",
        offline: "offline",
        activeRuns: "run attive",
        haltedButton: "MOTORE FERMO · RIPRENDI",
        confirmStop: "CONFERMI? FERMA TUTTO",
        stopAll: "FERMA TUTTO",
        month: "mese",
        conversationTitle: "Conversazione",
        conversationView: "Vista della conversazione",
        chatTab: "CONVERSAZIONE",
        historyTab: "CRONOLOGIA",
        openFailed: "La conversazione non si è aperta:",
        emptyChat: "Qui compaiono i tuoi comandi e le risposte.",
        me: "Tu",
        system: "Sistema",
        channels: { voice: "voce", text: "testo" },
        engineTitle: "Motore",
        engineView: "Vista del motore",
        events: "EVENTI",
        runs: "RUN",
        emptyLog: "Gli eventi delle run compaiono qui mentre il motore lavora.",
        sendVoice: "Ferma e invia la voce",
        speak: "Parla",
        roleLabel: "Ruolo del comando",
        roleTitle: "Chi lavora sul comando: automatico lascia scegliere il triage",
        command: "Comando",
        placeholder: "Scrivi un comando…",
        send: "INVIA",
        hint: "SPAZIO per parlare · trascina il bordo dei pannelli per allungarli",
        wake: {
            loading: (word: string) => `Parola di attivazione: carico «${word}»…`,
            listening: (word: string) => `In ascolto di «${word}»`,
            paused: (word: string) => `«${word}» in pausa mentre ascolto o rispondo`,
            blocked: (word: string) => `Tocca la pagina per ascoltare «${word}»`,
            error: (word: string, detail: string) => `«${word}» non disponibile: ${detail}`,
            speak: "parla ora · finisce quando smetti",
        },
    },
});

/** Who says a line in the conversation, what, by which channel, with which note. */
export type Say = (
    who: ChatLine["who"],
    line: string,
    channel?: ChatLine["channel"],
    note?: string,
    runId?: string
) => void;

export const errorOf = (error: unknown) => (error instanceof Error ? error.message : String(error));

export const silence = () => 0;
export const CHAT_LIMIT = 100;
// A burst of run events reads the live runs once.
export const LIVE_REFRESH_MS = 300;
// The second click on "stop all" must come within this time.
export const CONFIRM_MS = 4000;

export async function detailOf(response: Response): Promise<string> {
    try {
        const body = await response.json();
        if (typeof body?.detail === "string") {
            return body.detail;
        }
    } catch {
        // not JSON
    }
    return `HTTP ${response.status}`;
}
