/**
 * @file frontend/src/components/control-plane/system/parts.tsx
 * @description The pieces the sections of the SISTEMA page share: a section
 * with its heading, and a health badge.
 */
"use client";

import React from "react";

import styles from "@/components/control-plane/control.module.css";

export function Health({ ok, label }: { ok: boolean; label: string }) {
    return (
        <span className={styles.badge} data-tone={ok ? "ok" : "bad"}>
            {label}
        </span>
    );
}

export function Section({
    id,
    title,
    children,
}: {
    id: string;
    title: string;
    children: React.ReactNode;
}) {
    return (
        <section className={styles.section} aria-labelledby={id}>
            <h2 id={id} className={styles.h2}>
                {title}
            </h2>
            {children}
        </section>
    );
}
