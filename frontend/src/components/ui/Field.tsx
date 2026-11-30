/**
 * @file frontend/src/components/ui/Field.tsx
 * @description The labels of a form (Z2). Field: a caption above its input
 * or select. Check: a radio or a checkbox with its text beside it. Toggle:
 * an on/off switch (role="switch") drawn as a sliding pill.
 */
"use client";

import React from "react";

import { cx } from "./cx";
import styles from "./field.module.css";

type LabelProps = React.LabelHTMLAttributes<HTMLLabelElement>;

export function Field({ className, ...rest }: LabelProps) {
    return <label className={cx(styles.field, className)} {...rest} />;
}

export function Check({ className, ...rest }: LabelProps) {
    return <label className={cx(styles.check, className)} {...rest} />;
}

type ToggleProps = Omit<React.InputHTMLAttributes<HTMLInputElement>, "type" | "role"> & {
    /** The element around it: a label of its own, or a span inside another label. */
    as?: "label" | "span";
};

export function Toggle({ as: Element = "label", className, ...input }: ToggleProps) {
    return (
        <Element className={cx(styles.switch, className)}>
            <input type="checkbox" role="switch" {...input} />
            <span aria-hidden="true" />
        </Element>
    );
}
