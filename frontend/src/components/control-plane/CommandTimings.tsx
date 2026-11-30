/**
 * @file frontend/src/components/control-plane/CommandTimings.tsx
 * @description How long the commands take, by class (Z1, ADR-048): for
 * instant commands, simple answers, answers with tools and agentic tasks,
 * the median and the 95th percentile of the whole command and of the first
 * thing shown, against the time each class promises. From
 * GET /api/system/timings, kept in memory since the backend started.
 */
"use client";

import React, { useCallback, useEffect, useState } from "react";

import styles from "@/components/control-plane/control.module.css";
import { getJson } from "@/lib/api/client";
import { catalog, useText } from "@/lib/i18n";

export type RequestClass = "instant" | "simple" | "tools" | "agentic";

export interface ClassTimings {
    count: number;
    failed: number;
    total_median: number | null;
    total_p95: number | null;
    visible_median: number | null;
    visible_p95: number | null;
    word_median: number | null;
    phases_median: { model: number | null; critic: number | null; tools: number | null };
    target: { visible: number | null; total: number | null };
    within: boolean | null;
}

export interface TimingsView {
    classes: Record<RequestClass, ClassTimings>;
    commands: number;
    kept: number;
}

const ORDER: RequestClass[] = ["instant", "simple", "tools", "agentic"];

const TEXT = catalog({
    en: {
        help: "Since the backend started, the last {kept} commands at most: the median and, after the slash, the time 95 commands in 100 stay under.",
        none: "No command yet since the backend started.",
        refresh: "Refresh",
        caption: "Response times by kind of request",
        kind: "Request",
        count: "Commands",
        visible: "First sign",
        total: "Whole command",
        phases: "Model · Critic · tools",
        promise: "Promise",
        state: "State",
        classes: {
            instant: "Instant (no model)",
            simple: "Simple answer",
            tools: "With tools",
            agentic: "Agentic (plan)",
        },
        within: "kept",
        outside: "over",
        noData: "no data",
        failed: "{n} failed",
        visibleWithin: "sign within {s}",
        totalWithin: "done within {s}",
        dash: "—",
    },
    it: {
        help: "Da quando il backend è partito, al massimo gli ultimi {kept} comandi: la mediana e, dopo la barra, il tempo sotto cui stanno 95 comandi su 100.",
        none: "Ancora nessun comando da quando il backend è partito.",
        refresh: "Aggiorna",
        caption: "Tempi delle risposte per tipo di richiesta",
        kind: "Richiesta",
        count: "Comandi",
        visible: "Primo segno",
        total: "Comando intero",
        phases: "Modello · Critic · strumenti",
        promise: "Promessa",
        state: "Stato",
        classes: {
            instant: "Istantanea (senza modello)",
            simple: "Risposta semplice",
            tools: "Con strumenti",
            agentic: "Agentica (piano)",
        },
        within: "rispettata",
        outside: "superata",
        noData: "nessun dato",
        failed: "{n} falliti",
        visibleWithin: "segno entro {s}",
        totalWithin: "fine entro {s}",
        dash: "—",
    },
});

/** Seconds as people read them: 0.3 s, 4.2 s, 1 min 20 s. */
export function seconds(value: number | null, dash: string): string {
    if (value === null) {
        return dash;
    }
    if (value < 60) {
        return `${value < 10 ? value.toFixed(1) : Math.round(value)} s`;
    }
    const minutes = Math.floor(value / 60);
    const rest = Math.round(value % 60);
    return rest ? `${minutes} min ${rest} s` : `${minutes} min`;
}

export default function CommandTimings() {
    const t = useText(TEXT);
    const [view, setView] = useState<TimingsView | null>(null);
    const [error, setError] = useState<string | null>(null);

    const load = useCallback(async () => {
        try {
            setView(await getJson<TimingsView>("/api/system/timings"));
            setError(null);
        } catch (err) {
            setError(err instanceof Error ? err.message : String(err));
        }
    }, []);

    useEffect(() => {
        const first = setTimeout(() => void load(), 0);
        return () => clearTimeout(first);
    }, [load]);

    const pair = (median: number | null, p95: number | null) =>
        median === null ? t.dash : `${seconds(median, t.dash)} / ${seconds(p95, t.dash)}`;

    return (
        <div className={styles.card}>
            <div className={styles.row}>
                <p className={styles.muted}>
                    {t.help.replace("{kept}", String(view?.kept ?? 500))}
                </p>
                <button type="button" className={styles.linkBtn} onClick={() => void load()}>
                    {t.refresh}
                </button>
            </div>
            {error && <p className={styles.error}>{error}</p>}
            {view?.classes && view.commands === 0 && <p className={styles.muted}>{t.none}</p>}
            {view?.classes && (
                <div className={styles.tableWrap}>
                    <table className={styles.table}>
                        <caption className={styles.muted}>{t.caption}</caption>
                        <thead>
                            <tr>
                                <th scope="col">{t.kind}</th>
                                <th scope="col">{t.count}</th>
                                <th scope="col">{t.visible}</th>
                                <th scope="col">{t.total}</th>
                                <th scope="col">{t.phases}</th>
                                <th scope="col">{t.promise}</th>
                                <th scope="col">{t.state}</th>
                            </tr>
                        </thead>
                        <tbody>
                            {ORDER.map((name) => {
                                const row = view.classes[name];
                                const promise = [
                                    row.target.visible === null
                                        ? null
                                        : t.visibleWithin.replace(
                                              "{s}",
                                              seconds(row.target.visible, t.dash)
                                          ),
                                    row.target.total === null
                                        ? null
                                        : t.totalWithin.replace(
                                              "{s}",
                                              seconds(row.target.total, t.dash)
                                          ),
                                ]
                                    .filter(Boolean)
                                    .join(", ");
                                const tone =
                                    row.within === null ? undefined : row.within ? "ok" : "warn";
                                return (
                                    <tr key={name}>
                                        <th scope="row">{t.classes[name]}</th>
                                        <td className={styles.mono}>
                                            {row.count}
                                            {row.failed > 0 && (
                                                <span className={styles.muted}>
                                                    {" "}
                                                    ({t.failed.replace("{n}", String(row.failed))})
                                                </span>
                                            )}
                                        </td>
                                        <td className={styles.mono}>
                                            {pair(row.visible_median, row.visible_p95)}
                                        </td>
                                        <td className={styles.mono}>
                                            {pair(row.total_median, row.total_p95)}
                                        </td>
                                        <td className={styles.mono}>
                                            {[
                                                row.phases_median.model,
                                                row.phases_median.critic,
                                                row.phases_median.tools,
                                            ]
                                                .map((value) => seconds(value, t.dash))
                                                .join(" · ")}
                                        </td>
                                        <td>{promise}</td>
                                        <td>
                                            <span className={styles.badge} data-tone={tone}>
                                                {row.within === null
                                                    ? t.noData
                                                    : row.within
                                                      ? t.within
                                                      : t.outside}
                                            </span>
                                        </td>
                                    </tr>
                                );
                            })}
                        </tbody>
                    </table>
                </div>
            )}
        </div>
    );
}
