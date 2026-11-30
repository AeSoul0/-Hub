/**
 * @file frontend/src/components/ui/LoadState.tsx
 * @description The same three states on every page that reads from the
 * backend (Z2): Loading while the answer is on its way, Empty when there is
 * nothing to show, LoadError when the read failed, with «Riprova».
 */
"use client";

import React from "react";

import { useText } from "@/lib/i18n";

import Button from "./Button";
import { cx } from "./cx";
import styles from "./state.module.css";
import { TEXT } from "./uiText";

/** Announced politely to a screen reader; the default text says «Caricamento…». */
export function Loading({
    children,
    className,
}: {
    children?: React.ReactNode;
    className?: string;
}) {
    const t = useText(TEXT);
    return (
        <p className={cx(styles.note, className)} role="status" aria-live="polite">
            {children ?? t.loading}
        </p>
    );
}

/** Nothing to show: the page says so, in its own words when it has them. */
export function Empty({ children, className }: { children?: React.ReactNode; className?: string }) {
    const t = useText(TEXT);
    return <p className={cx(styles.note, className)}>{children ?? t.empty}</p>;
}

/**
 * The read failed: what the page could not show (`children`), the reason
 * (`error`), and «Riprova» when the page can read again.
 */
export function LoadError({
    error,
    onRetry,
    children,
    className,
}: {
    error: string;
    onRetry?: () => void;
    children?: React.ReactNode;
    className?: string;
}) {
    const t = useText(TEXT);
    return (
        <div className={cx(styles.failed, className)} role="alert">
            <p>
                {children}
                {children ? " " : ""}
                {error}
            </p>
            {onRetry && <Button onClick={onRetry}>{t.retry}</Button>}
        </div>
    );
}
