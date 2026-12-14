/**
 * @file frontend/src/components/ui/Card.tsx
 * @description A surface of the Control Plane (Z2): a squircle panel on the
 * deep blue. `as` chooses its element (a section, an article, a form…);
 * `amber` marks one that needs attention.
 */
"use client";

import React from "react";

import { cx } from "./cx";
import styles from "./card.module.css";

type CardElement = "div" | "section" | "article" | "form" | "details" | "li" | "ol";

type Props = React.HTMLAttributes<HTMLElement> &
    React.FormHTMLAttributes<HTMLFormElement> & {
        as?: CardElement;
        amber?: boolean;
        ref?: React.Ref<HTMLElement>;
    };

export default function Card({ as: Element = "div", amber = false, className, ...rest }: Props) {
    return (
        <Element
            className={cx(styles.card, amber && styles.amber, className)}
            {...(rest as React.HTMLAttributes<HTMLElement>)}
        />
    );
}
