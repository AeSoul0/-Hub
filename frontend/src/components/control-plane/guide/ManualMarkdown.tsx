/**
 * @file frontend/src/components/control-plane/guide/ManualMarkdown.tsx
 * @description One page of the guide (ADR-115), rendered from its Markdown.
 * Raw HTML is never rendered (skipHtml) and unsafe link schemes are dropped.
 * Each heading carries its anchor, as the backend writes it, so the contents
 * and a search hit lead to it. A link to another page of the guide opens it
 * here; a web link opens in a new tab; a link to a file outside the guide
 * stays text. Pictures are read through the API (fetchApi), never from a
 * path the page chooses outside docs/.
 */
"use client";

import React, { useEffect, useState } from "react";

import ReactMarkdown, { type Components, type ExtraProps } from "react-markdown";
import remarkGfm from "remark-gfm";

import streamStyles from "@/components/nucleo/stream.module.css";
import { fetchApi } from "@/lib/api/client";
import { useText } from "@/lib/i18n";

import styles from "./guide.module.css";
import { GUIDE_TEXT } from "./guideText";
import { anchors, destination, picturePath } from "./manualLinks";

type Node = ExtraProps["node"];

/** The plain text of a heading as the reader sees it. */
function textOf(node: Node | { type: string; value?: string; children?: unknown[] }): string {
    if (!node) {
        return "";
    }
    if (node.type === "text") {
        return (node as { value?: string }).value ?? "";
    }
    const children = (node as { children?: unknown[] }).children ?? [];
    return children.map((child) => textOf(child as Node)).join("");
}

function Picture({ path, alt }: { path: string; alt: string }) {
    const t = useText(GUIDE_TEXT);
    const [url, setUrl] = useState<string | null>(null);
    const [failed, setFailed] = useState(false);

    useEffect(() => {
        let alive = true;
        let made: string | null = null;
        fetchApi(`/api/manual/image?path=${encodeURIComponent(path)}`)
            .then((response) => {
                if (!response.ok) {
                    throw new Error(String(response.status));
                }
                return response.blob();
            })
            .then((blob) => {
                made = URL.createObjectURL(blob);
                if (alive) {
                    setUrl(made);
                }
            })
            .catch(() => alive && setFailed(true));
        return () => {
            alive = false;
            if (made) {
                URL.revokeObjectURL(made);
            }
        };
    }, [path]);

    if (failed) {
        return <span className={styles.missing}>{`${t.picture}: ${alt || path}`}</span>;
    }
    // eslint-disable-next-line @next/next/no-img-element -- a blob of the API, not a static asset
    return url ? <img className={styles.picture} src={url} alt={alt} loading="lazy" /> : null;
}

export default function ManualMarkdown({
    path,
    text,
    onOpen,
}: {
    path: string;
    text: string;
    /** Open another page of the guide, at an anchor. */
    onOpen: (path: string, anchor: string) => void;
}) {
    const t = useText(GUIDE_TEXT);
    const anchor = anchors();
    // A heading rendered twice (React's checks in development) keeps its anchor.
    const given = new Map<number, string>();
    const idOf = (node: Node): string => {
        const at = node?.position?.start.offset ?? -1;
        const known = given.get(at);
        if (known !== undefined) {
            return known;
        }
        const made = anchor(textOf(node));
        given.set(at, made);
        return made;
    };

    const heading = (Tag: "h1" | "h2" | "h3" | "h4" | "h5" | "h6") =>
        function Heading({
            node,
            children,
        }: React.HTMLAttributes<HTMLHeadingElement> & ExtraProps) {
            return <Tag id={idOf(node)}>{children}</Tag>;
        };

    const components: Components = {
        h1: heading("h1"),
        h2: heading("h2"),
        h3: heading("h3"),
        h4: heading("h4"),
        h5: heading("h5"),
        h6: heading("h6"),
        a: ({ href, children }) => {
            const to = destination(path, href);
            if (to.kind === "web") {
                return (
                    <a href={to.href} target="_blank" rel="noopener noreferrer">
                        {children}
                    </a>
                );
            }
            if (to.kind === "heading") {
                return <a href={`#${to.anchor}`}>{children}</a>;
            }
            if (to.kind === "page") {
                return (
                    <a
                        href={`?page=${encodeURIComponent(to.path)}${to.anchor ? `#${to.anchor}` : ""}`}
                        onClick={(event) => {
                            event.preventDefault();
                            onOpen(to.path, to.anchor);
                        }}
                    >
                        {children}
                    </a>
                );
            }
            return (
                <span className={styles.offGuide} title={t.offGuide}>
                    {children}
                </span>
            );
        },
        img: ({ src, alt }) => {
            const picture = picturePath(path, typeof src === "string" ? src : undefined);
            return picture ? (
                <Picture path={picture} alt={alt ?? ""} />
            ) : (
                <span className={styles.missing}>{`${t.picture}: ${alt ?? ""}`}</span>
            );
        },
        table: ({ children }) => (
            <div className={streamStyles.mdTable}>
                <table>{children}</table>
            </div>
        ),
    };

    return (
        <div className={`${streamStyles.md} ${styles.page}`} data-testid="guide-page">
            <ReactMarkdown remarkPlugins={[remarkGfm]} components={components} skipHtml>
                {text}
            </ReactMarkdown>
        </div>
    );
}
