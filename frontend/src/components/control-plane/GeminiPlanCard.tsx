/**
 * @file frontend/src/components/control-plane/GeminiPlanCard.tsx
 * @description The Gemini plan's place on SETTINGS (in the AI subscriptions
 * section): not a provider yet. Google gives the Gemini plan through its own
 * programs, like Anthropic does with Claude Code and Mistral with Vibe; the
 * provider arrives with its own ADR. Until then this card only says so.
 */
"use client";

import React from "react";

import styles from "@/components/control-plane/control.module.css";
import Badge from "@/components/ui/Badge";
import Card from "@/components/ui/Card";
import { catalog, useLanguage } from "@/lib/i18n";

const TEXT = catalog("GeminiPlanCard.TEXT", {
    en: {
        title: "Gemini plan",
        help: "Your Gemini plan through Google's own program, like the Claude and Mistral plans here. Not supported yet: it arrives in a next version; until then use a Gemini API key in the Keys section, or the plans above.",
        soon: "Coming soon",
    },
    it: {
        title: "Piano Gemini",
        help: "Il tuo piano Gemini tramite il programma di Google, come i piani Claude e Mistral qui accanto. Non ancora supportato: arriva in una prossima versione; finché non c'è usa una chiave API Gemini nella sezione Chiavi, o i piani qui sopra.",
        soon: "In arrivo",
    },
});

export default function GeminiPlanCard() {
    const lang = useLanguage();
    const t = TEXT[lang];
    return (
        <Card as="section" aria-label={t.title}>
            <h2 className={styles.h2}>
                {t.title} <Badge tone="warn">{t.soon}</Badge>
            </h2>
            <p className={styles.help}>{t.help}</p>
        </Card>
    );
}
