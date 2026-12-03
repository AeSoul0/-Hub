/**
 * @file frontend/vitest.config.mts
 * @description Vitest configuration: jsdom, the setup file, the `@` alias of
 * src/, and the coverage threshold (Z10).
 */
import { fileURLToPath } from "node:url";

import { defineConfig } from "vitest/config";

export default defineConfig({
    resolve: {
        alias: {
            "@": fileURLToPath(new URL("./src", import.meta.url)),
        },
    },
    test: {
        environment: "jsdom",
        setupFiles: ["./tests/setup.ts"],
        include: ["tests/**/*.test.{ts,tsx}"],
        // Node 25+ has its own localStorage, which hides jsdom's; tests use
        // jsdom's, like the browser (R1, Node 26 in CI).
        execArgv: ["--no-experimental-webstorage"],
        // Z10 (ADR-078): `npm run test:coverage` fails under 75% of the
        // source covered, on every measure. The CI runs it.
        coverage: {
            provider: "v8",
            include: ["src/**"],
            reporter: ["text-summary", "json-summary"],
            thresholds: { lines: 75, statements: 75, branches: 75, functions: 75 },
        },
    },
});
