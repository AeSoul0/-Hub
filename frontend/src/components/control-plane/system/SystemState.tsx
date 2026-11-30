/**
 * @file frontend/src/components/control-plane/system/SystemState.tsx
 * @description The state of ÆHub on the SISTEMA page: the application, the
 * database and the event bus; the memory of its processes and local models;
 * the startup parameters, read only; the API's own pages.
 */
"use client";

import React from "react";

import styles from "@/components/control-plane/control.module.css";
import { API_BASE_URL } from "@/lib/api/client";
import {
    apiPages,
    bytesText,
    MEMORY_LABELS,
    MEMORY_ORDER,
    PARAMETER_LABELS,
    schemaText,
    SOURCE_LABELS,
    uptimeText,
    voiceText,
    type SystemView,
} from "@/lib/api/system";
import { useLanguage } from "@/lib/i18n";

import { Health } from "./parts";
import { TEXT } from "./systemText";

export function StatusCards({ view }: { view: SystemView }) {
    const lang = useLanguage();
    const t = TEXT[lang];
    const { app, database, event_bus: bus } = view;
    return (
        <div className={styles.grid}>
            <article className={styles.card} aria-label={t.application}>
                <div className={styles.row}>
                    <b>ÆHub</b>
                    <span className={styles.badge}>{app.desktop ? t.desktopApp : t.server}</span>
                </div>
                <dl className={styles.facts}>
                    <dt>{t.version}</dt>
                    <dd className={styles.mono}>{app.version ?? t.notGiven}</dd>
                    <dt>{t.upFor}</dt>
                    <dd>{uptimeText(app.uptime_seconds, lang)}</dd>
                    <dt>Python</dt>
                    <dd className={styles.mono}>{app.python}</dd>
                </dl>
            </article>
            <article className={styles.card} aria-label="Database">
                <div className={styles.row}>
                    <b>Database</b>
                    <Health ok={database.ok} label={database.ok ? t.reachable : t.notAnswering} />
                </div>
                <dl className={styles.facts}>
                    <dt>{t.type}</dt>
                    <dd className={styles.mono}>{database.dialect}</dd>
                    <dt>{t.response}</dt>
                    <dd className={styles.mono}>
                        {database.latency_ms != null ? `${database.latency_ms} ms` : "-"}
                    </dd>
                    <dt>{t.schema}</dt>
                    <dd className={styles.mono}>
                        {schemaText(database.revision, database.head, lang)}
                    </dd>
                </dl>
                {database.error && <p className={styles.error}>{database.error}</p>}
            </article>
            <article className={styles.card} aria-label={t.eventBus}>
                <div className={styles.row}>
                    <b>{t.eventBus}</b>
                    <Health ok={bus.ok} label={bus.ok ? t.busOn : t.notAnswering} />
                </div>
                <p className={styles.muted}>{bus.kind === "memory" ? t.busMemory : t.busRedis}</p>
                {bus.error && <p className={styles.error}>{bus.error}</p>}
            </article>
        </div>
    );
}

export function Memory({ view }: { view: SystemView }) {
    const lang = useLanguage();
    const t = TEXT[lang];
    const { memory } = view;
    return (
        <div className={styles.card}>
            <div className={styles.tableWrap}>
                <table className={styles.table} aria-label={t.processMemory}>
                    <thead>
                        <tr>
                            <th>{t.process}</th>
                            <th className={styles.num}>{t.processes}</th>
                            <th className={styles.num}>RAM</th>
                        </tr>
                    </thead>
                    <tbody>
                        {MEMORY_ORDER.filter(
                            (kind) => kind === "backend" || memory.groups[kind]?.processes > 0
                        ).map((kind) => (
                            <tr key={kind}>
                                <td>{MEMORY_LABELS[lang][kind]}</td>
                                <td className={styles.num}>{memory.groups[kind].processes}</td>
                                <td className={styles.num}>
                                    {bytesText(memory.groups[kind].bytes, lang)}
                                </td>
                            </tr>
                        ))}
                        <tr>
                            <td>
                                <b>{t.total}</b>
                            </td>
                            <td />
                            <td className={styles.num}>
                                <b>{bytesText(memory.total_bytes, lang)}</b>
                            </td>
                        </tr>
                    </tbody>
                </table>
            </div>
            <p className={styles.muted}>
                {t.free(
                    bytesText(memory.machine.available_bytes, lang),
                    bytesText(memory.machine.total_bytes, lang)
                )}
            </p>
            <p className={styles.muted}>
                {memory.voice.length === 0
                    ? t.noVoice
                    : t.inMemory(
                          memory.voice.map((voice) => voiceText(voice, lang)).join("; ")
                      )}{" "}
                {t.voiceIdle}
            </p>
        </div>
    );
}

export function Startup({ view }: { view: SystemView }) {
    const lang = useLanguage();
    const t = TEXT[lang];
    return (
        <div className={styles.card}>
            <p className={styles.muted}>{t.startupHelp}</p>
            <div className={styles.tableWrap}>
                <table className={styles.table} aria-label={t.startupParameters}>
                    <thead>
                        <tr>
                            <th>{t.parameter}</th>
                            <th>{t.value}</th>
                            <th>{t.origin}</th>
                        </tr>
                    </thead>
                    <tbody>
                        {view.startup.map((item) => (
                            <tr key={item.name}>
                                <td>
                                    {PARAMETER_LABELS[lang][item.name] ?? item.name}
                                    <span className={`${styles.sub} ${styles.mono}`}>
                                        {item.name}
                                    </span>
                                </td>
                                <td className={styles.mono}>
                                    {item.value ?? <span className={styles.faint}>-</span>}
                                </td>
                                <td>{SOURCE_LABELS[lang][item.source]}</td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>
        </div>
    );
}

export function ApiPages() {
    const lang = useLanguage();
    const t = TEXT[lang];
    return (
        <div className={styles.card}>
            <p className={styles.muted}>{t.apiHelp}</p>
            <ul className={styles.lines} aria-label={t.apiPages}>
                {apiPages(lang).map((page) => (
                    <li key={page.path}>
                        <a
                            className={styles.link}
                            href={new URL(page.path, API_BASE_URL).toString()}
                            target="_blank"
                            rel="noreferrer"
                        >
                            {page.label}
                        </a>{" "}
                        <span className={styles.mono}>{page.path}</span>{" "}
                        <span className={styles.faint}>· {page.help}</span>
                    </li>
                ))}
            </ul>
        </div>
    );
}
