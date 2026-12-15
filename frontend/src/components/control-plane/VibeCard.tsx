/**
 * @file frontend/src/components/control-plane/VibeCard.tsx
 * @description The owner's Mistral plan through the Vibe program (ADR-101),
 * on SETTINGS: whether Vibe is installed and has a key to answer with, "Sign
 * in" (a terminal with `vibe --setup`, or the command to type), "Manage
 * usage".
 *
 * ÆHub never reads the Mistral key: the sign-in is Vibe's own (the
 * MISTRAL_API_KEY of this computer, or Vibe's own saved one). After "Sign
 * in" the card asks again every few seconds, for a while, so the page
 * changes by itself when the sign-in is done.
 */
"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";

import styles from "@/components/control-plane/control.module.css";
import Badge from "@/components/ui/Badge";
import Button from "@/components/ui/Button";
import Card from "@/components/ui/Card";
import { getJson, postJson } from "@/lib/api/client";
import type { Schemas } from "@/lib/api/types";
import { catalog, useLanguage } from "@/lib/i18n";

export type VibeStatus = Schemas["VibeStatus"];

const POLL_MS = 4000;
const POLL_TRIES = 45;

const TEXT = catalog("VibeCard.TEXT", {
    en: {
        title: "Mistral plan (Vibe)",
        help: "Use your Mistral plan for the models through Vibe, Mistral's own program: requests count toward your plan, not toward a bill. ÆHub never reads your key: you sign in inside Vibe, on this computer. Add vibe models to the roles below once signed in.",
        checking: "Checking Vibe…",
        missing: "Vibe is not installed on this computer.",
        install: "How to install it",
        installed: (version: string) =>
            `Vibe ${version} is installed, but has no Mistral key to answer with.`,
        connected: (version: string) => `Using Mistral plan · Vibe ${version}`,
        error: (code: string) => `Vibe did not answer (${code}).`,
        signIn: "Sign in",
        recheck: "Check again",
        opened: "A terminal opened with Vibe's sign-in: finish it there. This card updates by itself.",
        typeIt: "Type this in a terminal, finish the sign-in, then check again:",
        copy: "Copy",
        copied: "Copied",
        limitsHelp:
            "The plan's limits apply, shared with your other Mistral apps. Mistral gives apps no way to read what is left, so no window is shown here; the runs stop on the budget you set below.",
        manage: "Manage usage",
        failed: "Not done:",
    },
    it: {
        title: "Piano Mistral (Vibe)",
        help: "Usa il tuo piano Mistral per i modelli tramite Vibe, il programma di Mistral: le richieste contano sul piano, non su una fattura. ÆHub non legge mai la tua chiave: l'accesso lo fai dentro Vibe, su questo computer. Dopo l'accesso, aggiungi i modelli vibe ai ruoli qui sotto.",
        checking: "Controllo Vibe…",
        missing: "Vibe non è installato su questo computer.",
        install: "Come installarlo",
        installed: (version: string) =>
            `Vibe ${version} è installato, ma non ha una chiave Mistral per rispondere.`,
        connected: (version: string) => `Piano Mistral in uso · Vibe ${version}`,
        error: (code: string) => `Vibe non ha risposto (${code}).`,
        signIn: "Accedi",
        recheck: "Ricontrolla",
        opened: "Si è aperto un terminale con l'accesso di Vibe: completalo lì. Questa scheda si aggiorna da sola.",
        typeIt: "Scrivi questo in un terminale, completa l'accesso, poi ricontrolla:",
        copy: "Copia",
        copied: "Copiato",
        limitsHelp:
            "Valgono i limiti del piano, condivisi con le altre app Mistral. Mistral non dà alle app un modo di leggere quanto resta, quindi qui non c'è nessuna finestra; le run si fermano sul budget che imposti qui sotto.",
        manage: "Gestisci l'uso",
        failed: "Non fatto:",
    },
});

function errorText(error: unknown): string {
    return error instanceof Error ? error.message : String(error);
}

