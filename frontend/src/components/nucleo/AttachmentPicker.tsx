/**
 * @file frontend/src/components/nucleo/AttachmentPicker.tsx
 * @description The Nucleo's "+" menu (roadmap point 4): three ways to add a
 * file, each with its icon and one line on what it does. The arrows, Home
 * and End move between them; Enter opens one. Searching the index and
 * browsing the allowed folders open in the menu itself, with a way back.
 */
"use client";

import React, { useEffect, useRef, useState } from "react";

import { useText } from "@/lib/i18n";
import type { DiskAttachment, IndexedAttachment } from "@/lib/nucleo/attachments";

import { ATTACH_TEXT } from "./attachText";
import styles from "./attachments.module.css";
import FolderBrowser from "./FolderBrowser";
import IndexedSearch from "./IndexedSearch";
import { TEXT } from "./nucleoText";

type View = "menu" | "search" | "folders";

interface Props {
    id: string;
    selected: ReadonlySet<string>;
    onBrowse: () => void;
    onSelect: (file: IndexedAttachment | DiskAttachment) => void;
}

const ICONS = {
    upload: "M12 16V4M7 9l5-5 5 5M5 15v4h14v-4",
    search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4",
    folders: "M3 7h6l2 2h10v10H3z",
} as const;

export default function AttachmentPicker({ id, selected, onBrowse, onSelect }: Props) {
    const t = useText(TEXT);
    const a = useText(ATTACH_TEXT);
    const [view, setView] = useState<View>("menu");
    const [cameFrom, setCameFrom] = useState<View>("menu");
    const menu = useRef<HTMLDivElement>(null);
    const back = useRef<HTMLButtonElement>(null);

    // The menu takes the focus when it opens and when the user comes back
    // to it, on the item they had chosen; the folders, on their way back.
    useEffect(() => {
        if (view === "menu") {
            const items = menuItems(menu.current);
            const index = cameFrom === "folders" ? 2 : cameFrom === "search" ? 1 : 0;
            items[index]?.focus();
        } else if (view === "folders") {
            back.current?.focus();
        }
    }, [view, cameFrom]);

    const items: { key: "upload" | "search" | "folders"; label: string; hint: string }[] = [
        { key: "upload", label: a.upload, hint: a.uploadHint },
        { key: "search", label: a.search, hint: a.searchHint },
        { key: "folders", label: a.folders, hint: a.foldersHint },
    ];

    const open = (key: (typeof items)[number]["key"]) => {
        if (key === "upload") onBrowse();
        else setView(key);
    };

    const goBack = () => {
        setCameFrom(view);
        setView("menu");
    };

    return (
        <div id={id} role="dialog" aria-label={t.attach} className={styles.picker}>
            {view === "menu" ? (
                <div
                    ref={menu}
                    role="menu"
                    aria-label={a.menu}
                    aria-orientation="vertical"
                    className={styles.menu}
                    onKeyDown={(event) => moveFocus(event, menu.current)}
                >
                    {items.map((item) => (
                        <button
                            key={item.key}
                            type="button"
                            role="menuitem"
                            tabIndex={-1}
                            className={styles.item}
                            onClick={() => open(item.key)}
                        >
                            <svg viewBox="0 0 24 24" aria-hidden="true">
                                <path d={ICONS[item.key]} />
                            </svg>
                            <span>
                                <strong>{item.label}</strong>
                                <small>{item.hint}</small>
                            </span>
                        </button>
                    ))}
                </div>
            ) : (
                <div className={styles.view}>
                    <div className={styles.viewHead}>
                        <button
                            ref={back}
                            type="button"
                            aria-label={a.back}
                            title={a.back}
                            onClick={goBack}
                        >
                            <svg viewBox="0 0 24 24" aria-hidden="true">
                                <path d="M15 6l-6 6 6 6" />
                            </svg>
                        </button>
                        <span>{view === "search" ? a.search : a.folders}</span>
                    </div>
                    {view === "search" ? (
                        <IndexedSearch selected={selected} onSelect={onSelect} />
                    ) : (
                        <FolderBrowser selected={selected} onSelect={onSelect} />
                    )}
                </div>
            )}
        </div>
    );
}

function menuItems(menu: HTMLElement | null): HTMLElement[] {
    return Array.from(menu?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? []);
}

/** The keys of a vertical menu: the arrows wrap around, Home and End jump. */
function moveFocus(event: React.KeyboardEvent, menu: HTMLElement | null) {
    const items = menuItems(menu);
    if (items.length === 0) return;
    const at = items.indexOf(document.activeElement as HTMLElement);
    const next =
        event.key === "ArrowDown"
            ? (at + 1) % items.length
            : event.key === "ArrowUp"
              ? (at - 1 + items.length) % items.length
              : event.key === "Home"
                ? 0
                : event.key === "End"
                  ? items.length - 1
                  : null;
    if (next === null) return;
    event.preventDefault();
    items[next].focus();
}
