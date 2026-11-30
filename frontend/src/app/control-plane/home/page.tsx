/**
 * @file frontend/src/app/control-plane/home/page.tsx
 * @description Home (F7, ADR-021, ADR-028): the devices, their commands and
 * the broker.
 *
 * Reads GET /api/home and the "home" group of GET /api/settings. The broker
 * address and user save through PUT /api/settings, the password goes to the
 * OS keyring (PUT /api/desktop/secrets) and is never shown again. A command
 * is the agent's own tool through the Tool Gateway. The devices of the file
 * AEHUB_HOME_DEVICES are read only; those declared here go to
 * PUT /api/home/devices as one whole list.
 */
"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";

import styles from "@/components/control-plane/control.module.css";
import DeviceForm from "@/components/control-plane/home/DeviceForm";
import { TEXT } from "@/components/control-plane/home/homeText";
import HomeDeviceCard from "@/components/control-plane/HomeDeviceCard";
import { getJson, postJson, putJson } from "@/lib/api/client";
import {
    ownDevices,
    withDevice,
    withoutDevice,
    type DeviceEntry,
    type HomeAction,
    type HomeDevice,
    type HomeView,
} from "@/lib/api/home";
import { useSettings } from "@/lib/api/settings";
import { useLanguage, type Lang } from "@/lib/i18n";
import { homeError } from "@/lib/nucleo/home";

function message(err: unknown, lang: Lang): string {
    return homeError(err instanceof Error ? err.message : String(err), lang);
}

