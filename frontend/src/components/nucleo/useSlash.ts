/**
 * @file frontend/src/components/nucleo/useSlash.ts
 * @description The command field's slash commands (roadmap point 13,
 * ADR-113): the menu's state and keys, and the commands the app runs by
 * itself ("/nuova", "/voce") without sending anything. Every other command
 * is sent as typed: the engine runs it with no model, or asks the model
 * for "/cerca" and "/riassumi".
 */
"use client";

import type React from "react";
import { useState } from "react";

import { useLanguage } from "@/lib/i18n";

import { slashChoices, slashQuery, useSlashCommands, type SlashChoice } from "./SlashMenu";

interface Options {
    text: string;
    setText: (text: string) => void;
    send: (command: string) => void;
    onNew?: () => void;
    voiceOn: boolean;
    onVoice: (on: boolean) => void;
}

export function useSlash({ text, setText, send, onNew, voiceOn, onVoice }: Options) {
    const found = useSlashCommands();
    const language = useLanguage();
    const [highlight, setHighlight] = useState({ query: "", index: 0 });
    const [closedFor, setClosedFor] = useState<string | null>(null);

    const query = slashQuery(text);
    const open = query !== null && found !== null && closedFor !== text;
    const choices = open ? slashChoices(found, query, language) : [];
    const active =
        highlight.query === query ? Math.min(highlight.index, Math.max(choices.length - 1, 0)) : 0;
    const setActive = (index: number) => setHighlight({ query: query ?? "", index });

    /** The commands the app does itself; true when the text was one of them. */
    const runLocal = (typed: string): boolean => {
        const name = typed.trim().slice(1).toLowerCase();
        if (!typed.trim().startsWith("/") || !found) return false;
        const command = found.commands.find(
            (item) => item.kind === "interface" && (item.it === name || item.en === name)
        );
        if (!command || command.id === "help") return false;
        if (command.id === "new" && onNew) {
            onNew();
        } else if (command.id === "voice") {
            onVoice(!voiceOn);
        } else {
            return false;
        }
        setText("");
        return true;
    };

    const pick = (choice: SlashChoice) => {
        if (choice.disabled) return;
        const typed = `/${choice.name}`;
        if (runLocal(typed)) return;
        if (choice.command.args === "none" || choice.command.kind === "interface") {
            send(typed);
            return;
        }
        // It takes words: the name goes in the field, the words follow.
        setText(`${typed} `);
    };

    const onKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
        if (!open) return;
        if (event.key === "Escape") {
            event.preventDefault();
            event.stopPropagation();
            setClosedFor(text);
            return;
        }
        if (choices.length === 0) return;
        if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            const step = event.key === "ArrowDown" ? 1 : -1;
            setActive((active + step + choices.length) % choices.length);
        } else if (event.key === "Enter" || event.key === "Tab") {
            const choice = choices[active];
            if (!choice || choice.disabled) return;
            event.preventDefault();
            pick(choice);
        }
    };

    return {
        open,
        choices,
        active,
        setActive,
        pick,
        runLocal,
        onKeyDown,
        modelProblem: found?.model_problem,
    };
}
