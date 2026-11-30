/**
 * @file frontend/src/components/ui/Button.tsx
 * @description The button of ÆHub (Z2): squircle, in the code font. A
 * variant says what it does: "go" saves or confirms (amber), "danger"
 * stops or removes, "ok" approves, "link" is a quiet text button. It is a
 * plain button (type="button") unless told otherwise.
 */
"use client";

import React from "react";

import { cx } from "./cx";
import styles from "./button.module.css";

export type ButtonVariant = "plain" | "go" | "danger" | "ok" | "link";

interface Props extends React.ButtonHTMLAttributes<HTMLButtonElement> {
    variant?: ButtonVariant;
}

export default function Button({ variant = "plain", type = "button", className, ...rest }: Props) {
    return (
        <button
            type={type}
            className={cx(
                variant === "link" ? styles.link : styles.btn,
                variant === "go" && styles.go,
                variant === "danger" && styles.danger,
                variant === "ok" && styles.ok,
                className
            )}
            {...rest}
        />
    );
}
