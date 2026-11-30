/**
 * @file frontend/src/components/control-plane/tools/ToolBoundaries.tsx
 * @description What the tools may reach, on the STRUMENTI page: the working
 * folders (read only) and the agent folders, the API hosts (read only), the
 * allowed MCP servers, and what each MCP server answered, with a reconnect
 * (POST /api/tools/mcp/refresh).
 */
"use client";

import React from "react";

import styles from "@/components/control-plane/control.module.css";
import type { SettingChanges } from "@/lib/api/settings";
import {
    absolutePath,
    foldersValue,
    serversValue,
    validServer,
    type ToolsView,
} from "@/lib/api/tools";
import { useText } from "@/lib/i18n";

import RowsEditor from "./RowsEditor";
import { MCP_TONES, TEXT } from "./toolsText";

interface Props {
    view: ToolsView;
    busy: boolean;
    folders: string[];
    onFolders: (rows: string[]) => void;
    foldersDirty: boolean;
    servers: string[];
    onServers: (rows: string[]) => void;
    serversDirty: boolean;
    apply: (changes: SettingChanges, done: string) => void;
    onReconnect: () => void;
}

export default function ToolBoundaries(props: Props) {
    const t = useText(TEXT);
    const { view, busy, folders, servers, apply } = props;
    return (
        <section className={styles.card} aria-label={t.boundaries}>
            <h2 className={styles.h2}>{t.boundaries}</h2>

            <div className={styles.setting}>
                <span className={styles.settingLabel}>{t.folders}</span>
                <p className={styles.help}>
                    {t.foldersHelp} <code className={styles.mono}>AEHUB_ALLOWED_DIRS</code>.
                </p>
                <ul className={styles.lines}>
                    {view.boundaries.directories
                        .filter((folder) => folder.kind !== "agent")
                        .map((folder) => (
                            <li key={folder.path}>
                                <span className={styles.mono}>{folder.path}</span>
                                <b>
                                    {t.working} · {folder.exists ? t.exists : t.notYet}
                                </b>
                            </li>
                        ))}
                </ul>
                <p className={styles.help}>{t.agentFoldersHelp}</p>
                <RowsEditor
                    rows={folders}
                    onRows={props.onFolders}
                    valid={absolutePath}
                    placeholder={"C:\\Users\\me\\Documents"}
                    rowLabel={t.folderN}
                    removeLabel={t.removeFolder}
                    addLabel={t.addFolder}
                    saveLabel={t.saveFolders}
                    invalidText={t.folderInvalid}
                    busy={busy}
                    dirty={props.foldersDirty}
                    onSave={() =>
                        apply({ AEHUB_AGENT_FOLDERS: foldersValue(folders) }, t.foldersSaved)
                    }
                />
            </div>

            <div className={styles.setting}>
                <span className={styles.settingLabel}>{t.hosts}</span>
                <p className={styles.help}>
                    {t.hostsHelp} <code className={styles.mono}>AEHUB_ALLOWED_HOSTS</code>.
                </p>
                <p className={styles.mono}>{view.boundaries.api_hosts.join(" · ")}</p>
            </div>

            <div className={styles.setting}>
                <span className={styles.settingLabel}>{t.allowedServers}</span>
                <p className={styles.help}>{t.serversHelp}</p>
                <RowsEditor
                    rows={servers}
                    onRows={props.onServers}
                    valid={validServer}
                    placeholder="https://mcp-server.example/sse"
                    rowLabel={t.serverN}
                    removeLabel={t.removeServer}
                    addLabel={t.addServer}
                    saveLabel={t.saveServers}
                    invalidText={t.serverInvalid}
                    busy={busy}
                    dirty={props.serversDirty}
                    onSave={() =>
                        apply({ AEHUB_MCP_ALLOWED_SERVERS: serversValue(servers) }, t.serversSaved)
                    }
                />
            </div>

            <div className={styles.setting}>
                <span className={styles.settingLabel}>{t.mcpServers}</span>
                <p className={styles.help}>
                    {t.tokenHelpStart} <code className={styles.mono}>AEHUB_MCP_TOKENS</code> (
                    <code className={styles.mono}>host=token</code>, {t.tokenHelpMid}{" "}
                    <code className={styles.mono}>python scripts/aehub.py setup</code>.{" "}
                    {t.tokenHelpEnd}
                </p>
                {view.mcp.servers.length ? (
                    <ul className={styles.lines} aria-label={t.serverStates}>
                        {view.mcp.servers.map((server) => {
                            const label = t.mcpStates[server.state] ?? t.mcpStates.waiting;
                            return (
                                <li key={server.url}>
                                    <span>
                                        <span className={styles.mono}>{server.name}</span> ·{" "}
                                        {server.url}
                                        {server.error && (
                                            <span className={styles.help}> · {server.error}</span>
                                        )}
                                    </span>
                                    <span className={styles.row}>
                                        <span
                                            className={styles.badge}
                                            data-tone={MCP_TONES[server.state] ?? "warn"}
                                        >
                                            {server.state === "connected"
                                                ? t.connectedTools(label, server.tools.length)
                                                : label}
                                        </span>
                                        <span className={styles.badge}>
                                            {server.token ? t.tokenSet : t.noToken}
                                        </span>
                                    </span>
                                </li>
                            );
                        })}
                    </ul>
                ) : (
                    <p className={styles.muted}>{t.noServers}</p>
                )}
                <div className={styles.row}>
                    <button
                        type="button"
                        className={styles.btn}
                        disabled={busy || !view.mcp.servers.length}
                        onClick={props.onReconnect}
                    >
                        {t.reconnect}
                    </button>
                </div>
            </div>
        </section>
    );
}
