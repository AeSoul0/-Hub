/**
 * @file frontend/src/components/control-plane/system/AccessKey.tsx
 * @description The access key of the SISTEMA page: where it comes from, and
 * its change, which closes every other session and shows the new key once.
 */
"use client";

import React, { useState } from "react";

import styles from "@/components/control-plane/control.module.css";
import { postJson } from "@/lib/api/client";
import { type SystemView } from "@/lib/api/system";
import { useText } from "@/lib/i18n";

import { TEXT, message } from "./systemText";

export function AccessKey({ view }: { view: SystemView }) {
    const t = useText(TEXT);
    const [confirming, setConfirming] = useState(false);
    const [rotated, setRotated] = useState<{ key: string; sessions_closed: number } | null>(null);
    const [error, setError] = useState<string | null>(null);

    const rotate = async () => {
        setConfirming(false);
        setError(null);
        try {
            setRotated(
                await postJson<{ key: string; sessions_closed: number }>(
                    "/api/system/access-key/rotate",
                    {
                        confirm: true,
                    }
                )
            );
        } catch (err) {
            setError(message(err));
        }
    };

    if (!view.access_key.can_rotate) {
        return (
            <div className={styles.card}>
                <p className={styles.muted}>
                    {t.keyFromEnv} (<span className={styles.mono}>AEHUB_SECRET_KEY</span>)
                    {t.keyFromEnvRest}
                </p>
            </div>
        );
    }

    return (
        <div className={styles.card}>
            <p className={styles.muted}>{t.keyHelp}</p>
            {rotated ? (
                <div className={`${styles.card} ${styles.amber}`} role="status">
                    <p>{t.newKey}</p>
                    <pre className={styles.pre} data-testid="new-key">
                        {rotated.key}
                    </pre>
                    <p className={styles.muted}>{t.sessionsClosed(rotated.sessions_closed)}</p>
                </div>
            ) : confirming ? (
                <div className={styles.row}>
                    <span className={styles.warn}>{t.confirmRotate}</span>
                    <button
                        type="button"
                        className={`${styles.btn} ${styles.danger}`}
                        onClick={() => void rotate()}
                    >
                        {t.confirm}
                    </button>
                    <button
                        type="button"
                        className={styles.linkBtn}
                        onClick={() => setConfirming(false)}
                    >
                        {t.cancel}
                    </button>
                </div>
            ) : (
                <div className={styles.row}>
                    <button
                        type="button"
                        className={styles.btn}
                        onClick={() => setConfirming(true)}
                    >
                        {t.rotate}
                    </button>
                </div>
            )}
            {error && <p className={styles.error}>{error}</p>}
        </div>
    );
}
