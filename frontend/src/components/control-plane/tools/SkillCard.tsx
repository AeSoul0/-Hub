/**
 * @file frontend/src/components/control-plane/tools/SkillCard.tsx
 * @description A skill on the STRUMENTI page with its tools: each one with
 * its switch, what it does, its risk and what it touches; the risk of an MCP
 * tool is the owner's to set (ADR-033).
 */
"use client";

import Link from "next/link";
import React from "react";

import styles from "@/components/control-plane/control.module.css";
import type { Risk, SkillGroup, ToolInfo } from "@/lib/api/tools";
import { useLanguage } from "@/lib/i18n";
import { RISK_LABELS, SKILL_TEXT, SOURCE_TEXT, TOOL_TEXT, skillTitle } from "@/lib/nucleo/tools";

import { RISKS, TEXT } from "./toolsText";

function ToolRow({
    tool,
    busy,
    onToggle,
    onRisk,
}: {
    tool: ToolInfo;
    busy: boolean;
    onToggle: (tool: ToolInfo, enabled: boolean) => void;
    /** Only MCP tools: their risk is the owner's to set. */
    onRisk?: (tool: ToolInfo, risk: Risk) => void;
}) {
    const lang = useLanguage();
    const t = TEXT[lang];
    const risk = RISK_LABELS[lang][tool.risk] ?? RISK_LABELS[lang].medium;

    return (
        <li className={styles.tool} data-enabled={tool.enabled}>
            <label className={styles.switch}>
                <input
                    type="checkbox"
                    role="switch"
                    checked={tool.enabled}
                    disabled={busy}
                    onChange={(event) => onToggle(tool, event.target.checked)}
                    aria-label={t.toolState(tool.name, tool.enabled)}
                />
                <span aria-hidden="true" />
            </label>
            <div className={styles.toolBody}>
                <span className={styles.toolName}>{tool.name}</span>
                <span className={styles.help}>
                    {TOOL_TEXT[lang][tool.name] ?? tool.description}
                </span>
                <span className={styles.row}>
                    <span className={styles.badge} data-tone={risk.tone}>
                        {risk.label}
                    </span>
                    {tool.requires_approval && (
                        <span className={styles.badge} data-tone="warn">
                            {t.alwaysAsks}
                        </span>
                    )}
                    {tool.network && <span className={styles.badge}>{t.network}</span>}
                    {tool.filesystem && <span className={styles.badge}>{t.file}</span>}
                    {tool.modifies_files && <span className={styles.badge}>{t.modifiesFiles}</span>}
                    {tool.untrusted_output && (
                        <span className={styles.badge} data-tone="live">
                            {t.external}
                        </span>
                    )}
                </span>
                {onRisk && (
                    <label className={styles.field}>
                        {t.risk}
                        <select
                            value={tool.risk}
                            disabled={busy}
                            aria-label={t.riskOf(tool.name)}
                            onChange={(event) => onRisk(tool, event.target.value as Risk)}
                        >
                            {RISKS.map((value) => (
                                <option key={value} value={value}>
                                    {t.riskChoices[value]}
                                </option>
                            ))}
                        </select>
                    </label>
                )}
            </div>
        </li>
    );
}

export default function SkillCard({
    skill,
    busy,
    onToggle,
    onRisk,
}: {
    skill: SkillGroup;
    busy: boolean;
    onToggle: (tool: ToolInfo, enabled: boolean) => void;
    onRisk: (tool: ToolInfo, risk: Risk) => void;
}) {
    const lang = useLanguage();
    const t = TEXT[lang];
    const mcp = skill.source === "mcp";
    const title = skillTitle(skill.name, lang);

    return (
        <section className={styles.card} aria-label={title}>
            <div className={styles.settingHead}>
                <h3 className={styles.settingLabel}>{title}</h3>
                <span className={styles.source}>
                    {SOURCE_TEXT[lang][skill.source]} · {skill.name}
                </span>
            </div>
            <p className={styles.help}>
                {SKILL_TEXT[lang][skill.name]?.description ?? skill.description}
            </p>
            {skill.tools.length ? (
                <ul className={styles.plain}>
                    {skill.tools.map((tool) => (
                        <ToolRow
                            key={tool.name}
                            tool={tool}
                            busy={busy}
                            onToggle={onToggle}
                            onRisk={mcp ? onRisk : undefined}
                        />
                    ))}
                </ul>
            ) : (
                <p className={styles.muted}>
                    {skill.source === "imported" ? (
                        <>
                            {t.noSkill}{" "}
                            <Link href="/control-plane/skills" className={styles.link}>
                                {t.importThem}
                            </Link>
                            .
                        </>
                    ) : mcp ? (
                        t.noMcp
                    ) : (
                        t.noTools
                    )}
                </p>
            )}
        </section>
    );
}
