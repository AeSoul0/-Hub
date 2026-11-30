/**
 * @file frontend/src/components/nucleo/ChatStream.tsx
 * @description The conversation of the Nucleo, kept scrolled to its newest
 * line: your commands and the answers, then the commands being worked on
 * (what they look like and how long they usually take, Z1-B) and the drafts
 * of the answers being written (N1).
 */
"use client";

import React from "react";

import CitedText from "@/components/control-plane/CitedText";
import { seconds } from "@/lib/duration";
import type { ChatLine } from "@/lib/nucleo/keep";
import { useText } from "@/lib/i18n";

import { TEXT, type Announced } from "./nucleoText";
import { useStickToBottom } from "./useStickToBottom";
import styles from "./stream.module.css";

interface Props {
    chat: ChatLine[];
    announced: Record<string, Announced>;
    drafts: Record<string, string>;
    now: number;
}

export default function ChatStream({ chat, announced, drafts, now }: Props) {
    const t = useText(TEXT);
    const draftLength = Object.values(drafts).reduce((total, text) => total + text.length, 0);
    const list = useStickToBottom(`${chat.length}:${draftLength}`);
    return (
        <ol className={styles.stream} ref={list}>
            {chat.length === 0 && draftLength === 0 ? (
                <li className={styles.empty}>{t.emptyChat}</li>
            ) : (
                chat.map((line) => (
                    <li
                        key={line.id}
                        className={`${styles.msg} ${line.who === "me" ? styles.me : line.who === "system" ? styles.system : ""} rise`}
                    >
                        <span className={styles.who}>
                            {line.who === "me" ? t.me : line.who === "system" ? t.system : "ÆHub"}
                            {line.channel ? ` · ${t.channels[line.channel]}` : ""}
                            {line.note ? ` · ${line.note}` : ""}
                        </span>
                        <p>{line.who === "aehub" ? <CitedText text={line.text} /> : line.text}</p>
                    </li>
                ))
            )}
            {Object.entries(announced)
                .filter(([id]) => !drafts[id])
                .map(([id, item]) => (
                    <li
                        key={`class-${id}`}
                        className={`${styles.msg} ${styles.draft}`}
                        aria-live="polite"
                        data-testid="command-working"
                    >
                        <span className={styles.who}>ÆHub · {t.working[item.guess]}</span>
                        <p>
                            {[
                                item.estimate === null
                                    ? null
                                    : t.usually.replace("{s}", seconds(item.estimate, "")),
                                t.soFar.replace(
                                    "{s}",
                                    seconds(Math.max(0, (now - item.since) / 1000), "")
                                ),
                            ]
                                .filter(Boolean)
                                .join(" · ")}
                        </p>
                    </li>
                ))}
            {Object.entries(drafts)
                .filter(([, text]) => text)
                .map(([id, text]) => (
                    <li
                        key={id}
                        className={`${styles.msg} ${styles.draft}`}
                        aria-live="polite"
                        data-testid="answer-draft"
                    >
                        <span className={styles.who}>ÆHub · {t.draft}</span>
                        <p>{text}</p>
                    </li>
                ))}
        </ol>
    );
}
