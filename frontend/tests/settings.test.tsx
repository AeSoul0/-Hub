/**
 * @file frontend/tests/settings.test.tsx
 * @description Tests of IMPOSTAZIONI: SettingsForm, panels, role chains, RoleEditor and SettingsPage.
 */
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import SettingsPage from "@/app/control-plane/settings/page";
import SetupPage from "@/app/control-plane/setup/page";
import RoleEditor from "@/components/control-plane/RoleEditor";
import SettingsForm, { decimalPoint } from "@/components/control-plane/SettingsForm";
import { IssueList, PriceTable, SecretList } from "@/components/control-plane/SettingsPanels";
import { ApiError, putJson } from "@/lib/api/client";
import {
    mergePrices,
    type RoleName,
    type SettingField,
    type SettingsView,
} from "@/lib/api/settings";
import {
    criticConflicts,
    emptyRoles,
    issueText,
    parseTarget,
    rolesJson,
    type Chains,
} from "@/lib/nucleo/models";

import { stubFetch, providers } from "./helpers";

import { chooseLanguage } from "@/lib/i18n";

// These tests read the Italian interface; interface.test.tsx covers the English default.
beforeEach(() => chooseLanguage("it"));

vi.mock("next/link", () => ({
    default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => (
        <a href={href} {...rest}>
            {children}
        </a>
    ),
}));

function field(overrides: Partial<SettingField> = {}): SettingField {
    return {
        name: "AEHUB_RUN_MAX_COST",
        group: "limits",
        label: "Maximum cost of one run (USD)",
        kind: "number",
        help: "The run stops when it reaches this cost.",
        default: "2.0",
        value: "2.0",
        source: "default",
        options: [],
        ...overrides,
    };
}

const DEFAULT_ROLES: SettingsView["roles"] = {
    architect: { chain: ["openai:gpt-5.5"], custom: false },
    research: { chain: ["openai:gpt-5.5"], custom: false },
    critic: { chain: ["openai:gpt-5.5-critic"], custom: false },
    fast_worker: { chain: ["openai:gpt-5.5"], custom: false },
    triage: { chain: ["openai:gpt-5.5"], custom: false },
};

export function view(overrides: Partial<SettingsView> = {}): SettingsView {
    return {
        settings: [
            field({
                name: "OPENAI_MODEL",
                group: "models",
                label: "Worker model",
                kind: "text",
                value: "gpt-5.5",
            }),
            field({
                name: "AEHUB_CHECKER_MODEL",
                group: "models",
                label: "Critic model",
                kind: "text",
                value: "",
            }),
            field({
                name: "AEHUB_MODEL_ROLES",
                group: "models",
                label: "Role routing",
                kind: "roles",
                value: "",
            }),
            field({
                name: "AEHUB_FORCE_ROLE",
                group: "models",
                label: "Forced role",
                kind: "choice",
                default: "",
                value: "",
                options: ["architect", "research", "fast_worker", "triage"],
            }),
            field({
                name: "AEHUB_MODEL_PRICES",
                group: "prices",
                label: "Model prices",
                kind: "prices",
                value: "",
            }),
            field({ name: "AEHUB_MONTHLY_BUDGET", label: "Monthly budget (USD)", value: "30.0" }),
            field(),
            field({
                name: "AEHUB_BUDGET_WARNING_RATIO",
                label: "Budget warning threshold",
                kind: "ratio",
                value: "0.8",
            }),
            field({
                name: "AEHUB_MODEL_EFFORT",
                group: "models",
                label: "Model effort",
                kind: "choice",
                default: "",
                value: "",
                options: ["auto", "low", "medium", "high", "xhigh", "max"],
            }),
            field({
                name: "AEHUB_TERSE_STYLE",
                group: "engine",
                label: "Terse style",
                kind: "choice",
                default: "on",
                value: "on",
                options: ["on", "off"],
            }),
            field({
                name: "AEHUB_RUN_TIMEOUT_SECONDS",
                label: "Run timeout",
                value: "900",
                default: "900",
            }),
            field({
                name: "AEHUB_BREAKER_THRESHOLD",
                group: "engine",
                label: "Failures",
                kind: "integer",
                value: "3",
                default: "3",
            }),
        ],
        secrets: [
            {
                name: "OPENAI_API_KEY",
                label: "OpenAI API key",
                used_for: "models with the openai provider",
                configured: true,
            },
            {
                name: "OPENROUTER_API_KEY",
                label: "OpenRouter API key",
                used_for: "models with the openrouter provider",
                configured: false,
            },
        ],
        issues: [],
        models: [{ model: "gpt-5.5", providers: ["openai"], roles: ["architect"], priced: false }],
        roles: DEFAULT_ROLES,
        providers: providers({
            openai: { key: true, needs_key: true },
            openrouter: { key: false, needs_key: true },
            local: { key: false, needs_key: false, base_url: "http://localhost:11434/v1" },
        }),
        workspace: { path: "/app/workspace", exists: true },
        ready: true,
        onboarding: { completed: false, completed_at: null },
        ...overrides,
    };
}

