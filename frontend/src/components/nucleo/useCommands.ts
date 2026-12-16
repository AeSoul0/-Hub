/**
 * @file frontend/src/components/nucleo/useCommands.ts
 * @description The commands of the Nucleo. Text goes to
 * /api/orchestrator/ask, voice to /api/orchestrator/listen (transcribed
 * locally, ADR-021), both with delivery=live (N1, ADR-040) and their own id.
 * More can be sent while others run.
 *
 * With the voice off (ADR-087) a typed command goes with output=text: the
 * same engine loop, the whole answer comes back written in markdown and is
 * never spoken.
 *
 * A command ends with the reply of its request, or with its answer.final
 * (or answer.failed) event when the request no longer brings it: a proxy
 * cut it (502/504), it took longer than the request waits (Z1), or the page
 * was left (the reply then goes to the memory, for when you come back).
 * While it runs, its draft (answer.delta) and what it looks like
 * (answer.class, Z1-B) show in the conversation. A request lost on the
 * network waits for the stream to come back: after a restart of ÆHub the
 * command ends saying so (Z4). Files large enough to take a moment go up
 * with their progress on show (roadmap point 4).
 */
import { useCallback, useEffect, useRef, useState } from "react";

import { fetchApi } from "@/lib/api/client";
import {
    postWithProgress,
    UPLOAD_PROGRESS_BYTES,
    uploadBytes,
    type UploadProgress,
} from "@/lib/api/upload";
import { attachmentName, isDiskAttachment, type CommandAttachment } from "@/lib/nucleo/attachments";
import {
    commandEnded,
    commandInterrupted,
    keepLine,
    liveCommands,
    newCommandId,
    onCommandEnded,
    rememberConversation,
} from "@/lib/nucleo/keep";
import { askNotifyPermissionOnce } from "@/lib/notify";
import { useText } from "@/lib/i18n";

import {
    detailOf,
    errorOf,
    TEXT,
    type Announced,
    type DraftState,
    type Reply,
    type Say,
} from "./nucleoText";

interface Options {
    say: Say;
    /** The conversation the command goes on in (N6), and the model chosen for it (point 6). */
    conversation: string;
    model?: string;
    /** The answers are also spoken; false: written only (ADR-087). */
    voiceOn: boolean;
    playAudio: (audioBase64: string) => Promise<void>;
    speakText: (reply: string) => Promise<void>;
}

const without = <T>(current: Record<string, T>, id: string) =>
    Object.fromEntries(Object.entries(current).filter(([key]) => key !== id));

