/**
 * @file frontend/src/components/control-plane/ApprovalCard.tsx
 * @description One pending approval: the exact call, its arguments, the
 * time left, and the two decisions.
 */
import Link from "next/link";
import React from "react";

import Badge from "@/components/ui/Badge";
import Button from "@/components/ui/Button";
import Card from "@/components/ui/Card";
import { catalog, useText } from "@/lib/i18n";
import { runHref } from "@/lib/routes";

import styles from "./control.module.css";

const TEXT = catalog({
    en: {
        approvalFor: (tool: string) => `Approval for ${tool}`,
        expiresIn: (seconds: number) => `expires in ${seconds} s`,
        expired: "expired",
        noArguments: (hash: string) =>
            `Arguments not available (hash ${hash}…): open the run before allowing.`,
        allow: "Allow once",
        deny: "Deny",
    },
    it: {
        approvalFor: (tool: string) => `Approvazione per ${tool}`,
        expiresIn: (seconds: number) => `scade tra ${seconds} s`,
        expired: "scaduta",
        noArguments: (hash: string) =>
            `Argomenti non disponibili (hash ${hash}…): apri la run prima di consentire.`,
        allow: "Consenti una volta",
        deny: "Nega",
    },
});

export interface ApprovalRequest {
    id: string;
    run_id: string | null;
    session_id: string;
    tool: string;
    risk: string;
    arguments_hash: string;
    arguments?: Record<string, unknown> | null;
    requested_by: string;
    requested_at: string;
    expires_at: string;
}

export type Decision = "allow" | "deny";

// Backend timestamps are naive UTC.
export function secondsLeft(expiresAt: string, now: number): number {
    const expires = Date.parse(expiresAt.endsWith("Z") ? expiresAt : `${expiresAt}Z`);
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