const CATALOG = {
    "GET /api/settings/provider-models/openai": () => ({
        status: 200,
        body: { provider: "openai", models: [] },
    }),
    "GET /api/settings/provider-models/openrouter": () => ({
        status: 200,
        body: {
            provider: "openrouter",
            models: [
                {
                    id: "anthropic/claude-sonnet-5.5",
                    name: "Claude Sonnet 5.5",
                    context: 200000,
                    price: { input: 3, output: 15 },
                },
            ],
        },
    }),
    "GET /api/settings/provider-models/local": () => ({
        status: 503,
        body: { detail: "not reachable" },
    }),
    "GET /api/desktop": () => ({ status: 200, body: { desktop: false, keyring: false } }),
};

describe("SettingsForm", () => {
    it("saves only what changed and shows where each value comes from", () => {
        const onSave = vi.fn();
        render(
            <SettingsForm
                fields={[
                    field(),
                    field({
                        name: "AEHUB_MONTHLY_BUDGET",
                        label: "Monthly budget",
                        value: "30",
                        source: "environment",
                    }),
                ]}
                errors={{}}
                busy={false}
                onSave={onSave}
            />
        );

        expect(screen.getByText("predefinito")).toBeInTheDocument();
        expect(screen.getByText("da backend/.env")).toBeInTheDocument();

        const save = screen.getByRole("button", { name: "Salva" });
        expect(save).toBeDisabled();

        fireEvent.change(screen.getByLabelText("Costo massimo di una run (USD)"), {
            target: { value: "0.5" },
        });
        fireEvent.click(save);

        expect(onSave).toHaveBeenCalledWith({ AEHUB_RUN_MAX_COST: "0.5" });
    });

    it("resets a stored value, shows field errors and offers the choices", () => {
        const onSave = vi.fn();
        render(
            <SettingsForm
                fields={[
                    field({ value: "0.5", source: "database" }),
                    view().settings.find(
                        (entry) => entry.name === "AEHUB_FORCE_ROLE"
                    ) as SettingField,
                ]}
                errors={{ AEHUB_RUN_MAX_COST: "Enter a number." }}
                busy={false}
                onSave={onSave}
            />
        );

        expect(screen.getByText("Enter a number.")).toBeInTheDocument();
        expect(screen.getByLabelText("Costo massimo di una run (USD)")).toHaveAttribute(
            "aria-invalid",
            "true"
        );

        const role = screen.getByLabelText("Usa sempre lo stesso ruolo");
        expect(
            within(role).getByRole("option", { name: "per regole (consigliato)" })
        ).toBeInTheDocument();
        // The options in words; the value saved stays the role's id.
        expect(within(role).getByRole("option", { name: "Fast Worker" })).toHaveValue(
            "fast_worker"
        );
        fireEvent.change(role, { target: { value: "research" } });

        fireEvent.click(
            screen.getByRole("button", { name: "Ripristina Costo massimo di una run (USD)" })
        );
        expect(onSave).toHaveBeenCalledWith({ AEHUB_RUN_MAX_COST: null });

        fireEvent.click(screen.getByRole("button", { name: "Salva" }));
        expect(onSave).toHaveBeenLastCalledWith({ AEHUB_FORCE_ROLE: "research" });
    });
});