export function useCommands({ say, conversation, model, voiceOn, playAudio, speakText }: Options) {
    const t = useText(TEXT);
    // Commands sent and not answered yet: more can be sent meanwhile.
    const [inFlight, setInFlight] = useState(() => liveCommands.size);
    // The answer of each command while the model writes it (N1), by command id.
    const [drafts, setDrafts] = useState<Record<string, string>>({});
    // The state of each draft (ADR-079).
    const [draftStates, setDraftStates] = useState<Record<string, DraftState>>({});
    // What each command looks like when it arrives, and how long such commands took (Z1-B).
    const [announced, setAnnounced] = useState<Record<string, Announced>>({});
    // The uploads on their way, by command: what has gone of what there is.
    const [uploads, setUploads] = useState<Record<string, UploadProgress>>({});
    // Whether this page is on screen: a reply that comes after it was left
    // goes to the memory, for when you come back.
    const mounted = useRef(false);

    useEffect(() => {
        mounted.current = true;
        return () => {
            mounted.current = false;
            // Their requests answer to a page that is gone: the ends come as events.
            for (const command of liveCommands.values()) {
                command.adrift = true;
            }
        };
    }, []);

    // A command ended, here or in the Nucleo that was left: its draft goes,
    // and the sphere stops thinking when it was the last.
    useEffect(
        () =>
            onCommandEnded((id) => {
                setInFlight(liveCommands.size);
                setDrafts((current) => without(current, id));
                setDraftStates((current) => without(current, id));
                setAnnounced((current) => without(current, id));
            }),
        []
    );

    /** A command answered (or failed): false when its end was already shown. */
    const finish = useCallback((id: string) => {
        if (!liveCommands.delete(id)) {
            return false;
        }
        commandEnded(id);
        return true;
    }, []);

    const handleReply = useCallback(
        async (reply: Reply) => {
            if (reply.stopped) {
                say("system", reply.stopped);
                commandInterrupted();
                return;
            }
            if (reply.transcription) {
                const note = reply.instant ? `${t.instant} · ${reply.instant.ms} ms` : undefined;
                say(
                    "aehub",
                    reply.transcription,
                    undefined,
                    note,
                    reply.full_in_run && reply.run_id ? reply.run_id : undefined,
                    reply.written ?? undefined
                );
            }
            if (reply.written) {
                // Written only (ADR-087): nothing to say.
            } else if (reply.spoken_live) {
                // Already said sentence by sentence while it was written (ADR-079).
            } else if (reply.speak === "sentences" && reply.transcription) {
                await speakText(reply.transcription);
            } else if (reply.audio_base64) {
                await playAudio(reply.audio_base64);
            }
        },
        [say, playAudio, speakText, t.instant]
    );

    /** What a command looks like when it arrives (answer.class). */
    const announce = useCallback((id: string, item: Announced) => {
        if (liveCommands.has(id)) {
            setAnnounced((current) => ({ ...current, [id]: item }));
        }
    }, []);

    /** The draft of a command's answer (answer.delta), or none (answer.reset). */
    const draft = useCallback((id: string, text: string | null) => {
        if (text === null) {
            setDrafts((current) => without(current, id));
            setDraftStates((current) => without(current, id));
        } else if (liveCommands.has(id)) {
            setDrafts((current) => ({ ...current, [id]: text }));
        }
    }, []);

    /** The state of a command's draft (ADR-079). */
    const draftState = useCallback((id: string, state: DraftState) => {
        if (liveCommands.has(id)) {
            setDraftStates((current) => ({ ...current, [id]: state }));
        }
    }, []);

    /** A new command, answered by its request or, when that is cut, by its events. */
    const startCommand = () => {
        const id = newCommandId();
        liveCommands.set(id, { adrift: false });
        setInFlight(liveCommands.size);
        return id;
    };

    /** The command goes on without its request: its answer.final (or answer.failed) ends it. */
    const adrift = (id: string, line: string) => {
        const command = liveCommands.get(id);
        if (command) {
            command.adrift = true;
            say("system", line);
        }
    };

    /** A gateway cut the request (GitHub's port forwarding, after about a minute): wait for the events. */
    const cutByProxy = (id: string, response: Response) => {
        if (response.status !== 502 && response.status !== 504) return false;
        adrift(id, t.stillWorking);
        return true;
    };

    /** The reply of a command, here or, when the page was left, in the memory. */
    const deliver = async (id: string, reply: Reply, heard?: string) => {
        if (!finish(id)) {
            return;
        }
        if (!mounted.current) {
            if (heard) {
                keepLine({ who: "me", text: heard, channel: "voice" });
            }
            if (reply.stopped || reply.transcription) {
                keepLine({
                    who: reply.stopped ? "system" : "aehub",
                    text: reply.stopped || reply.transcription || "",
                    runId: reply.full_in_run && reply.run_id ? reply.run_id : undefined,
                    written: reply.written ?? undefined,
                });
            }
            return;
        }
        if (heard) {
            say("me", heard, "voice");
        }
        await handleReply(reply);
    };

    /** The request failed on the network: the stream says, when it is back, whether ÆHub restarted. */
    const lostOnTheWay = (id: string, error: unknown) => {
        const command = liveCommands.get(id);
        if (!(error instanceof TypeError) || !command) {
            return false;
        }
        command.lost = true;
        adrift(id, t.connectionLost);
        return true;
    };

    /**
     * The event stream is back (Z4). After a restart of ÆHub every command
     * waiting stopped with it; on the same start, those whose request was
     * lost on the network will not bring their end, which is in the history.
     */
    const streamBack = useCallback(
        (restarted: boolean) => {
            if (restarted) commandInterrupted();
            for (const [id, command] of [...liveCommands]) {
                if (!restarted && !command.lost) {
                    continue;
                }
                if (!finish(id)) {
                    continue;
                }
                const line = restarted ? t.restarted : t.connectionBack;
                if (mounted.current) {
                    say("system", line);
                } else {
                    keepLine({ who: "system", text: line });
                }
            }
        },
        [finish, say, t.restarted, t.connectionBack]
    );

    const failed = (id: string, line: string) => {
        if (!finish(id)) {
            return;
        }
        commandInterrupted();
        if (mounted.current) {
            say("system", line);
        } else {
            keepLine({ who: "system", text: line });
        }
    };

    /** The form of a command, on its conversation. */
    const commandForm = (id: string) => {
        const form = new FormData();
        form.append("delivery", "live");
        form.append("command_id", id);
        form.append("conversation", conversation);
        if (model) form.append("model", model);
        rememberConversation(conversation);
        return form;
    };

    /** POST the form, with its progress when its files are large. */
    const upload = async (id: string, path: string, form: FormData): Promise<Response> => {
        const total = uploadBytes(form);
        if (total < UPLOAD_PROGRESS_BYTES || typeof XMLHttpRequest === "undefined") {
            return fetchApi(path, { method: "POST", body: form });
        }
        setUploads((now) => ({ ...now, [id]: { loaded: 0, total } }));
        try {
            return await postWithProgress(path, form, (progress) => {
                if (mounted.current) setUploads((now) => ({ ...now, [id]: progress }));
            });
        } finally {
            if (mounted.current) {
                setUploads((now) => {
                    const rest = { ...now };
                    delete rest[id];
                    return rest;
                });
            }
        }
    };

    /** POST the form; null when a proxy cut the request. */
    const post = async (id: string, path: string, form: FormData): Promise<Reply | null> => {
        const response = await upload(id, path, form);
        if (cutByProxy(id, response)) {
            return null;
        }
        if (!response.ok) {
            throw new Error(await detailOf(response));
        }
        return response.json();
    };

    const send = async (command: string, attachments: CommandAttachment[] = []) => {
        // The first command is a click: the moment to ask for notifications (ADR-037).
        askNotifyPermissionOnce();
        say("me", command, "text", attachments.map(attachmentName).join(", ") || undefined);
        const id = startCommand();
        const form = commandForm(id);
        form.append("text", command);
        for (const file of attachments) {
            if (file instanceof File) form.append("attachments", file);
            else if (isDiskAttachment(file)) form.append("file_paths", file.path);
            else form.append("document_paths", file.path);
        }
        if (!voiceOn) {
            form.append("output", "text");
        }
        try {
            const reply = await post(id, "/api/orchestrator/ask", form);
            if (!reply) return;
            if (reply.working) {
                adrift(id, t.longTask);
                return;
            }
            await deliver(id, reply);
        } catch (error) {
            if (!lostOnTheWay(id, error)) {
                failed(id, `${t.commandFailed} ${errorOf(error)}`);
            }
        }
    };

    /** A spoken command: `record` ends the recording and gives its audio. */
    const sendVoice = async (record: () => Promise<Blob>) => {
        const id = startCommand();
        try {
            const audio = await record();
            const form = commandForm(id);
            form.append("file", audio, "voice.webm");
            const reply = await post(id, "/api/orchestrator/listen", form);
            if (!reply) {
                return;
            }
            if (!reply.heard) {
                failed(id, t.nothingHeard);
                return;
            }
            if (reply.working) {
                say("me", reply.heard, "voice");
                const command = liveCommands.get(id);
                if (command) {
                    command.heardShown = true;
                }
                adrift(id, t.longTask);
                return;
            }
            await deliver(id, reply, reply.heard);
        } catch (error) {
            if (!lostOnTheWay(id, error)) {
                failed(id, `${t.voiceFailed} ${errorOf(error)}`);
            }
        }
    };

    const going = Object.values(uploads);
    return {
        sending: inFlight > 0,
        upload: going.length
            ? going.reduce((sum, one) => ({
                  loaded: sum.loaded + one.loaded,
                  total: sum.total + one.total,
              }))
            : null,
        drafts,
        draftStates,
        draftState,
        announced,
        finish,
        streamBack,
        handleReply,
        announce,
        draft,
        send,
        sendVoice,
    };
}
