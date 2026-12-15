/**
 * @file frontend/src/components/control-plane/DesktopKeys.tsx
 * @description Keys typed in the desktop app (M14, ADR-020; every key the
 * backend knows since F4).
 *
 * Keys are sent once to PUT /api/desktop/secrets, which keeps them where
 * they are safe: the OS keyring in the desktop app, the encrypted vault
 * with Docker (Z5, ADR-059). They are never read back: the list only says
 * whether each one is set.
 */
"use client";

import React, { useEffect, useState } from "react";

import styles from "@/components/control-plane/control.module.css";
import Button from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import { ApiError, getJson, putJson } from "@/lib/api/client";
import type { SecretStatus } from "@/lib/api/settings";
import { catalog, useLanguage } from "@/lib/i18n";
import { SECRET_TEXT } from "@/lib/nucleo/models";
import type { Schemas } from "@/lib/api/types";

const TEXT = catalog("DesktopKeys.TEXT", {
    en: {
        saved: "Saved safely: they cannot be seen again.",
        form: "Add keys",
        replace: "replace",
        save: "Save the keys",
        hint: "Once saved, a key is never shown again \u2014 not even to you. Keep your own copy somewhere safe first (password manager, an encrypted file on your disk).",
    },
    it: {
        saved: "Salvate al sicuro: non si rivedono più.",
        form: "Aggiungi chiavi",
        replace: "sostituisci",
        save: "Salva le chiavi",
        hint: "Una volta salvata, una chiave non si mostra pi\u00f9 \u2014 nemmeno a te. Tieni prima una tua copia al sicuro (password manager, un file cifrato sul disco).",
    },
});

/**
 * Whether keys can be typed here: the backend has a safe place for them
 * (the OS keyring in the desktop app, the encrypted vault with Docker).
 */
export function useKeyStore(): boolean {
    const [desktop, setDesktop] = useState(false);

    useEffect(() => {
        let active = true;
        getJson<Schemas["DesktopStatus"]>("/api/desktop")
            .then((status) => active && setDesktop(Boolean(status.keyring)))
            .catch(() => active && setDesktop(false));
        return () => {
            active = false;
        };
    }, []);

    return desktop;
}

export default function DesktopKeys({
    secrets,
    onSaved,
}: {
    secrets: SecretStatus[];
    onSaved: () => void;
}) {
    const lang = useLanguage();
    const t = TEXT[lang];
    const [values, setValues] = useState<Record<string, string>>({});
    const [message, setMessage] = useState<string | null>(null);
    const [busy, setBusy] = useState(false);

    const submit = async (event: React.FormEvent) => {
        event.preventDefault();
        const changes = Object.fromEntries(
            Object.entries(values)
                .map(([name, value]) => [name, value.trim()])
                .filter(([, value]) => value !== "")
        );
        if (Object.keys(changes).length === 0) {
            return;
        }
        setBusy(true);
        try {
            await putJson("/api/desktop/secrets", changes);
            setValues({});
            setMessage(t.saved);
            onSaved();
        } catch (err) {
            setMessage(err instanceof ApiError ? err.message : String(err));
        } finally {
            setBusy(false);
        }
    };

    return (
        <form onSubmit={submit} className={styles.filters} aria-label={t.form}>
            {secrets.map((secret) => (
                <Field key={secret.name}>
                    {SECRET_TEXT[lang][secret.name]?.label ?? secret.label}
                    <input
                        type="password"
                        autoComplete="off"
                        name={secret.name}
                        placeholder={secret.configured ? t.replace : ""}
                        value={values[secret.name] ?? ""}
                        onChange={(event) =>
                            setValues({ ...values, [secret.name]: event.target.value })
                        }
                    />
                </Field>
            ))}
            <p className={styles.help}>{t.hint}</p>
            <Button type="submit" disabled={busy} variant="go">
                {t.save}
            </Button>
            {message && (
                <p className={styles.muted} role="status">
                    {message}
                </p>
            )}
        </form>
    );
}