describe("a decimal comma (roadmap point 14)", () => {
    it("is sent as a point for numbers and shares, and left alone elsewhere", () => {
        expect(decimalPoint({ kind: "ratio" }, "0,9")).toBe("0.9");
        expect(decimalPoint({ kind: "number" }, " 2,5 ")).toBe("2.5");
        expect(decimalPoint({ kind: "number" }, "2.5")).toBe("2.5");
        expect(decimalPoint({ kind: "number" }, "1,2,3")).toBe("1,2,3");
        // A price pair is "input,output": its comma is the separator.
        expect(decimalPoint({ kind: "price_pair" }, "15,60")).toBe("15,60");
        expect(decimalPoint({ kind: "integer" }, "3,5")).toBe("3,5");
    });

    it("saves 0,9 typed on an Italian keyboard as 0.9", () => {
        const onSave = vi.fn();
        render(
            <SettingsForm
                fields={[
                    view().settings.find(
                        (entry) => entry.name === "AEHUB_BUDGET_WARNING_RATIO"
                    ) as SettingField,
                ]}
                errors={{}}
                busy={false}
                onSave={onSave}
            />
        );
        fireEvent.change(
            screen.getByLabelText("Avvisami quando ho speso questa parte del budget"),
            { target: { value: "0,9" } }
        );
        fireEvent.click(screen.getByRole("button", { name: "Salva" }));
        expect(onSave).toHaveBeenCalledWith({ AEHUB_BUDGET_WARNING_RATIO: "0.9" });
    });
});

describe("configuration issues in Italian", () => {
    it("builds the sentence from the code and its values", () => {
        expect(
            issueText({
                code: "voice_disabled",
                message: "Voice is off (AEHUB_VOICE=off).",
                params: {},
            })
        ).toBe("La voce è spenta (AEHUB_VOICE=off).");
        expect(
            issueText({
                code: "voice_disabled",
                message: "Voice needs piper.",
                params: { packages: "piper, faster_whisper" },
            })
        ).toBe("La voce ha bisogno di piper, faster_whisper: installa i requisiti del backend.");
        expect(
            issueText({
                code: "provider_key_missing",
                message: "The openai provider…",
                params: { provider: "openai", roles: "architect, critic", key: "OPENAI_API_KEY" },
            })
        ).toMatch(
            /^Il provider openai serve a architect, critic, ma manca la chiave OPENAI_API_KEY\./
        );
    });

    it("keeps the backend text for an unknown code or without values", () => {
        expect(issueText({ code: "something_new", message: "Something new.", params: {} })).toBe(
            "Something new."
        );
        expect(
            issueText({ code: "voice_disabled", message: "Voice is off (AEHUB_VOICE=off)." })
        ).toBe("Voice is off (AEHUB_VOICE=off).");
    });
});

describe("Settings panels", () => {
    it("lists blocking issues first", () => {
        render(
            <IssueList
                issues={[
                    {
                        code: "voice_disabled",
                        severity: "info",
                        message: "Voice input is off.",
                        setting: null,
                        params: {},
                    },
                    {
                        code: "routing_invalid",
                        severity: "error",
                        message: "Model roles are not valid: Critic equals Worker.",
                        setting: null,
                        params: { error: "Critic equals Worker." },
                    },
                ]}
            />
        );

        const items = screen.getAllByRole("listitem");
        expect(items[0]).toHaveTextContent("blocca le run");
        expect(items[0]).toHaveTextContent("Critic equals Worker.");
    });

    it("shows whether a key is set, never a value, and how to add one", () => {
        render(<SecretList secrets={view().secrets} />);

        const [openai, openrouter] = screen.getAllByRole("listitem");
        expect(openai).toHaveTextContent("OpenAI");
        expect(openai).toHaveTextContent("impostata");
        expect(openrouter).toHaveTextContent("mancante");
        expect(screen.getByText("python scripts/aehub.py setup")).toBeInTheDocument();
    });

    it("shows automatic prices and persists only manual overrides", () => {
        const onSave = vi.fn();
        render(
            <PriceTable
                models={[
                    {
                        model: "worker-model",
                        providers: ["openai"],
                        roles: ["triage"],
                        priced: false,
                    },
                    {
                        model: "anthropic/claude-sonnet-5.5",
                        providers: ["openrouter"],
                        roles: ["critic"],
                        priced: true,
                        catalog_price: { input: 3, output: 15 },
                    },
                ]}
                pricesJson={JSON.stringify({ "old-model": { input: 1, output: 2 } })}
                busy={false}
                onSave={onSave}
            />
        );

        fireEvent.change(screen.getByLabelText("Prezzo input di worker-model"), {
            target: { value: "1.25" },
        });
        fireEvent.change(screen.getByLabelText("Prezzo output di worker-model"), {
            target: { value: "10" },
        });
        const automatic = screen.getByLabelText("Prezzo output di anthropic/claude-sonnet-5.5");
        expect(automatic).toHaveAttribute("placeholder", "15");
        expect(automatic).toHaveValue("");
        fireEvent.click(screen.getByRole("button", { name: "Salva i prezzi" }));

        const rows = onSave.mock.calls[0][0];
        expect(
            JSON.parse(mergePrices(JSON.stringify({ "old-model": { input: 1, output: 2 } }), rows))
        ).toEqual({
            "old-model": { input: 1, output: 2 },
            "worker-model": { input: 1.25, output: 10 },
        });
        // Empty rows add nothing.
        expect(mergePrices("", { x: { input: "", output: "" } })).toBe("{}");
        expect(mergePrices('{"x":{"input":1,"output":2}}', { x: { input: "", output: "" } })).toBe(
            "{}"
        );
    });
});

