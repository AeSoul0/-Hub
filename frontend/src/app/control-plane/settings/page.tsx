/**
 * @file frontend/src/app/control-plane/settings/page.tsx
 * @description Settings (M12, F4): the interface language and the voice
 * language notice (ADR-034), keys, the LLM of each role with its
 * fallbacks, default models and the local server, prices, budget and
 * limits, and the engine's tuning, in the Nucleo's style. The ChatGPT and
 * Claude plans can stand in for an API key (ADR-092, ADR-100). Changes apply
 * without a restart: the next run uses them, a run already going keeps what
 * it started with. Keys are shown only as set or not set.
 */
"use client";

import Link from "next/link";
import React, { useCallback, useMemo, useState } from "react";

import AppListEditor from "@/components/control-plane/AppListEditor";
import AISubSection from "@/components/control-plane/AISubSection";
import styles from "@/components/control-plane/control.module.css";
import { FieldError } from "@/components/control-plane/FieldError";
import DesktopKeys, { useKeyStore } from "@/components/control-plane/DesktopKeys";
import ProviderLimitsCard from "@/components/control-plane/ProviderLimitsCard";
import RoleEditor from "@/components/control-plane/RoleEditor";
import SectionLinks from "@/components/control-plane/SectionLinks";
import SettingsForm from "@/components/control-plane/SettingsForm";
import { TEXT } from "@/components/control-plane/settingsPageText";
import {
    IssueList,
    PriceTable,
    SecretList,
    type CatalogPrices,
    type PriceRows,
} from "@/components/control-plane/SettingsPanels";
import Badge from "@/components/ui/Badge";
import Card from "@/components/ui/Card";
import { Check } from "@/components/ui/Field";
import { LoadError, Loading } from "@/components/ui/LoadState";
import {
    mergePrices,
    useProviderModels,
    useSettings,
    type SettingChanges,
    type SettingField,
} from "@/lib/api/settings";
import { LANGS, chooseLanguage, chooseVoiceWarning, useLanguage, type Lang } from "@/lib/i18n";

// Roadmap point 5: what a message written while Aurora works does.
const BUSY_FIELDS = ["AEHUB_BUSY_MESSAGES"];

const DEFAULT_MODELS = [
    "OPENAI_MODEL",
    "AEHUB_CHECKER_MODEL",
    "AEHUB_MODEL_EFFORT",
    "AEHUB_FORCE_ROLE",
    "AEHUB_LOCAL_BASE_URL",
];
// Written by the role editor, the price table and the app list; editable as JSON under "advanced".
const JSON_FIELDS = ["AEHUB_MODEL_ROLES", "AEHUB_MODEL_PRICES", "AEHUB_APPS"];

