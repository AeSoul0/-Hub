/**
 * @file frontend/src/components/control-plane/system/Backup.tsx
 * @description The encrypted backup of SISTEMA (Z5, ADR-060): one file with
 * every datum of ÆHub, encrypted with a passphrase the owner chooses, and
 * its restore, which replaces everything and asks to sign in again.
 */
"use client";

import React, { useState } from "react";

import styles from "@/components/control-plane/control.module.css";
import Button from "@/components/ui/Button";
import Card from "@/components/ui/Card";
import { Field } from "@/components/ui/Field";
import { postForm, postJsonForFile } from "@/lib/api/client";
import type { Schemas } from "@/lib/api/types";
import { catalog, useText } from "@/lib/i18n";

import { message } from "./systemText";

/** As the backend wants it (app/system/backup.py, MIN_PASSPHRASE). */
export const MIN_PASSPHRASE = 12;

const TEXT = catalog("Backup.TEXT", {
    en: {
        makeTitle: "Make a backup",
        makeHelp:
            "One file with all of ÆHub's data, encrypted with a passphrase you choose. Without it nobody can read the file, not even you: write it down somewhere safe.",
        passphrase: "Passphrase",
        repeat: "Repeat the passphrase",
        tooShort: `At least ${MIN_PASSPHRASE} characters: a short sentence is easy to remember and hard to guess.`,
        differ: "The two passphrases differ.",
        download: "Download the backup",
        working: "Encrypting…",
        saved: (name: string) =>
            `Saved: ${name}. Keep it with the passphrase in two different places.`,
        restoreTitle: "Restore a backup",
        restoreHelp:
            "Every datum of ÆHub is replaced by the backup's, and every session is closed: you sign in again with the access key.",
        file: "Backup file",
        understood: "I understand: the current data are replaced",
        restore: "Restore",
        restoring: "Restoring…",
        restored: (rows: number) => `Restored: ${rows} rows. Sign in again with the access key.`,
    },
    it: {
        makeTitle: "Fai un backup",
        makeHelp:
            "Un file con tutti i dati di ÆHub, cifrato con una passphrase che scegli tu. Senza la passphrase nessuno può leggerlo, nemmeno tu: scrivila in un posto sicuro.",
        passphrase: "Passphrase",
        repeat: "Ripeti la passphrase",
        tooShort: `Almeno ${MIN_PASSPHRASE} caratteri: una frase breve è facile da ricordare e difficile da indovinare.`,
        differ: "Le due passphrase sono diverse.",
        download: "Scarica il backup",
        working: "Cifro…",
        saved: (name: string) =>
            `Salvato: ${name}. Tienilo, con la passphrase, in due posti diversi.`,
        restoreTitle: "Ripristina un backup",
        restoreHelp:
            "Tutti i dati di ÆHub vengono sostituiti da quelli del backup e tutte le sessioni chiuse: poi entri di nuovo con la chiave di accesso.",
        file: "File del backup",
        understood: "Ho capito: i dati attuali vengono sostituiti",
        restore: "Ripristina",
        restoring: "Ripristino…",
        restored: (rows: number) =>
            `Ripristinato: ${rows} righe. Entra di nuovo con la chiave di accesso.`,
    },
});

function MakeBackup() {
    const t = useText(TEXT);
    const [passphrase, setPassphrase] = useState("");
    const [repeat, setRepeat] = useState("");
    const [busy, setBusy] = useState(false);
    const [note, setNote] = useState<string | null>(null);

    const short = passphrase.length > 0 && passphrase.length < MIN_PASSPHRASE;
    const differ = repeat.length > 0 && repeat !== passphrase;
    const ready = passphrase.length >= MIN_PASSPHRASE && repeat === passphrase;

    const download = async (event: React.FormEvent) => {
        event.preventDefault();
        setBusy(true);
        setNote(null);
        try {
            const { blob, name } = await postJsonForFile(
                "/api/system/backup",
                { passphrase },
                "aehub-backup.aehub"
            );
            const url = URL.createObjectURL(blob);
            const link = document.createElement("a");
            link.href = url;
            link.download = name;
            link.click();
            URL.revokeObjectURL(url);
            setPassphrase("");
            setRepeat("");
            setNote(t.saved(name));
        } catch (err) {
            setNote(message(err));
        } finally {
            setBusy(false);
        }
    };

    return (
        <Card>
            <form onSubmit={download} aria-label={t.makeTitle} className={styles.filters}>
                <p className={styles.muted}>{t.makeHelp}</p>
                <Field>
                    {t.passphrase}
                    <input
                        type="password"
                        autoComplete="new-password"
                        value={passphrase}
                        onChange={(event) => setPassphrase(event.target.value)}
                    />
                </Field>
                <Field>
                    {t.repeat}
                    <input
                        type="password"
                        autoComplete="new-password"
                        value={repeat}
                        onChange={(event) => setRepeat(event.target.value)}
                    />
                </Field>
                {short && <p className={styles.warn}>{t.tooShort}</p>}
                {differ && <p className={styles.warn}>{t.differ}</p>}
                <Button type="submit" variant="go" disabled={!ready || busy}>
                    {busy ? t.working : t.download}
                </Button>
                {note && (
                    <p className={styles.muted} role="status">
                        {note}
                    </p>
                )}
            </form>
        </Card>
    );
}

function RestoreBackup() {
    const t = useText(TEXT);
    const [file, setFile] = useState<File | null>(null);
    const [passphrase, setPassphrase] = useState("");
    const [understood, setUnderstood] = useState(false);
    const [busy, setBusy] = useState(false);
    const [note, setNote] = useState<string | null>(null);

    const restore = async (event: React.FormEvent) => {
        event.preventDefault();
        if (!file) {
            return;
        }
        setBusy(true);
        setNote(null);
        const form = new FormData();
        form.append("file", file);
        form.append("passphrase", passphrase);
        form.append("confirm", "true");
        try {
            const restored = await postForm<Schemas["BackupRestored"]>(
                "/api/system/backup/restore",
                form
            );
            setPassphrase("");
            setNote(t.restored(restored.rows));
        } catch (err) {
            setNote(message(err));
        } finally {
            setBusy(false);
        }
    };

    return (
        <Card>
            <form onSubmit={restore} aria-label={t.restoreTitle} className={styles.filters}>
                <p className={styles.muted}>{t.restoreHelp}</p>
                <Field>
                    {t.file}
                    <input
                        type="file"
                        accept=".aehub"
                        onChange={(event) => setFile(event.target.files?.[0] ?? null)}
                    />
                </Field>
                <Field>
                    {t.passphrase}
                    <input
                        type="password"
                        autoComplete="off"
                        value={passphrase}
                        onChange={(event) => setPassphrase(event.target.value)}
                    />
                </Field>
                <label className={styles.muted}>
                    <input
                        type="checkbox"
                        checked={understood}
                        onChange={(event) => setUnderstood(event.target.checked)}
                    />{" "}
                    {t.understood}
                </label>
                <Button
                    type="submit"
                    variant="danger"
                    disabled={!file || !passphrase || !understood || busy}
                >
                    {busy ? t.restoring : t.restore}
                </Button>
                {note && (
                    <p className={styles.muted} role="status">
                        {note}
                    </p>
                )}
            </form>
        </Card>
    );
}

export function Backup() {
    return (
        <>
            <MakeBackup />
            <RestoreBackup />
        </>
    );
}
