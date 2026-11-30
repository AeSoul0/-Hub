/**
 * @file frontend/src/components/ui/Badge.tsx
 * @description A small label with a dot (Z2); its tone colours it: "ok",
 * "warn", "bad" or "live", none for a neutral one.
 */
"use client";

import React from "react";

import { cx } from "./cx";
import styles from "./badge.module.css";

interface Props extends React.HTMLAttributes<HTMLSpanElement> {
    tone?: string;
}

export default function Badge({ tone, className, ...rest }: Props) {
    return <span className={cx(styles.badge, className)} data-tone={tone || undefined} {...rest} />;
}
