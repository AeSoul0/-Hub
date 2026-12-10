/**
 * @file frontend/src/lib/api/tools.ts
 * @description Tools, skills and their boundaries (F5, ADR-026): types of
 * GET /api/tools and /api/skills, and the setting values the Strumenti page
 * writes through PUT /api/settings.
 *
 * Switching a tool off is the setting AEHUB_DISABLED_TOOLS: the engine
 * neither shows it to the model nor runs it. Imported SKILL.md skills start
 * off; the agent reads an enabled one through the use_skill tool, as
 * untrusted content.
 *
 * MCP tools (ADR-033) are high risk and ask for approval on every call until
 * the owner lowers one: AEHUB_MCP_TOOL_RISK, tool=low|medium. The servers are
 * reconnected with POST /api/tools/mcp/refresh.
 */

import type { Schemas } from "@/lib/api/types";

export type Risk = Schemas["ToolInfo"]["risk"];
export type SkillSource = Schemas["SkillGroup"]["source"];

export type ToolInfo = Schemas["ToolInfo"];

export type SkillGroup = Schemas["SkillGroup"];

export type McpState = Schemas["McpServerStatus"]["state"];

/** What the last connection to an allowed MCP server found. */
export type McpServerStatus = Schemas["McpServerStatus"];

export type ToolsView = Schemas["ToolsView"];
/** Where sandboxed code can run now (ADR-094). */
export type SandboxState = Schemas["SandboxStatus"]["state"];

export type SkillWarning = Schemas["ImportedSkill"]["warnings"][number];

export type ImportedSkill = Schemas["ImportedSkill"];

export type ImportedSkillDetail = Schemas["ImportedSkillDetail"];

/** AEHUB_DISABLED_TOOLS after switching one tool on or off. */
export function disabledValue(disabled: string[], tool: string, enabled: boolean): string | null {
    const next = new Set(disabled);
    if (enabled) {
        next.delete(tool);
    } else {
        next.add(tool);
    }
    return next.size ? [...next].sort().join(",") : null;
}

/** AEHUB_MCP_ALLOWED_SERVERS from the edited rows: trimmed, blank rows dropped. */
export function serversValue(rows: string[]): string | null {
    const servers = rows.map((row) => row.trim()).filter(Boolean);
    return servers.length ? servers.join(",") : null;
}

/** A server URL the backend will accept: http(s), a host, no credentials or spaces. */
export function validServer(url: string): boolean {
    return /^https?:\/\/[^\s,@/]+(\/[^\s,@]*)?$/.test(url.trim());
}

/** The folders the owner chose for the agents (F11), as the page shows them. */
export function agentFolders(view: ToolsView): string[] {
    return view.boundaries.directories
        .filter((folder) => folder.kind === "agent")
        .map((folder) => folder.path);
}

/** AEHUB_AGENT_FOLDERS for these rows: a JSON list, or null (none) when every row is empty. */
export function foldersValue(rows: string[]): string | null {
    const folders = rows.map((row) => row.trim()).filter(Boolean);
    return folders.length ? JSON.stringify(folders) : null;
}

/** A full path the backend will accept: /home/..., ~/..., C:\... or \\server\share. */
export function absolutePath(path: string): boolean {
    const value = path.trim();
    return (
        value.startsWith("/") ||
        value.startsWith("~") ||
        /^[A-Za-z]:[\\/]/.test(value) ||
        value.startsWith("\\\\")
    );
}

/** AEHUB_MCP_TOOL_RISK after setting one MCP tool's risk; high is the default, so it is not written. */
export function riskValue(current: Record<string, Risk>, tool: string, risk: Risk): string | null {
    const next = { ...current };
    if (risk === "high") {
        delete next[tool];
    } else {
        next[tool] = risk;
    }
    const entries = Object.keys(next)
        .sort()
        .map((name) => `${name}=${next[name]}`);
    return entries.length ? entries.join(",") : null;
}
