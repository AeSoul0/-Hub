/**
 * @file frontend/src/components/ui/Dialog.tsx
 * @description A modal question over the page (Z2): a dimmed backdrop and,
 * in the middle, a card with role="dialog".
 */
"use client";

import React from "react";

import Card from "./Card";
import { cx } from "./cx";
import styles from "./dialog.module.css";

export default function Dialog({ className, ...rest }: React.HTMLAttributes<HTMLElement>) {
    return (
        <div className={styles.backdrop}>
            <Card
                role="dialog"
                aria-modal="true"
                className={cx(styles.dialog, className)}
                {...rest}
            />
        </div>
    );
}
