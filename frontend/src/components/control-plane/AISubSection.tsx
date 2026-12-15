/**
 * @file frontend/src/components/control-plane/AISubSection.tsx
 * @description The "AI subscriptions" section of SETTINGS: the owner's plans
 * through each AI's own program, one card each - the ChatGPT plan (ADR-092),
 * the Gemini plan through Antigravity (ADR-102), the Claude plan (ADR-100)
 * and the Mistral plan through Vibe (ADR-101). The sign-in is each program's
 * own: ÆHub never sees the credentials. The API keys of the pay-as-you-go
 * providers stay in the Keys section.
 */
"use client";

import React from "react";

import ChatGPTPlanCard from "@/components/control-plane/ChatGPTPlanCard";
import ClaudeCodeCard from "@/components/control-plane/ClaudeCodeCard";
import GeminiPlanCard from "@/components/control-plane/GeminiPlanCard";
import VibeCard from "@/components/control-plane/VibeCard";
import styles from "@/components/control-plane/control.module.css";
import { catalog, useLanguage } from "@/lib/i18n";

const TEXT = catalog("AISubSection.TEXT", {
    en: {
        title: "AI subscriptions",
        help: "Your plans through each AI's own program: requests count toward the plan, not toward a bill. The sign-in is the program's own, ÆHub never sees the credentials.",
    },
    it: {
        title: "Abbonamenti AI",
        help: "I tuoi piani tramite il programma di ogni AI: le richieste contano sul piano, non su una fattura. L'accesso è quello del programma, ÆHub non vede mai le credenziali.",
    },
});

export default function AISubSection({ onChange }: { onChange?: () => void }) {
    const lang = useLanguage();
    const t = TEXT[lang];
    return (
        <section className={styles.section} aria-label={t.title}>
            <h2 className={styles.h2}>{t.title}</h2>
            <p className={styles.help}>{t.help}</p>
            <ChatGPTPlanCard onChange={onChange} />
            <GeminiPlanCard onChange={onChange} />
            <ClaudeCodeCard onChange={onChange} />
            <VibeCard onChange={onChange} />
        </section>
    );
}
