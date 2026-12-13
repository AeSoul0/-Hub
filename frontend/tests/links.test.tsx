/**
 * @file frontend/tests/links.test.tsx
 * @description 1.0.3: links are never said aloud; in the conversation they
 * are links you can click.
 */
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import Nucleo from "@/components/nucleo/Nucleo";
import { applyInterface, chooseLanguage, resetInterface } from "@/lib/i18n";
import { liveCommands } from "@/lib/nucleo/keep";
import { splitLinks, withoutLinks } from "@/lib/nucleo/links";

import { FakeEventSource, installEventSource } from "./helpers";

vi.mock("@/lib/nucleo/audio", async (original) => {
    const real = await original<typeof import("@/lib/nucleo/audio")>();
    return { ...real, playReply: () => Promise.resolve() };
});

describe("what the voice says", () => {
    it.each([
        ["Guarda qui: https://example.com/a_b?x=1.", "Guarda qui."],
        [
            "Leggi [la guida](https://docs.x.io/g#a) per i dettagli.",
            "Leggi la guida per i dettagli.",
        ],
        ["Ciao! https://a.b Come stai?", "Ciao! Come stai?"],
        ["Vedi (https://x.com/wiki/Foo_(bar)). Poi basta.", "Vedi. Poi basta."],
        ["Il sito è www.aehub.it.", "Il sito è."],
        ["https://solo.link", ""],
        ["HTTPS://MAIUSCOLO.IT/X ecco", "ecco"],
        ["Nessun link qui: 3.14 e a.b.", "Nessun link qui: 3.14 e a.b."],
        ["", ""],
    ])("%j -> %j", (text, said) => {
        expect(withoutLinks(text)).toBe(said);
    });
});

describe("the links in the conversation", () => {
    it("are links, without the punctuation after them", () => {
        expect(splitLinks("Vai su https://x.com/a_b#c, poi www.y.it.")).toEqual([
            "Vai su ",
            { href: "https://x.com/a_b#c", text: "https://x.com/a_b#c" },
            ", poi ",
            { href: "https://www.y.it", text: "www.y.it" },
            ".",
        ]);
    });

    it("never turn another scheme into a link", () => {
        const parts = splitLinks("javascript:alert(1) file:///C:/x ftp://a.b");
        expect(parts.every((part) => typeof part === "string")).toBe(true);
    });
});

describe("a spoken answer with a link", () => {
    afterEach(() => {
        liveCommands.clear();
        resetInterface();
    });

    it("shows the link, clickable, and never sends it to the voice", async () => {
        chooseLanguage("it");
        installEventSource();
        act(() =>
            applyInterface({
                language: "it",
                languages: ["en", "it"],
                voice_language_warning: false,
                voice: {
                    enabled: true,
                    engine: "piper",
                    name: "it_IT-paola-medium",
                    language: "it",
                    barge_in: false,
                },
                wake: { word: "off", label: "", threshold: 0.5 },
            })
        );
        const spoken: string[] = [];
        let answer: (body: unknown) => void = () => undefined;
        let id = "";
        vi.stubGlobal(
            "fetch",
            vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
                const url = new URL(String(input));
                const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200 });
                if (url.pathname === "/api/orchestrator/ask") {
                    id = String((init?.body as FormData).get("command_id"));
                    return new Promise<Response>(
                        (resolve) => (answer = (body) => resolve(json(body)))
                    );
                }
                if (url.pathname === "/api/voice/speak") {
                    spoken.push(String(JSON.parse(String(init?.body)).text));
                    return json({ audio_base64: "audio", audio_mime: "audio/wav" });
                }
                if (url.pathname === "/api/runs/live") {
                    return json({ halted: false, halt_reason: null, limits: {}, runs: [] });
                }
                if (url.pathname === "/api/runs/stats") {
                    return json({ budget: { month_spent: 0, monthly_budget: 2 } });
                }
                return json([]);
            })
        );
        render(<Nucleo />);
        const stream = FakeEventSource.instances[0];
        act(() => stream.open());
        fireEvent.change(screen.getByRole("textbox", { name: "Comando" }), {
            target: { value: "dove trovo la guida?" },
        });
        fireEvent.click(screen.getByRole("button", { name: "INVIA" }));
        await waitFor(() => expect(id).not.toBe(""));

        // A live sentence that is only a link says nothing; one with a link says the rest.
        act(() => stream.emit("answer.speak", { text: "https://aehub.it/guida", command_id: id }));
        act(() =>
            stream.emit("answer.speak", { text: "Eccola: https://aehub.it/guida.", command_id: id })
        );
        await waitFor(() => expect(spoken).toEqual(["Eccola."]));

        await act(async () =>
            answer({
                transcription: "La guida è su https://aehub.it/guida_utente#voce. Buona lettura!",
                audio_base64: "",
                audio_mime: "",
                speak: "sentences",
            })
        );
        const link = await screen.findByRole("link", {
            name: "https://aehub.it/guida_utente#voce",
        });
        expect(link).toHaveAttribute("href", "https://aehub.it/guida_utente#voce");
        expect(link).toHaveAttribute("target", "_blank");
        expect(link).toHaveAttribute("rel", "noopener noreferrer");
        await waitFor(() => expect(spoken).toContain("La guida è su. Buona lettura!"));
        expect(spoken.some((text) => /https?:|www\./i.test(text))).toBe(false);
    });
});
