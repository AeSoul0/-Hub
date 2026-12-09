/**
 * @file frontend/src/components/control-plane/system/AccessDevices.tsx
 * @description Enroll and revoke additional devices from the owner's Control Plane.
 */
"use client";

import { useEffect, useState } from "react";

import styles from "@/components/control-plane/control.module.css";
import Button from "@/components/ui/Button";
import Card from "@/components/ui/Card";
import { Field } from "@/components/ui/Field";
import { ApiError, fetchApi, getJson, postJson } from "@/lib/api/client";
import type { Schemas } from "@/lib/api/types";
import { catalog, useLanguage, useText } from "@/lib/i18n";

const TEXT = catalog("AccessDevices.TEXT", {
    en: {
        name: "Device name",
        placeholder: "My phone",
        add: "Add device",
        confirm: "This device will be able to act as the owner.",
        enroll: "Create device key",
        cancel: "Cancel",
        revoke: "Revoke access",
        newKey: "Copy this device key now. Enter it in the access key field on your other device.",
        ownerOnly: "Sign in with the owner's access key to manage devices.",
        neverUsed: "Never used",
        lastUsed: "Last used",
        empty: "No devices enrolled.",
        failed: "Unable to update devices.",
    },
    it: {
        name: "Nome del dispositivo",
        placeholder: "Il mio telefono",
        add: "Aggiungi dispositivo",
        confirm: "Questo dispositivo potrà agire come proprietario.",
        enroll: "Crea chiave del dispositivo",
        cancel: "Annulla",
        revoke: "Revoca accesso",
        newKey: "Copia ora questa chiave e inseriscila nel campo della chiave di accesso sull’altro dispositivo.",
        ownerOnly: "Accedi con la chiave del proprietario per gestire i dispositivi.",
        neverUsed: "Mai usato",
        lastUsed: "Ultimo utilizzo",
        empty: "Nessun dispositivo registrato.",
        failed: "Impossibile aggiornare i dispositivi.",
    },
});

export function AccessDevices() {
    const t = useText(TEXT);
    const language = useLanguage();
    const [devices, setDevices] = useState<Schemas["AccessDevice"][] | null>(null);
    const [ownerOnly, setOwnerOnly] = useState(false);
    const [name, setName] = useState("");
    const [confirming, setConfirming] = useState(false);
    const [issued, setIssued] = useState<string | null>(null);
    const [busy, setBusy] = useState(false);
    const [failed, setFailed] = useState(false);

    useEffect(() => {
        const abort = new AbortController();
        void getJson<Schemas["AccessDevice"][]>("/api/system/access-devices", {
            signal: abort.signal,
        })
            .then(setDevices)
            .catch((error: unknown) => {
                if (!abort.signal.aborted) {
                    if (error instanceof ApiError && error.status === 403) setOwnerOnly(true);
                    else setFailed(true);
                }
            });
        return () => abort.abort();
    }, []);

    const enroll = async () => {
        setBusy(true);
        setFailed(false);
        try {
            const result = await postJson<Schemas["EnrolledDevice"]>("/api/system/access-devices", {
                name,
                confirm: true,
            });
            setDevices((items) => [...(items ?? []), result.device]);
            setIssued(result.key);
            setConfirming(false);
            setName("");
        } catch {
            setFailed(true);
        } finally {
            setBusy(false);
        }
    };

    const revoke = async (id: string) => {
        setBusy(true);
        setFailed(false);
        try {
            const response = await fetchApi(
                `/api/system/access-devices/${encodeURIComponent(id)}`,
                {
                    method: "DELETE",
                }
            );
            if (!response.ok) throw new Error(t.failed);
            setDevices((items) => items?.filter((device) => device.id !== id) ?? []);
            setIssued(null);
        } catch {
            setFailed(true);
        } finally {
            setBusy(false);
        }
    };

    if (ownerOnly) return <p className={styles.muted}>{t.ownerOnly}</p>;

    return (
        <Card>
            {devices?.length === 0 && <p className={styles.muted}>{t.empty}</p>}
            {devices?.map((device) => (
                <div key={device.id} className={styles.row}>
                    <strong>{device.name}</strong>
                    <span className={styles.muted}>
                        {device.last_used_at
                            ? `${t.lastUsed} ${new Date(device.last_used_at).toLocaleString(language)}`
                            : t.neverUsed}
                    </span>
                    <Button disabled={busy} onClick={() => void revoke(device.id)}>
                        {t.revoke}
                    </Button>
                </div>
            ))}
            {devices && (
                <div className={styles.row}>
                    <Field>
                        {t.name}
                        <input
                            value={name}
                            maxLength={80}
                            placeholder={t.placeholder}
                            disabled={confirming || busy}
                            onChange={(event) => setName(event.target.value)}
                        />
                    </Field>
                    {confirming ? (
                        <>
                            <span>{t.confirm}</span>
                            <Button disabled={busy} onClick={() => void enroll()}>
                                {t.enroll}
                            </Button>
                            <Button disabled={busy} onClick={() => setConfirming(false)}>
                                {t.cancel}
                            </Button>
                        </>
                    ) : (
                        <Button disabled={!name.trim() || busy} onClick={() => setConfirming(true)}>
                            {t.add}
                        </Button>
                    )}
                </div>
            )}
            {issued && (
                <div role="status">
                    <p>{t.newKey}</p>
                    <pre className={styles.pre}>{issued}</pre>
                </div>
            )}
            {failed && <p role="alert">{t.failed}</p>}
        </Card>
    );
}
