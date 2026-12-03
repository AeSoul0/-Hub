/**
 * @file frontend/src/components/control-plane/ApprovalCard.tsx
 * @description One pending approval: the exact call, its arguments, the
 * time left, and the two decisions. A plan waiting for the yes shows the
 * estimate of the task first (Z4).
 */
import Link from "next/link";
import React from "react";

import Badge from "@/components/ui/Badge";
import Button from "@/components/ui/Button";
import Card from "@/components/ui/Card";
import { catalog, useLanguage, useText } from "@/lib/i18n";
import { estimateLine } from "@/lib/nucleo/estimate";
import { runHref } from "@/lib/routes";

import styles from "./control.module.css";
import type { Schemas } from "@/lib/api/types";
import { parseTime } from "@/lib/time";

const TEXT = catalog("ApprovalCard.TEXT", {
    en: {
        approvalFor: (tool: string) => `Approval for ${tool}`,
        expiresIn: (seconds: number) => `expires in ${seconds} s`,
        expired: "expired",
        noArguments: (hash: string) =>
            `Arguments not available (hash ${hash}…): open the run before allowing.`,
        allow: "Allow once",
        deny: "Deny",
        overLimit: "This task goes over the limits set in Settings.",
    },
    it: {
        approvalFor: (tool: string) => `Approvazione per ${tool}`,
        expiresIn: (seconds: number) => `scade tra ${seconds} s`,
        expired: "scaduta",
        noArguments: (hash: string) =>
            `Argomenti non disponibili (hash ${hash}…): apri la run prima di consentire.`,
        allow: "Consenti una volta",
        deny: "Nega",
        overLimit: "Questo compito supera le soglie scelte in IMPOSTAZIONI.",
    },
});

export type ApprovalRequest = Schemas["PendingApproval"];

export type Decision = "allow" | "deny";

// Backend timestamps are naive UTC.
export function secondsLeft(expiresAt: string, now: number): number {
    const expires = parseTime(expiresAt);
    return Math.max(0, Math.round((expires - now) / 1000));
}

export default function ApprovalCard({
    item,
    now,
    busy,
    onDecide,
}: {
    item: ApprovalRequest;
    now: number;
    busy: boolean;
    onDecide: (id: string, decision: Decision) => void;
}) {
    const t = useText(TEXT);
    const lang = useLanguage();
    const remaining = secondsLeft(item.expires_at, now);
    const disabled = busy || remaining === 0;
    const high = item.risk.toUpperCase() === "HIGH";

    return (
        <Card as="article" amber={high} aria-label={t.approvalFor(item.tool)}>
            <div className={styles.row}>
                <span className={styles.mono}>{item.tool}</span>
                <Badge tone={high ? "warn" : undefined}>{item.risk.toUpperCase()}</Badge>
                <span className={styles.muted}>
                    {remaining > 0 ? t.expiresIn(remaining) : t.expired}
                </span>
                {item.run_id && (
                    <Link
                        href={runHref(item.run_id)}
                        className={`${styles.link} ${styles.mono} ${styles.small}`}
                        title={item.run_id}
                    >
                        run {item.run_id.slice(0, 8)}
                    </Link>
                )}
            </div>

            {item.estimate && (
                <p className={styles.warn} data-testid="approval-estimate">
                    {t.overLimit} {estimateLine(item.estimate, lang)}
                </p>
            )}

            {item.arguments ? (
                <pre className={styles.pre}>{JSON.stringify(item.arguments, null, 2)}</pre>
            ) : (
                <p className={styles.warn}>{t.noArguments(item.arguments_hash.slice(0, 12))}</p>
            )}

            <div className={styles.row}>
                <Button onClick={() => onDecide(item.id, "allow")} disabled={disabled} variant="go">
                    {t.allow}
                </Button>
                <Button
                    onClick={() => onDecide(item.id, "deny")}
                    disabled={disabled}
                    variant="danger"
                >
                    {t.deny}
                </Button>
            </div>
        </Card>
    );
}
