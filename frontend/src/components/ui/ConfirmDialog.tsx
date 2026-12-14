/**
 * @file frontend/src/components/ui/ConfirmDialog.tsx
 * @description A yes-or-no question in the app's own window, in place of the
 * browser's grey confirm() (roadmap point 2): a title, one or two lines of
 * explanation, Cancel (also Esc) and the action, named for what it does.
 */
"use client";

import React from "react";

import common from "@/components/control-plane/control.module.css";

import Button, { type ButtonVariant } from "./Button";
import Dialog from "./Dialog";
import { TEXT } from "./uiText";
import { useText } from "@/lib/i18n";

interface Props {
    title: string;
    children: React.ReactNode;
    /** The action, named for what it does ("Lower the risk"), never "OK". */
    confirm: string;
    /** "danger" for what lowers a protection or deletes. */
    tone?: ButtonVariant;
    onConfirm: () => void;
    onCancel: () => void;
}

export default function ConfirmDialog({
    title,
    children,
    confirm,
    tone = "go",
    onConfirm,
    onCancel,
}: Props) {
    const t = useText(TEXT);
    const id = React.useId();
    return (
        <Dialog aria-labelledby={`${id}-title`} aria-describedby={`${id}-body`} onClose={onCancel}>
            <h2 id={`${id}-title`} className={common.h2}>
                {title}
            </h2>
            <div id={`${id}-body`}>{children}</div>
            <div className={common.row}>
                <Button onClick={onCancel} data-autofocus>
                    {t.cancel}
                </Button>
                <Button variant={tone} onClick={onConfirm}>
                    {confirm}
                </Button>
            </div>
        </Dialog>
    );
}
