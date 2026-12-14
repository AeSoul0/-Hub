/**
 * @file frontend/tests/nucleoTop.test.tsx
 * @description The Nucleo's header says the engine's state as asked (roadmap
 * point 3): "Engine Online", "Engine Offline", in both languages.
 */
import { render, screen } from "@testing-library/react";
import React from "react";
import { describe, expect, it, vi } from "vitest";

import NucleoTop from "@/components/nucleo/NucleoTop";
import type { ConnectionState } from "@/lib/api/events";
import { chooseLanguage } from "@/lib/i18n";

function top(connection: ConnectionState) {
    return render(
        <NucleoTop
            showChat
            showEvents
            onToggleChat={vi.fn()}
            onToggleEvents={vi.fn()}
            connection={connection}
            running={0}
            halted={false}
            confirmStop={false}
            onStopAll={vi.fn()}
            onResume={vi.fn()}
            budget={null}
        />
    );
}

describe("The engine's state in the header", () => {
    it.each(["en", "it"] as const)("says Engine Online and Engine Offline (%s)", (language) => {
        chooseLanguage(language);
        const { rerender, unmount } = top("live");
        const state = screen.getByTestId("engine-state");
        expect(state).toHaveTextContent(/^Engine Online$/);
        expect(state.querySelector("[data-state]")).toHaveAttribute("data-state", "live");

        rerender(
            <NucleoTop
                showChat
                showEvents
                onToggleChat={vi.fn()}
                onToggleEvents={vi.fn()}
                connection="offline"
                running={0}
                halted={false}
                confirmStop={false}
                onStopAll={vi.fn()}
                onResume={vi.fn()}
                budget={null}
            />
        );
        expect(screen.getByTestId("engine-state")).toHaveTextContent(/^Engine Offline$/);
        unmount();
    });

    it("is neither online nor offline while it connects", () => {
        chooseLanguage("en");
        top("connecting");
        expect(screen.getByTestId("engine-state")).toHaveTextContent("Engine…");
    });
});