describe("role chains", () => {
    const chains = (overrides: Partial<Record<RoleName, string[]>> = {}): Chains =>
        Object.fromEntries(
            Object.entries({
                ...Object.fromEntries(Object.entries(DEFAULT_ROLES).map(([r, v]) => [r, v.chain])),
                ...overrides,
            }).map(([role, labels]) => [role, (labels as string[]).map(parseTarget)])
        ) as Chains;

    it("writes only the custom roles and finds a Critic shared with a worker", () => {
        const custom = {
            architect: false,
            research: false,
            critic: true,
            fast_worker: false,
            triage: true,
        };
        const current = chains({
            critic: ["openrouter:anthropic/claude-sonnet-5.5"],
            triage: ["local:llama3.3", "openai:gpt-5.5-mini"],
        });

        expect(JSON.parse(rolesJson(current, custom))).toEqual({
            critic: ["openrouter:anthropic/claude-sonnet-5.5"],
            triage: ["local:llama3.3", "openai:gpt-5.5-mini"],
        });
        expect(rolesJson(current, { ...custom, critic: false, triage: false })).toBe("");
        expect(criticConflicts(current)).toEqual([]);

        const clash = chains({ critic: ["openrouter:gpt-5.5"] });
        expect(criticConflicts(clash).map((entry) => entry.role)).toEqual([
            "architect",
            "research",
            "fast_worker",
            "triage",
        ]);
        expect(emptyRoles(chains({ triage: [] }), { ...custom })).toEqual(["triage"]);
        expect(parseTarget("openrouter:meta/llama:free")).toEqual({
            provider: "openrouter",
            model: "meta/llama:free",
        });
    });
});