export default function SettingsPage() {
    const lang = useLanguage();
    const t = TEXT[lang];
    const { view, error, refresh, save } = useSettings();
    const desktop = useKeyStore();
    const [errors, setErrors] = useState<Record<string, string>>({});
    const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
    const [busy, setBusy] = useState(false);
    const { models: catalog } = useProviderModels(["openrouter"]);

    const catalogPrices: CatalogPrices = useMemo(
        () =>
            Object.fromEntries(
                (catalog.openrouter ?? [])
                    .filter((model) => model.price)
                    .map((model) => [model.id, model.price as { input: number; output: number }])
            ),
        [catalog.openrouter]
    );

    const apply = async (changes: SettingChanges, done?: string) => {
        if (Object.keys(changes).length === 0) {
            return;
        }
        setBusy(true);
        const outcome = await save(changes);
        setBusy(false);
        setErrors(outcome.errors);
        setNotice(
            outcome.ok
                ? { ok: true, text: done ?? TEXT[lang].saved }
                : { ok: false, text: outcome.message ?? TEXT[lang].notSaved }
        );
    };

    // A connected or disconnected plan changes the providers the role editor offers.
    const refreshView = useCallback(() => void refresh(), [refresh]);

    const switchLanguage = (next: Lang) => {
        // The pages switch at once; the backend keeps the choice for Aurora and every browser.
        chooseLanguage(next);
        void apply({ AEHUB_UI_LANGUAGE: next }, TEXT[next].languageSaved);
    };

    const switchNotice = (enabled: boolean) => {
        chooseVoiceWarning(enabled);
        void apply(
            { AEHUB_VOICE_LANGUAGE_WARNING: enabled ? "on" : "off" },
            enabled ? t.noticeOn : t.noticeOff
        );
    };

    if (!view) {
        return (
            <main className={styles.page}>
                {error ? (
                    <LoadError error={error} onRetry={() => void refresh()} />
                ) : (
                    <Loading>{t.loading}</Loading>
                )}
            </main>
        );
    }

    const version = view.settings
        .map((field) => `${field.name}=${field.value}:${field.source}`)
        .join("|");
    const pricesJson =
        view.settings.find((field) => field.name === "AEHUB_MODEL_PRICES")?.value ?? "";
    const pick = (names: string[]) =>
        names
            .map((name) => view.settings.find((field) => field.name === name))
            .filter((field): field is SettingField => Boolean(field));
    const group = (name: SettingField["group"]) =>
        view.settings.filter((field) => field.group === name && !JSON_FIELDS.includes(field.name));
    const valueOf = (name: string) => view.settings.find((field) => field.name === name)?.value;
    const noticeOn = (valueOf("AEHUB_VOICE_LANGUAGE_WARNING") ?? "on") !== "off";

    return (
        <main className={styles.page}>
            <div className={styles.head}>
                <h1 className={styles.title}>{t.title}</h1>
                {!view.onboarding.completed && (
                    <Link href="/control-plane/setup" className={styles.link}>
                        {t.firstRun}
                    </Link>
                )}
                <div className={styles.headEnd}>
                    <Badge tone={view.ready ? "ok" : "bad"}>
                        {view.ready ? t.ready : t.blocked}
                    </Badge>
                </div>
            </div>

            <SectionLinks
                links={{
                    language: t.language,
                    providers: t.providers,
                    budget: t.limits,
                    workspace: t.workspace,
                    advanced: t.advancedLink,
                }}
            />

            {notice && (
                <p className={notice.ok ? styles.muted : styles.error} role="status">
                    {notice.text}
                </p>
            )}

            <Card as="section" id="language" aria-label={t.language}>
                <h2 className={styles.h2}>{t.language}</h2>
                <p className={styles.help}>{t.languageHelp}</p>
                <div className={styles.row} role="radiogroup" aria-label={t.language}>
                    {LANGS.map((option) => (
                        <Check key={option.value} lang={option.value}>
                            <input
                                type="radio"
                                name="interface-language"
                                checked={lang === option.value}
                                disabled={busy}
                                onChange={() => switchLanguage(option.value)}
                            />
                            {option.label}
                        </Check>
                    ))}
                </div>
                <FieldError errors={errors} name="AEHUB_UI_LANGUAGE" />
                <Check>
                    <input
                        type="checkbox"
                        checked={noticeOn}
                        disabled={busy}
                        onChange={(event) => switchNotice(event.target.checked)}
                    />
                    {t.voiceNotice}
                </Check>
                <FieldError errors={errors} name="AEHUB_VOICE_LANGUAGE_WARNING" />
                <p className={styles.help}>{t.voiceNoticeHelp}</p>
            </Card>

            <section className={styles.section}>
                <h2 className={styles.h2}>{t.check}</h2>
                <IssueList issues={view.issues} />
            </section>

            <Card as="section" id="providers">
                <h2 className={styles.h2}>{t.keys}</h2>
                <SecretList secrets={view.secrets} desktop={desktop} />
                {desktop && <DesktopKeys secrets={view.secrets} onSaved={() => void refresh()} />}
            </Card>
            <AISubSection onChange={refreshView} />
            <ProviderLimitsCard />

            <section className={styles.section}>
                <h2 className={styles.h2}>{t.roles}</h2>
                <RoleEditor
                    key={version}
                    view={view}
                    busy={busy}
                    onSave={(changes) => void apply(changes)}
                    error={errors.routing}
                />
            </section>

            <Card as="section">
                <h2 className={styles.h2}>{t.defaults}</h2>
                <SettingsForm
                    key={version}
                    fields={pick(DEFAULT_MODELS)}
                    errors={errors}
                    busy={busy}
                    onSave={(changes) => void apply(changes)}
                />
            </Card>

            <Card as="section">
                <h2 className={styles.h2}>{t.prices}</h2>
                <p className={styles.help}>{t.pricesHelp}</p>
                <PriceTable
                    key={version}
                    models={view.models}
                    pricesJson={pricesJson}
                    busy={busy}
                    catalog={catalogPrices}
                    onSave={(rows: PriceRows) =>
                        void apply({ AEHUB_MODEL_PRICES: mergePrices(pricesJson, rows) })
                    }
                />
                {errors.AEHUB_MODEL_PRICES && (
                    <p className={styles.error}>{errors.AEHUB_MODEL_PRICES}</p>
                )}
                <SettingsForm
                    key={`p-${version}`}
                    fields={group("prices")}
                    errors={errors}
                    busy={busy}
                    onSave={(changes) => void apply(changes)}
                />
            </Card>

            <Card as="section" id="budget">
                <h2 className={styles.h2}>{t.limits}</h2>
                <SettingsForm
                    key={version}
                    fields={group("limits").filter(
                        (field) => !field.name.startsWith("AEHUB_ATTACHMENTS_")
                    )}
                    errors={errors}
                    busy={busy}
                    onSave={(changes) => void apply(changes)}
                />
            </Card>

            <Card as="section" aria-label={t.attachments}>
                <h2 className={styles.h2}>{t.attachments}</h2>
                <SettingsForm
                    key={version}
                    fields={group("limits").filter((field) =>
                        field.name.startsWith("AEHUB_ATTACHMENTS_")
                    )}
                    errors={errors}
                    busy={busy}
                    onSave={(changes) => void apply(changes)}
                />
            </Card>

            <Card as="section" aria-label={t.busyMessages}>
                <h2 className={styles.h2}>{t.busyMessages}</h2>
                <SettingsForm
                    key={version}
                    fields={pick(BUSY_FIELDS)}
                    errors={errors}
                    busy={busy}
                    onSave={(changes) => void apply(changes)}
                />
            </Card>

            <Card as="section">
                <h2 className={styles.h2}>{t.engine}</h2>
                <SettingsForm
                    key={version}
                    fields={group("engine")}
                    errors={errors}
                    busy={busy}
                    onSave={(changes) => void apply(changes)}
                />
            </Card>

            <Card as="section" aria-label={t.apps}>
                <h2 className={styles.h2}>{t.apps}</h2>
                <p className={styles.help}>{t.appsHelp}</p>
                <AppListEditor
                    key={`a-${version}`}
                    value={valueOf("AEHUB_APPS")}
                    busy={busy}
                    error={errors.AEHUB_APPS}
                    onSave={(json) => void apply({ AEHUB_APPS: json })}
                />
            </Card>

            <Card as="section" id="workspace">
                <h2 className={styles.h2}>{t.workspace}</h2>
                <p className={styles.muted}>
                    <span className={styles.mono}>{view.workspace.path}</span>{" "}
                    <Badge tone={view.workspace.exists ? "ok" : "bad"}>
                        {view.workspace.exists ? t.exists : t.missing}
                    </Badge>
                </p>
                <p className={styles.help}>
                    {t.workspaceHelp}{" "}
                    <code className={styles.mono}>python scripts/aehub.py setup</code>.
                </p>
            </Card>

            <Card as="details" id="advanced" className={styles.details}>
                <summary>{t.advanced}</summary>
                <SettingsForm
                    key={`j-${version}`}
                    fields={pick(JSON_FIELDS)}
                    errors={errors}
                    busy={busy}
                    onSave={(changes) => void apply(changes)}
                />
            </Card>
        </main>
    );
}
