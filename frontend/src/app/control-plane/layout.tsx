/**
 * @file frontend/src/app/control-plane/layout.tsx
 * @description Shell of the Control Plane: session gate and navigation (M11),
 * a reminder until the first-run setup is done (M12), in the Nucleo's style
 * (F2). Tools and skills since F5, the home since F7.
 */
"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import React, { useCallback, useEffect, useState } from "react";

import AuthGate from "@/components/control-plane/AuthGate";
import common from "@/components/control-plane/control.module.css";
import styles from "@/components/control-plane/shell.module.css";
import { getJson, postJson } from "@/lib/api/client";
import type { SettingsView } from "@/lib/api/settings";
import { catalog, useText } from "@/lib/i18n";
import { forgetSession } from "@/lib/session";

// The sections in three groups, so twelve links read as three: what the
// owner works with, what the agent knows, what holds the machine together.
const GROUPS = [
    {
        key: "work" as const,
        paths: ["runs", "approvals", "tools", "skills"] as const,
    },
    {
        key: "knowledge" as const,
        paths: ["documents", "memory", "home"] as const,
    },
    {
        key: "system" as const,
        paths: ["settings", "usage", "voice", "security", "system", "guide"] as const,
    },
];

type Section = (typeof GROUPS)[number]["paths"][number];

const TEXT = catalog("layout.TEXT", {
    en: {
        sections: {
            approvals: "APPROVALS",
            runs: "RUNS",
            memory: "MEMORY",
            documents: "DOCUMENTS",
            home: "HOME",
            tools: "TOOLS",
            skills: "SKILLS",
            security: "SECURITY",
            voice: "VOICE",
            settings: "SETTINGS",
            usage: "USAGE",
            system: "SYSTEM",
            guide: "GUIDE",
        } as Record<Section, string>,
        nav: "Sections",
        groups: {
            work: "WORK",
            knowledge: "KNOWLEDGE",
            system: "SYSTEM",
        } as Record<(typeof GROUPS)[number]["key"], string>,
        logout: "Log out",
        setupPending: "The first start is not finished.",
        setupLink: "Finish it",
        setupRest: "to choose models, prices and budget.",
    },
    it: {
        sections: {
            approvals: "APPROVAZIONI",
            runs: "RUN",
            memory: "MEMORIA",
            documents: "DOCUMENTI",
            home: "CASA",
            tools: "STRUMENTI",
            skills: "SKILL",
            security: "SICUREZZA",
            voice: "VOCE",
            settings: "IMPOSTAZIONI",
            usage: "UTILIZZO",
            system: "SISTEMA",
            guide: "GUIDA",
        } as Record<Section, string>,
        nav: "Sezioni",
        groups: {
            work: "LAVORO",
            knowledge: "CONOSCENZA",
            system: "SISTEMA",
        } as Record<(typeof GROUPS)[number]["key"], string>,
        logout: "Esci",
        setupPending: "Il primo avvio non è finito.",
        setupLink: "Completalo",
        setupRest: "per scegliere modelli, prezzi e budget.",
    },
});

/**
 * Shown on every page but the setup itself while the first-run setup is not
 * finished. Checked again on each navigation.
 */
function SetupReminder({ pathname }: { pathname: string | null }) {
    const t = useText(TEXT);
    const [pending, setPending] = useState(false);

    useEffect(() => {
        let active = true;
        getJson<SettingsView>("/api/settings")
            .then((view) => active && setPending(!view.onboarding.completed))
            .catch(() => active && setPending(false));
        return () => {
            active = false;
        };
    }, [pathname]);

    if (!pending || pathname?.startsWith("/control-plane/setup")) {
        return null;
    }

    return (
        <div role="status" className={styles.banner}>
            {t.setupPending}{" "}
            <Link href="/control-plane/setup" className={common.link}>
                {t.setupLink}
            </Link>{" "}
            {t.setupRest}
        </div>
    );
}

export default function ControlPlaneLayout({ children }: { children: React.ReactNode }) {
    const pathname = usePathname();
    const t = useText(TEXT);
    const measureHeader = useCallback((header: HTMLElement | null) => {
        const shell = header?.parentElement;
        if (!header || !shell || typeof ResizeObserver === "undefined") return;
        const update = () =>
            shell.style.setProperty("--control-header-height", `${header.offsetHeight}px`);
        update();
        const observer = new ResizeObserver(update);
        observer.observe(header);
        return () => {
            observer.disconnect();
            shell.style.removeProperty("--control-header-height");
        };
    }, []);

    const logout = async () => {
        try {
            await postJson("/api/auth/logout", {});
        } finally {
            forgetSession();
            window.location.reload();
        }
    };

    return (
        <div className={styles.shell}>
            <AuthGate>
                <header ref={measureHeader} className={styles.top}>
                    <Link href="/" className={styles.mark}>
                        ÆHUB<small>CONTROL PLANE</small>
                    </Link>
                    <nav className={styles.nav} aria-label={t.nav}>
                        {GROUPS.map((group) => (
                            <div key={group.key} className={styles.navGroup}>
                                <span className={styles.navLabel} aria-hidden="true">
                                    {t.groups[group.key]}
                                </span>
                                {group.paths.map((path) => (
                                    <Link
                                        key={path}
                                        href={`/control-plane/${path}`}
                                        aria-current={
                                            pathname?.startsWith(`/control-plane/${path}`)
                                                ? "page"
                                                : undefined
                                        }
                                    >
                                        {t.sections[path]}
                                    </Link>
                                ))}
                            </div>
                        ))}
                    </nav>
                    <div className={styles.topEnd}>
                        <Link href="/" className={styles.quiet}>
                            ← Nucleo
                        </Link>
                        <button type="button" onClick={logout} className={styles.quiet}>
                            {t.logout}
                        </button>
                    </div>
                </header>
                <SetupReminder pathname={pathname} />
                {children}
            </AuthGate>
        </div>
    );
}