describe("RoleEditor", () => {
    it("customises the Critic, refuses a shared model, saves the chain", async () => {
        stubFetch(CATALOG);
        const onSave = vi.fn();
        render(<RoleEditor view={view()} busy={false} onSave={onSave} />);

        const critic = screen.getByRole("region", { name: "Critic · supervisore" });
        expect(within(critic).getByText("predefinito")).toBeInTheDocument();
        expect(within(critic).getByLabelText("Modello 1 di Critic · supervisore")).toBeDisabled();
        expect(screen.getByRole("button", { name: "Salva i modelli" })).toBeDisabled();

        fireEvent.click(within(critic).getByRole("button", { name: "Personalizza" }));
        const model = within(critic).getByLabelText("Modello 1 di Critic · supervisore");
        fireEvent.change(model, { target: { value: "gpt-5.5" } });

        expect(screen.getByRole("alert")).toHaveTextContent("gpt-5.5 è anche in Architect");
        expect(screen.getByRole("button", { name: "Salva i modelli" })).toBeDisabled();

        fireEvent.change(within(critic).getByLabelText("Provider 1 di Critic · supervisore"), {
            target: { value: "openrouter" },
        });
        fireEvent.change(model, { target: { value: "anthropic/claude-sonnet-5.5" } });
        fireEvent.click(within(critic).getByRole("button", { name: "+ modello di riserva" }));
        // A fallback starts on the provider of the row above.
        const provider2 = within(critic).getByLabelText("Provider 2 di Critic · supervisore");
        expect(provider2).toHaveValue("openrouter");
        fireEvent.change(provider2, { target: { value: "openai" } });
        fireEvent.change(within(critic).getByLabelText("Modello 2 di Critic · supervisore"), {
            target: { value: "gpt-5.5-critic" },
        });
        fireEvent.click(within(critic).getByRole("button", { name: "Sposta su gpt-5.5-critic" }));

        expect(within(critic).getByText("Manca la chiave di OpenRouter.")).toBeInTheDocument();
        await waitFor(() =>
            expect(
                document.querySelector(
                    '#models-openrouter option[value="anthropic/claude-sonnet-5.5"]'
                )
            ).not.toBeNull()
        );

        fireEvent.click(screen.getByRole("button", { name: "Salva i modelli" }));
        expect(onSave).toHaveBeenCalledWith({
            AEHUB_MODEL_ROLES: JSON.stringify({
                critic: ["openai:gpt-5.5-critic", "openrouter:anthropic/claude-sonnet-5.5"],
            }),
        });
    });

    it("goes back to the default by saving no routing", () => {
        stubFetch(CATALOG);
        const onSave = vi.fn();
        const custom = view({
            roles: { ...DEFAULT_ROLES, triage: { chain: ["local:llama3.3"], custom: true } },
            settings: view().settings.map((entry) =>
                entry.name === "AEHUB_MODEL_ROLES"
                    ? { ...entry, value: '{"triage": ["local:llama3.3"]}', source: "database" }
                    : entry
            ),
        });
        render(<RoleEditor view={custom} busy={false} onSave={onSave} />);

        const triage = screen.getByRole("region", { name: "Triage" });
        expect(within(triage).getByText("personalizzato")).toBeInTheDocument();
        fireEvent.click(within(triage).getByRole("button", { name: "torna al predefinito" }));
        fireEvent.click(screen.getByRole("button", { name: "Salva i modelli" }));

        expect(onSave).toHaveBeenCalledWith({ AEHUB_MODEL_ROLES: null });
    });

    it("offers Groq, Anthropic and Gemini only once their key is set", () => {
        stubFetch({
            ...CATALOG,
            "GET /api/settings/provider-models/groq": () => ({
                status: 200,
                body: { provider: "groq", models: [] },
            }),
        });
        const providers = {
            ...view().providers,
            groq: { key: true, needs_key: true },
            anthropic: { key: false, needs_key: true },
            google: { key: false, needs_key: true },
        };
        render(<RoleEditor view={view({ providers })} busy={false} onSave={vi.fn()} />);

        const critic = screen.getByRole("region", { name: "Critic · supervisore" });
        fireEvent.click(within(critic).getByRole("button", { name: "Personalizza" }));
        const options = within(within(critic).getByLabelText("Provider 1 di Critic · supervisore"))
            .getAllByRole("option")
            .map((option) => option.textContent);

        // The menu groups its providers (keys first, the local server last);
        // the options read in that order.
        expect(options).toEqual(["OpenAI", "OpenRouter", "Groq", "Server locale"]);
    });

    it("keeps a newer provider a saved chain already uses", () => {
        stubFetch(CATALOG);
        const custom = view({
            roles: {
                ...DEFAULT_ROLES,
                triage: { chain: ["anthropic:claude-haiku"], custom: true },
            },
        });
        render(<RoleEditor view={custom} busy={false} onSave={vi.fn()} />);

        expect(screen.getByLabelText("Provider 1 di Triage")).toHaveValue("anthropic");
    });
});

