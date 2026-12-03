/**
 * @file frontend/tests/setup.ts
 * @description Vitest setup: jest-dom matchers, cleanup after each test and
 * zero warnings (Z10): a test that writes to console.error or console.warn
 * without expecting it fails. A test that expects one spies on the console
 * itself.
 */
import "@testing-library/jest-dom/vitest";

import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";

import { resetInterface } from "@/lib/i18n";
import { forgetNucleo } from "@/lib/nucleo/keep";

// jsdom has no 2D canvas: like a browser without one, getContext gives null
// (the sky and the orb then draw nothing), instead of jsdom's error.
HTMLCanvasElement.prototype.getContext = (() => null) as HTMLCanvasElement["getContext"];

let unexpected: string[] = [];

beforeEach(() => {
    unexpected = [];
    for (const level of ["error", "warn"] as const) {
        vi.spyOn(console, level).mockImplementation((...args: unknown[]) => {
            unexpected.push(`console.${level}: ${args.map(String).join(" ")}`);
        });
    }
});

afterEach(() => {
    const said = unexpected;
    cleanup();
    // Each test starts in English, with no interface state from the backend.
    window.localStorage.clear();
    window.sessionStorage.clear();
    resetInterface();
    // The Nucleo kept nothing from the test before.
    forgetNucleo();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    vi.useRealTimers();
    if (said.length) {
        throw new Error(`The test wrote to the console:\n${said.join("\n").slice(0, 2000)}`);
    }
});
