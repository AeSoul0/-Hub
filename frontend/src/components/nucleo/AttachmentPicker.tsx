/**
 * @file frontend/src/components/nucleo/AttachmentPicker.tsx
 * @description The Nucleo's attachment popup, the app's own small file
 * picker: ranked search in the document index, the allowed folders to
 * browse, and an upload from this device as a last resort.
 */
"use client";

import React, { useEffect, useRef, useState } from "react";

import { getJson } from "@/lib/api/client";
import { formatSize, type DocumentFileInfo, type DocumentsView } from "@/lib/api/memory";
import type { Schemas } from "@/lib/api/types";
import { useText } from "@/lib/i18n";
import type { DiskAttachment, IndexedAttachment } from "@/lib/nucleo/attachments";

import styles from "./dock.module.css";
import FolderBrowser from "./FolderBrowser";
import { TEXT } from "./nucleoText";

const RESULT_LIMIT = 12;

interface Props {
    id: string;
    selected: ReadonlySet<string>;
    onBrowse: () => void;
    onSelect: (file: IndexedAttachment | DiskAttachment) => void;
}

export default function AttachmentPicker({ id, selected, onBrowse, onSelect }: Props) {
    const t = useText(TEXT);
    const field = useRef<HTMLInputElement>(null);
    const [files, setFiles] = useState<DocumentFileInfo[] | null>(null);
    const [listFailed, setListFailed] = useState(false);
    const [input, setInput] = useState("");
    const query = input.trim();
    const [view, setView] = useState<"search" | "folders">("search");
    const [ranked, setRanked] = useState<{ query: string; paths: string[]; failed: boolean }>();

    useEffect(() => {
        field.current?.focus();
        const request = new AbortController();
        getJson<DocumentsView>("/api/documents", { signal: request.signal })
            .then((view) => {
                if (!request.signal.aborted) {
                    setFiles(view.files.filter((file) => (file.chunks ?? 0) > 0));
                }
            })
            .catch(() => {
                if (!request.signal.aborted) setListFailed(true);
            });
        return () => request.abort();
    }, []);

    useEffect(() => {
        if (!query || !files?.length) return;

        const request = new AbortController();
        const timer = setTimeout(() => {
            getJson<Schemas["DocumentHits"]>("/api/documents/search", {
                params: { q: query, limit: 50 },
                signal: request.signal,
            })
                .then(({ hits }) => {
                    if (!request.signal.aborted) {
                        setRanked({ query, paths: hits.map((hit) => hit.path), failed: false });
                    }
                })
                .catch(() => {
                    if (!request.signal.aborted) setRanked({ query, paths: [], failed: true });
                });
        }, 250);

        return () => {
            clearTimeout(timer);
            request.abort();
        };
    }, [files, query]);

    const byPath = new Map((files ?? []).map((file) => [file.path, file]));
    const matches = (files ?? []).filter((file) =>
        file.path.toLocaleLowerCase().includes(query.toLocaleLowerCase())
    );
    const results = new Set(ranked?.query === query ? ranked.paths : []);
    for (const file of matches) results.add(file.path);
    const visible = [...results]
        .map((path) => byPath.get(path))
        .filter((file): file is DocumentFileInfo => file !== undefined)
        .slice(0, RESULT_LIMIT);
    const searching = Boolean(query && files?.length && ranked?.query !== query);

    return (
        <div id={id} role="dialog" aria-label={t.attach} className={styles.picker}>
            <div role="group" aria-label={t.pickerViews} className={styles.views}>
                {(["search", "folders"] as const).map((name) => (
                    <button
                        key={name}
                        type="button"
                        aria-pressed={view === name}
                        onClick={() => setView(name)}
                    >
                        {name === "search" ? t.searchTab : t.browseTab}
                    </button>
                ))}
            </div>
            {view === "folders" ? (
                <FolderBrowser selected={selected} onSelect={onSelect} />
            ) : (
                <>
                    <input
                        ref={field}
                        type="search"
                        maxLength={500}
                        placeholder={t.searchIndexedFiles}
                        aria-label={t.searchIndexedFiles}
                        autoComplete="off"
                        value={input}
                        onChange={(event) => setInput(event.currentTarget.value)}
                        onKeyDown={(event) => {
                            if (event.key === "Enter") event.preventDefault();
                        }}
                    />
                    {listFailed || (ranked?.query === query && ranked.failed) ? (
                        <p role="status">{t.fileSearchFailed}</p>
                    ) : files === null || searching ? (
                        <p role="status">{t.searchingFiles}</p>
                    ) : visible.length === 0 ? (
                        <p role="status">{query ? t.noMatchingFiles : t.noIndexedFiles}</p>
                    ) : null}
                    {visible.length > 0 && (
                        <ul>
                            {visible.map((file) => (
                                <li key={file.path}>
                                    <button
                                        type="button"
                                        title={file.path}
                                        disabled={selected.has(file.path)}
                                        onClick={() => onSelect(file)}
                                    >
                                        <span>{file.path}</span>
                                        <small>{formatSize(file.size)}</small>
                                    </button>
                                </li>
                            ))}
                        </ul>
                    )}
                </>
            )}
            <button type="button" className={styles.browse} onClick={onBrowse}>
                {t.browseFiles}
            </button>
        </div>
    );
}