describe("SettingsPage", () => {
    it("shows every section and saves an engine setting", async () => {
        let current = view({
            onboarding: { completed: true, completed_at: "2026-10-26T10:00:00Z" },
        });
        const fetch = stubFetch({
            ...CATALOG,
            "GET /api/settings": () => ({ status: 200, body: current }),
            "PUT /api/settings": () => {
                current = view({
                    onboarding: { completed: true, completed_at: "2026-10-26T10:00:00Z" },
                    settings: current.settings.map((entry) =>
                        entry.name === "AEHUB_BREAKER_THRESHOLD"
                            ? { ...entry, value: "2", source: "database" }
                            : entry
                    ),
                });
                return { status: 200, body: current };
            },
        });

        render(<SettingsPage />);

        expect(await screen.findByText("IMPOSTAZIONI")).toBeInTheDocument();
        for (const title of [
            "Chiavi dei servizi AI",
            "Quale modello fa cosa",
            "Come risponde Aurora",
            "Spesa",
            "Prezzi dei modelli",
            "Allegati dei messaggi",
            "Messaggi scritti mentre Aurora lavora",
            "Cartella di lavoro",
        ]) {
            expect(screen.getByRole("heading", { name: title })).toBeInTheDocument();
        }
        expect(screen.getByRole("region", { name: "Fast Worker" })).toBeInTheDocument();

        // The everyday settings in their sections, the technical ones under Avanzate.
        const answers = screen.getByRole("region", { name: "Come risponde Aurora" });
        expect(within(answers).getByLabelText("Quanto ragionano i modelli")).toBeInTheDocument();
        expect(within(answers).getByLabelText("Risposte brevi e dirette")).toHaveDisplayValue(
            "attivo"
        );
        const spending = screen.getByRole("region", { name: "Spesa" });
        expect(within(spending).getByLabelText("Budget mensile (USD)")).toBeInTheDocument();
        expect(
            within(spending).queryByLabelText("Tempo massimo di lavoro di una run (secondi)")
        ).not.toBeInTheDocument();
        const advanced = screen.getByText("AVANZATE").closest("details") as HTMLElement;
        expect(advanced).not.toHaveAttribute("open");
        expect(
            within(advanced).getByLabelText("Tempo massimo di lavoro di una run (secondi)")
        ).toBeInTheDocument();

        const failing = within(advanced).getByRole("region", { name: "Modelli che sbagliano" });
        fireEvent.change(
            within(failing).getByLabelText("Errori di fila prima di provare il modello successivo"),
            { target: { value: "2" } }
        );
        fireEvent.click(within(failing).getByRole("button", { name: "Salva" }));

        expect(
            await screen.findByText("Salvato: la prossima run usa queste impostazioni.")
        ).toBeInTheDocument();
        const put = fetch.mock.calls.find(([, init]) => init?.method === "PUT");
        expect(JSON.parse(String(put?.[1]?.body))).toEqual({
            values: { AEHUB_BREAKER_THRESHOLD: "2" },
        });
    });
});

describe("Keys with the Windows launcher (Z5, ADR-059)", () => {
    it("offers the key form when the backend keeps keys in its encrypted vault", async () => {
        stubFetch({
            ...CATALOG,
            "GET /api/settings": () => ({
                status: 200,
                body: view({
                    onboarding: { completed: true, completed_at: "2026-10-26T10:00:00Z" },
                }),
            }),
            "GET /api/desktop": () => ({ status: 200, body: { desktop: false, keyring: true } }),
        });

        render(<SettingsPage />);

        expect(await screen.findByRole("form", { name: "Aggiungi chiavi" })).toBeInTheDocument();
        expect(screen.getByText(/Le chiavi restano al sicuro/)).toBeInTheDocument();
    });
});

describe("Settings API errors", () => {
    it("carries the per-field errors of a refused save", async () => {
        stubFetch({
            "PUT /api/settings": () => ({
                status: 422,
                body: {
                    detail: {
                        message: "Settings not saved.",
                        errors: { AEHUB_MONTHLY_BUDGET: "Enter a number." },
                    },
                },
            }),
        });

        const error = (await putJson("/api/settings", { values: {} }).catch(
            (err: unknown) => err
        )) as ApiError;

        expect(error).toBeInstanceOf(ApiError);
        expect(error.status).toBe(422);
        expect(error.message).toBe("Settings not saved.");
        expect(error.errors).toEqual({ AEHUB_MONTHLY_BUDGET: "Enter a number." });
    });
});