export default function VibeCard({ onChange }: { onChange?: () => void }) {
    const lang = useLanguage();
    const t = TEXT[lang];
    const [status, setStatus] = useState<VibeStatus | null>(null);
    const [note, setNote] = useState("");
    const [busy, setBusy] = useState(false);
    const [command, setCommand] = useState("");
    const [copied, setCopied] = useState(false);
    const [polls, setPolls] = useState(0);
    const wasPlan = useRef<boolean | null>(null);

    const load = useCallback(
        async (refresh: boolean) => {
            try {
                const next = refresh
                    ? await getJson<VibeStatus>("/api/models/vibe?refresh=true")
                    : await getJson<VibeStatus>("/api/models/vibe");
                // Signed in or out since the last look: the roles may offer it now.
                if (wasPlan.current !== null && wasPlan.current !== next.check.signed_in)
                    onChange?.();
                wasPlan.current = next.check.signed_in;
                setStatus(next);
                if (next.check.signed_in) {
                    // Signed in: the sign-in's instructions are done with.
                    setPolls(0);
                    setCommand("");
                    setNote("");
                }
            } catch (error) {
                setNote(`${TEXT[lang].failed} ${errorText(error)}`);
            }
        },
        [lang, onChange]
    );

    useEffect(() => {
        const first = setTimeout(() => void load(false), 0);
        return () => clearTimeout(first);
    }, [load]);

    // After "Sign in": ask again for a while, until Vibe has its key.
    useEffect(() => {
        if (polls <= 0) return;
        const next = setTimeout(() => {
            setPolls((left) => left - 1);
            void load(true);
        }, POLL_MS);
        return () => clearTimeout(next);
    }, [polls, load]);

    const signIn = async () => {
        setBusy(true);
        setNote("");
        try {
            const done = await postJson<Schemas["VibeLogin"]>("/api/models/vibe/login", {});
            setCommand(done.opened ? "" : done.command);
            setNote(done.opened ? t.opened : "");
            setPolls(POLL_TRIES);
        } catch (error) {
            setNote(`${t.failed} ${errorText(error)}`);
        } finally {
            setBusy(false);
        }
    };

    const recheck = async () => {
        setBusy(true);
        await load(true);
        setBusy(false);
    };

    const copy = async () => {
        try {
            await navigator.clipboard.writeText(command);
            setCopied(true);
        } catch {
            setCopied(false);
        }
    };

    const check = status?.check;
    const manage = status && (
        <a className={styles.link} href={status.usage_page} target="_blank" rel="noreferrer">
            {t.manage}
        </a>
    );
    const version = check?.version ?? "";

    return (
        <Card as="section" aria-label={t.title}>
            <h2 className={styles.h2}>{t.title}</h2>
            <p className={styles.help}>{t.help}</p>
            {!status && (
                <p className={styles.skeleton}>
                    <span className="visuallyHidden">{t.checking}</span>
                </p>
            )}
            {status && check && !check.installed && (
                <p className={styles.warn}>
                    {check.error ? t.error(check.error) : t.missing}{" "}
                    <a
                        className={styles.link}
                        href={status.install_page}
                        target="_blank"
                        rel="noreferrer"
                    >
                        {t.install}
                    </a>
                </p>
            )}
            {check?.installed && !check.signed_in && (
                <p className={styles.warn}>
                    {check.error ? t.error(check.error) : t.installed(version)}
                </p>
            )}
            {status && check?.signed_in && (
                <div className={styles.stack}>
                    <p className={styles.muted}>
                        <Badge tone="ok">{t.connected(version)}</Badge>
                    </p>
                    <p className={styles.help}>
                        {t.limitsHelp} {manage}
                    </p>
                </div>
            )}
            {command && (
                <div className={styles.stack}>
                    <span className={styles.help}>{t.typeIt}</span>
                    <div className={styles.row}>
                        <code className={styles.mono}>{command}</code>
                        <Button onClick={() => void copy()}>{copied ? t.copied : t.copy}</Button>
                    </div>
                </div>
            )}
            {status && (
                <div className={styles.row}>
                    {check?.installed && !check.signed_in && (
                        <Button variant="go" disabled={busy} onClick={() => void signIn()}>
                            {t.signIn}
                        </Button>
                    )}
                    <Button disabled={busy} onClick={() => void recheck()}>
                        {t.recheck}
                    </Button>
                </div>
            )}
            {note && (
                <p className={styles.help} role="status">
                    {note}
                </p>
            )}
        </Card>
    );
}
