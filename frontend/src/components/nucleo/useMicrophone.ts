/**
 * @file frontend/src/components/nucleo/useMicrophone.ts
 * @description The microphone of the Nucleo. The button or SPACE (when no
 * field has the focus) starts the recording and, pressed again, sends it as
 * a voice command.
 *
 * N2 (ADR-041): with the voice on and a wake word chosen, the page listens
 * for it in the browser (wakeListener.ts); once heard, a short tone and the
 * recording starts as with the button, and ends by itself when the speaker
 * stops. Listening pauses while a command is recorded, sent or spoken
 * (`busyElsewhere`: sent or spoken), so the reply does not wake it.
 */
import { useCallback, useEffect, useRef, useState } from "react";

import { chime, startRecording, type Recording } from "@/lib/nucleo/audio";
import {
    startWakeListener,
    type WakeListener,
    type ListenerStatus,
} from "@/lib/nucleo/wakeListener";
import { askNotifyPermissionOnce } from "@/lib/notify";
import { markSpeechEnd } from "@/lib/nucleo/voiceClock";
import { useInterface, useText } from "@/lib/i18n";

import { errorOf, silence, TEXT, type Say } from "./nucleoText";

interface Options {
    say: Say;
    /** Send the recording: `record` ends it and gives its audio. */
    sendVoice: (record: () => Promise<Blob>) => Promise<void>;
    /** The loudness the sphere follows. */
    setLevel: (meter: () => number) => void;
    /** A command is being sent or spoken: the wake word waits. */
    busyElsewhere: boolean;
    /** The Nucleo's voice switch (ADR-087): off, the wake word does not listen. */
    voiceOn?: boolean;
}

export function useMicrophone({
    say,
    sendVoice,
    setLevel,
    busyElsewhere,
    voiceOn = true,
}: Options) {
    const t = useText(TEXT);
    const [listening, setListening] = useState(false);
    // The recording was started by the word: it ends by itself.
    const [byWordNow, setByWordNow] = useState(false);
    const recording = useRef<Recording | null>(null);
    // The wake word (N2): only with the voice on and a word chosen.
    const iface = useInterface();
    const wake = voiceOn && iface?.voice.enabled && iface.wake.word !== "off" ? iface.wake : null;
    const wakeWord = wake?.word ?? "";
    const wakeThreshold = wake?.threshold ?? 0;
    const [wakeStatus, setWakeStatus] = useState<{ status: ListenerStatus; detail: string } | null>(
        null
    );
    const wakeListener = useRef<WakeListener | null>(null);

    // Leaving the page closes the microphone.
    useEffect(() => () => recording.current?.cancel(), []);

    // `byWord`: started by the wake word, so it ends by itself when the speaker stops.
    const toggleMic = async (byWord = false) => {
        if (!voiceOn && !listening) return;
        if (!listening) {
            askNotifyPermissionOnce();
            try {
                const started = await startRecording(
                    t.micMissing,
                    byWord ? { onEnd: () => void toggleRef.current() } : {}
                );
                recording.current = started;
                setLevel(started.level);
                setByWordNow(byWord);
                setListening(true);
            } catch (error) {
                say("system", `${t.micUnavailable} ${errorOf(error)}`);
                wakeListener.current?.resume();
            }
            return;
        }

        const current = recording.current;
        recording.current = null;
        // The spoken command ends here: the voice's clock starts (Z6).
        markSpeechEnd();
        setLevel(silence);
        setListening(false);
        if (current) {
            await sendVoice(() => current.stop());
        }
    };

    // Space toggles the microphone when no field has the focus.
    const toggleRef = useRef(toggleMic);
    useEffect(() => {
        toggleRef.current = toggleMic;
    });
    useEffect(() => {
        const onKey = (event: KeyboardEvent) => {
            const target = event.target as HTMLElement | null;
            if (
                event.code !== "Space" ||
                event.repeat ||
                target?.closest("input, textarea, select, button, [role=separator]")
            ) {
                return;
            }
            event.preventDefault();
            void toggleRef.current();
        };
        window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    }, []);

    // The word was heard: a short tone, then the command, as with the button.
    const busyRef = useRef(false);
    const onWake = useCallback(async () => {
        if (busyRef.current) {
            wakeListener.current?.resume();
            return;
        }
        await chime();
        await toggleRef.current(true);
    }, []);

    useEffect(() => {
        if (!wakeWord) {
            return;
        }
        let cancelled = false;
        let listener: WakeListener | null = null;
        startWakeListener({
            word: wakeWord,
            threshold: wakeThreshold,
            onWake: () => void onWake(),
            onStatus: (status, detail) => {
                if (!cancelled) {
                    setWakeStatus({ status, detail: detail ?? "" });
                }
            },
        }).then(
            (started) => {
                if (cancelled) {
                    started.stop();
                    return;
                }
                listener = started;
                wakeListener.current = started;
                if (busyRef.current) {
                    started.pause();
                }
            },
            (error) => {
                if (!cancelled) {
                    setWakeStatus({ status: "error", detail: errorOf(error) });
                }
            }
        );
        return () => {
            cancelled = true;
            listener?.stop();
            wakeListener.current = null;
            setWakeStatus(null);
        };
    }, [wakeWord, wakeThreshold, onWake]);

    // Not while a command is recorded, sent or spoken: the reply must not wake it.
    const voiceBusy = listening || busyElsewhere;
    useEffect(() => {
        busyRef.current = voiceBusy;
        if (voiceBusy) {
            wakeListener.current?.pause();
        } else {
            wakeListener.current?.resume();
        }
    }, [voiceBusy]);

    return { listening, byWordNow, toggleMic, wake, wakeStatus };
}