describe("First-run setup", () => {
    it("walks to the check, refuses while runs are blocked, then finishes", async () => {
        let current = view({
            ready: false,
            issues: [
                {
                    code: "routing_invalid",
                    severity: "error",
                    message: "Model roles are not valid: Critic equals Worker.",
                    setting: null,
                    params: { error: "Critic equals Worker." },
                },
            ],
        });

        const fetch = stubFetch({
            ...CATALOG,
            "GET /api/settings": () => ({ status: 200, body: current }),
            "PUT /api/settings": () => {
                current = view();
                return { status: 200, body: current };
            },
            "POST /api/settings/onboarding": () => {
                current = view({
                    onboarding: { completed: true, completed_at: "2026-10-23T15:00:00Z" },
                });
                return { status: 200, body: current };
            },
        });

        render(<SetupPage />);

        expect(await screen.findByText("PRIMO AVVIO")).toBeInTheDocument();
        expect(
            screen.getAllByRole("button", { name: /^\d\. / }).map((step) => step.textContent)
        ).toEqual(["1. Modello", "2. Cartelle", "3. Voce e controllo"]);
        expect(screen.getAllByText("OpenAI").length).toBeGreaterThan(0);

        // 1. The model: the Critic is set, the API accepts it, the wizard moves on.
        fireEvent.change(await screen.findByLabelText("Critic predefinito"), {
            target: { value: "critic-model" },
        });
        fireEvent.click(screen.getByRole("button", { name: "Salva e continua" }));

        // 2. The folders: a relative path is refused, a full one is saved.
        const folder = await screen.findByLabelText(
            "Un'altra cartella per gli agenti (facoltativa)"
        );
        const put = fetch.mock.calls.filter(([, init]) => init?.method === "PUT");
        expect(JSON.parse(String(put[0]?.[1]?.body))).toEqual({
            values: { AEHUB_CHECKER_MODEL: "critic-model" },
        });
        fireEvent.change(folder, { target: { value: "Documenti" } });
        expect(screen.getByRole("alert")).toHaveTextContent("percorso completo");
        expect(screen.getByRole("button", { name: "Salva e continua" })).toBeDisabled();
        fireEvent.change(folder, { target: { value: "/home/me/Documenti" } });
        fireEvent.click(screen.getByRole("button", { name: "Salva e continua" }));

        // 3. The voice and the check.
        const off = await screen.findByRole("radio", { name: "Spenta" });
        const puts = () => fetch.mock.calls.filter(([, init]) => init?.method === "PUT");
        expect(JSON.parse(String(puts()[1]?.[1]?.body))).toEqual({
            values: { AEHUB_AGENT_FOLDERS: JSON.stringify(["/home/me/Documenti"]) },
        });
        fireEvent.click(off);
        await waitFor(() => expect(puts()).toHaveLength(3));
        expect(JSON.parse(String(puts()[2]?.[1]?.body))).toEqual({
            values: { AEHUB_VOICE: "off" },
        });

        const finish = screen.getByRole("button", { name: "Finisci il primo avvio" });
        await waitFor(() => expect(finish).toBeEnabled());
        fireEvent.click(finish);

        expect(await screen.findByText("PRIMO AVVIO COMPLETATO")).toBeInTheDocument();
        expect(screen.getByRole("link", { name: "Apri il Nucleo" })).toHaveAttribute("href", "/");
    });

    it("keeps Finish disabled while an error blocks runs", async () => {
        stubFetch({
            ...CATALOG,
            "GET /api/settings": () => ({
                status: 200,
                body: view({
                    ready: false,
                    issues: [
                        {
                            code: "provider_key_missing",
                            severity: "error",
                            message: "OPENAI_API_KEY is not set.",
                            setting: null,
                            params: {
                                provider: "openai",
                                roles: "architect",
                                key: "OPENAI_API_KEY",
                            },
                        },
                    ],
                }),
            }),
        });

        render(<SetupPage />);

        fireEvent.click(await screen.findByRole("button", { name: "3. Voce e controllo" }));
        expect(screen.getByRole("button", { name: "Finisci il primo avvio" })).toBeDisabled();
        expect(screen.getByText(/manca la chiave OPENAI_API_KEY/)).toBeInTheDocument();
    });
});