export default function HomePage() {
    const lang = useLanguage();
    const t = TEXT[lang];
    const { view: settings, error: settingsError, save } = useSettings();
    const [home, setHome] = useState<HomeView | null>(null);
    const [loadError, setLoadError] = useState<string | null>(null);
    const [url, setUrl] = useState<string | null>(null);
    const [username, setUsername] = useState<string | null>(null);
    const [password, setPassword] = useState("");
    const [errors, setErrors] = useState<Record<string, string>>({});
    const [note, setNote] = useState<string | null>(null);
    const [check, setCheck] = useState<{ ok: boolean; text: string } | null>(null);
    const [busy, setBusy] = useState(false);
    const [problem, setProblem] = useState<{ id: string; text: string } | null>(null);
    const [editing, setEditing] = useState<DeviceEntry | null>(null);
    const [formError, setFormError] = useState<string | null>(null);
    const [formKey, setFormKey] = useState(0);

    const refresh = useCallback(async () => {
        try {
            setHome(await getJson<HomeView>("/api/home"));
            setLoadError(null);
        } catch (err) {
            setLoadError(message(err, lang));
        }
    }, [lang]);

    useEffect(() => {
        const first = setTimeout(refresh, 0);
        return () => clearTimeout(first);
    }, [refresh]);

    const saved = useMemo(() => {
        const value = (name: string) =>
            settings?.settings.find((field) => field.name === name)?.value ?? "";
        return { url: value("AEHUB_MQTT_URL"), username: value("AEHUB_MQTT_USERNAME") };
    }, [settings]);

    const urlValue = url ?? saved.url;
    const usernameValue = username ?? saved.username;
    const dirty = urlValue.trim() !== saved.url || usernameValue.trim() !== saved.username;

    const saveBroker = async (event: React.FormEvent) => {
        event.preventDefault();
        setBusy(true);
        const outcome = await save({
            AEHUB_MQTT_URL: urlValue.trim(),
            AEHUB_MQTT_USERNAME: usernameValue.trim(),
        });
        setBusy(false);
        setErrors(outcome.errors);
        setCheck(null);
        setNote(outcome.ok ? t.saved : homeError(outcome.message ?? t.notSaved, lang));
        if (outcome.ok) {
            setUrl(null);
            setUsername(null);
            await refresh();
        }
    };

    const savePassword = async () => {
        if (!password) {
            return;
        }
        setBusy(true);
        try {
            await putJson("/api/desktop/secrets", { AEHUB_MQTT_PASSWORD: password });
            setPassword("");
            setCheck(null);
            setNote(t.passwordSaved);
            await refresh();
        } catch (err) {
            setNote(message(err, lang));
        } finally {
            setBusy(false);
        }
    };

    const checkBroker = async () => {
        setBusy(true);
        setCheck(null);
        try {
            const result = await postJson<{ ok: boolean; error: string | null }>(
                "/api/home/broker/check",
                {}
            );
            setCheck({
                ok: result.ok,
                text: result.ok ? t.brokerOk : homeError(result.error ?? t.brokerDown, lang),
            });
        } catch (err) {
            setCheck({ ok: false, text: message(err, lang) });
        } finally {
            setBusy(false);
        }
    };

    const runOnDevice = async (device: HomeDevice, path: string, body: unknown) => {
        setBusy(true);
        setProblem(null);
        try {
            const result = await postJson<{ device: HomeDevice }>(path, body);
            setHome((current) =>
                current
                    ? {
                          ...current,
                          devices: current.devices.map((item) =>
                              item.id === device.id ? result.device : item
                          ),
                      }
                    : current
            );
        } catch (err) {
            setProblem({ id: device.id, text: message(err, lang) });
        } finally {
            setBusy(false);
        }
    };

    const command = (
        device: HomeDevice,
        action: HomeAction,
        options: { brightness?: number; confirm?: boolean } = {}
    ) => runOnDevice(device, `/api/home/devices/${device.id}/command`, { action, ...options });

    const read = (device: HomeDevice) =>
        runOnDevice(device, `/api/home/devices/${device.id}/state`, {});

    const saveList = async (entries: DeviceEntry[]): Promise<boolean> => {
        setBusy(true);
        setFormError(null);
        try {
            setHome(await putJson<HomeView>("/api/home/devices", { devices: entries }));
            return true;
        } catch (err) {
            setFormError(message(err, lang));
            return false;
        } finally {
            setBusy(false);
        }
    };

    const resetForm = () => {
        setEditing(null);
        setFormError(null);
        setFormKey((key) => key + 1);
    };

    const saveDevice = async (entry: DeviceEntry) => {
        if (home && (await saveList(withDevice(ownDevices(home.devices), entry)))) {
            resetForm();
        }
    };

    const removeDevice = async (device: HomeDevice) => {
        if (home) {
            await saveList(withoutDevice(ownDevices(home.devices), device.id));
        }
    };

    if (loadError || settingsError) {
        return (
            <main className={styles.page}>
                <p className={styles.error}>
                    {t.unavailable} {loadError ?? settingsError}
                </p>
            </main>
        );
    }

    if (!home || !settings) {
        return (
            <main className={styles.page}>
                <p className={styles.muted}>{t.loading}</p>
            </main>
        );
    }

    const offline = home.broker.error !== null;
    const deviceError = home.errors.file ?? home.errors.all ?? home.errors.app;
    const fieldError = (name: string) =>
        errors[name] ? (
            <span className={styles.error} role="alert">
                {errors[name]}
            </span>
        ) : null;

    return (
        <main className={styles.page}>
            <div className={styles.head}>
                <h1 className={styles.title}>{t.title}</h1>
                <span className={styles.badge} data-tone={offline ? "warn" : "ok"}>
                    {offline ? t.brokerMissing : t.brokerSet}
                </span>
                <span className={styles.badge}>{t.devices(home.devices.length)}</span>
            </div>

            {deviceError && (
                <p className={styles.error} role="alert">
                    {t.stopped} {homeError(deviceError, lang)}
                </p>
            )}

            <section className={styles.card}>
                <h2 className={styles.h2}>{t.devicesTitle}</h2>
                {home.devices.length ? (
                    <ul className={styles.devices}>
                        {home.devices.map((device) => (
                            <React.Fragment key={device.id}>
                                <HomeDeviceCard
                                    device={device}
                                    busy={busy}
                                    tools={home.tools}
                                    offline={offline}
                                    onCommand={command}
                                    onRead={read}
                                    onEdit={({ id, name, type, topic, format }) => {
                                        setEditing({ id, name, type, topic, format });
                                        setFormError(null);
                                        setFormKey((key) => key + 1);
                                    }}
                                    onRemove={removeDevice}
                                />
                                {problem?.id === device.id && (
                                    <li className={styles.error} role="alert">
                                        {device.name}: {problem.text}
                                    </li>
                                )}
                            </React.Fragment>
                        ))}
                    </ul>
                ) : (
                    <p className={styles.muted}>{t.noDevices}</p>
                )}
                {offline && home.devices.length > 0 && <p className={styles.warn}>{t.noBroker}</p>}
                {home.file && (
                    <p className={styles.help}>
                        {t.file} <code className={styles.mono}>{home.file}</code>
                    </p>
                )}
            </section>

            <section className={styles.card}>
                <h2 className={styles.h2}>{editing ? t.edit(editing.name) : t.addDevice}</h2>
                <DeviceForm
                    key={formKey}
                    editing={editing}
                    busy={busy}
                    error={formError}
                    onSave={saveDevice}
                    onCancel={resetForm}
                />
            </section>

            <section className={styles.card}>
                <h2 className={styles.h2}>{t.broker}</h2>
                <form onSubmit={saveBroker} className={styles.stack} aria-label={t.broker}>
                    <div className={styles.filters}>
                        <label className={`${styles.field} ${styles.grow}`}>
                            {t.address}
                            <input
                                value={urlValue}
                                placeholder="mqtt://192.168.1.10:1883"
                                spellCheck={false}
                                onChange={(event) => {
                                    setUrl(event.target.value);
                                    setNote(null);
                                }}
                            />
                        </label>
                        <label className={styles.field}>
                            {t.user}
                            <input
                                value={usernameValue}
                                autoComplete="off"
                                spellCheck={false}
                                onChange={(event) => {
                                    setUsername(event.target.value);
                                    setNote(null);
                                }}
                            />
                        </label>
                    </div>
                    {fieldError("AEHUB_MQTT_URL")}
                    {fieldError("AEHUB_MQTT_USERNAME")}
                    <div className={styles.row}>
                        <button
                            type="submit"
                            className={`${styles.btn} ${styles.go}`}
                            disabled={busy || !dirty}
                        >
                            {t.save}
                        </button>
                        <button
                            type="button"
                            className={styles.btn}
                            disabled={busy || dirty || offline}
                            onClick={checkBroker}
                        >
                            {t.test}
                        </button>
                        {note && (
                            <span className={styles.muted} role="status">
                                {note}
                            </span>
                        )}
                        {check && (
                            <span className={check.ok ? styles.muted : styles.error} role="status">
                                {check.text}
                            </span>
                        )}
                    </div>
                </form>

                <div className={styles.row}>
                    <span
                        className={styles.badge}
                        data-tone={home.broker.password_set ? "ok" : undefined}
                    >
                        {home.broker.password_set ? t.passwordSet : t.noPassword}
                    </span>
                    {home.desktop ? (
                        <>
                            <label className={styles.field}>
                                {t.password}
                                <input
                                    type="password"
                                    autoComplete="off"
                                    value={password}
                                    onChange={(event) => setPassword(event.target.value)}
                                />
                            </label>
                            <button
                                type="button"
                                className={styles.btn}
                                onClick={savePassword}
                                disabled={busy || !password}
                            >
                                {t.savePassword}
                            </button>
                        </>
                    ) : (
                        <span className={styles.muted}>
                            {t.setWith}{" "}
                            <code className={styles.mono}>python scripts/aehub.py setup</code>
                            {t.setWithRest}
                        </span>
                    )}
                </div>
                <p className={styles.help}>{t.passwordHelp}</p>
            </section>
        </main>
    );
}
