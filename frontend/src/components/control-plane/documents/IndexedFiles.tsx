/**
 * @file frontend/src/components/control-plane/documents/IndexedFiles.tsx
 * @description The indexed files on the DOCUMENTI page: each with its size,
 * its pieces, whether it can be searched or why not, and when it was indexed.
 */
"use client";

import React from "react";

import styles from "@/components/control-plane/control.module.css";
import { TEXT } from "@/components/control-plane/documents/documentsText";
import { formatSize, type DocumentsView } from "@/lib/api/memory";
import { localeOf, useLanguage, type Lang } from "@/lib/i18n";

function date(value: string | null, lang: Lang): string {
    if (!value) {
        return "-";
    }
    const parsed = new Date(value.endsWith("Z") || value.includes("+") ? value : `${value}Z`);
    return Number.isNaN(parsed.getTime())
        ? value
        : parsed.toLocaleString(localeOf(lang), {
              day: "2-digit",
              month: "2-digit",
              hour: "2-digit",
              minute: "2-digit",
          });
}

export default function IndexedFiles({ view }: { view: DocumentsView }) {
    const lang = useLanguage();
    const t = TEXT[lang];
    return (
        <section className={styles.section} aria-label={t.indexed}>
            <h2 className={styles.h2}>
                {t.indexed} <span>{view.files.length}</span>
            </h2>
            {view.files.length ? (
                <div className={styles.tableWrap}>
                    <table className={styles.table}>
                        <thead>
                            <tr>
                                <th>{t.file}</th>
                                <th>{t.size}</th>
                                <th>{t.pieces}</th>
                                <th>{t.state}</th>
                                <th>{t.indexedAt}</th>
                            </tr>
                        </thead>
                        <tbody>
                            {view.files.map((entry) => (
                                <tr key={entry.path}>
                                    <td className={`${styles.mono} ${styles.task}`}>
                                        {entry.path}
                                    </td>
                                    <td className={styles.num}>{formatSize(entry.size)}</td>
                                    <td className={styles.num}>{entry.chunks}</td>
                                    <td className={styles.outcome}>
                                        {entry.error ? (
                                            <span className={styles.error}>{entry.error}</span>
                                        ) : (
                                            <span className={styles.badge} data-tone="ok">
                                                {t.searchable}
                                            </span>
                                        )}
                                    </td>
                                    <td className={styles.num}>{date(entry.indexed_at, lang)}</td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            ) : (
                <p className={styles.muted}>{t.noFiles}</p>
            )}
        </section>
    );
}
