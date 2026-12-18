/**
 * @file frontend/tests/cli-plans.test.tsx
 * @description Provider-specific sign-in endpoints and controls for Gemini and Vibe.
 */
import { fireEvent, render, screen } from "@testing-library/react";
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import GeminiPlanCard from "@/components/control-plane/GeminiPlanCard";
import VibeCard from "@/components/control-plane/VibeCard";
import { chooseLanguage } from "@/lib/i18n";

import { stubFetch } from "./helpers";

beforeEach(() => chooseLanguage("en"));
afterEach(() => vi.unstubAllGlobals());

describe.each([
    { provider: "gemini-plan", Card: GeminiPlanCard, command: "agy" },
    { provider: "vibe", Card: VibeCard, command: "vibe --setup" },
])("$provider", ({ provider, Card, command }) => {
    const path = `/api/models/${provider}`;
    const status = {
        usage_page: "https://example.org/usage",
        install_page: "https://example.org/install",
        login_command: command,
    };

    it("links to installation without offering sign-in when the CLI is absent", async () => {
        stubFetch({
            [`GET ${path}`]: () => ({
                status: 200,
                body: { ...status, check: { installed: false, signed_in: false } },
            }),
        });
        render(<Card />);
        expect(await screen.findByRole("link")).toHaveAttribute("href", status.install_page);
        expect(screen.queryByRole("button", { name: "Sign in" })).toBeNull();
    });

    it("replaces the manual command with usage after a successful refresh", async () => {
        const onChange = vi.fn();
        stubFetch({
            [`GET ${path}`]: (url) => ({
                status: 200,
                body: {
                    ...status,
                    check: {
                        installed: true,
                        version: "1.0",
                        signed_in: url.searchParams.get("refresh") === "true",
                    },
                },
            }),
            [`POST ${path}/login`]: () => ({ status: 200, body: { opened: false, command } }),
        });
        render(<Card onChange={onChange} />);
        fireEvent.click(await screen.findByRole("button", { name: "Sign in" }));
        expect(await screen.findByText(command)).toBeVisible();
        expect(onChange).not.toHaveBeenCalled();
        fireEvent.click(screen.getByRole("button", { name: "Check again" }));
        expect(await screen.findByRole("link", { name: "Manage usage" })).toHaveAttribute(
            "href",
            status.usage_page
        );
        expect(onChange).toHaveBeenCalledOnce();
        expect(screen.queryByText(command)).toBeNull();
    });
});
