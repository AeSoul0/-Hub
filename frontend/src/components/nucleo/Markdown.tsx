/**
 * @file frontend/src/components/nucleo/Markdown.tsx
 * @description A written answer as the model formatted it (ADR-087):
 * headings, lists, tables, code. Raw HTML is never rendered (react-markdown
 * leaves it out, and unsafe link schemes are dropped); links open in a new
 * tab. The document citations of an answer stay chips (CitedText, F6).
 * While the answer is written, a cursor follows its last character.
 */
"use client";

import React from "react";

import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import CitedText from "@/components/control-plane/CitedText";

import styles from "./stream.module.css";

/** Plain text pieces become CitedText, so a citation is a chip anywhere in the answer. */
function cited(children: React.ReactNode): React.ReactNode {
    return React.Children.map(children, (child) =>
        typeof child === "string" ? <CitedText text={child} /> : child
    );
}

const COMPONENTS: Components = {
    p: ({ children }) => <p>{cited(children)}</p>,
    li: ({ children }) => <li>{cited(children)}</li>,
    td: ({ children }) => <td>{cited(children)}</td>,
    a: ({ href, children }) => (
        <a href={href} target="_blank" rel="noopener noreferrer">
            {children}
        </a>
    ),
    table: ({ children }) => (
        <div className={styles.mdTable}>
            <table>{children}</table>
        </div>
    ),
};

export default function Markdown({ text, writing = false }: { text: string; writing?: boolean }) {
    return (
        <div
            className={styles.md}
            data-testid="markdown-answer"
            data-writing={writing || undefined}
        >
            <ReactMarkdown remarkPlugins={[remarkGfm]} components={COMPONENTS} skipHtml>
                {text}
            </ReactMarkdown>
            {writing && <span className={styles.cursor} aria-hidden="true" />}
        </div>
    );
}
