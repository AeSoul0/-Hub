/**
 * @file frontend/src/components/nucleo/useImageReader.ts
 * @description Roadmap point 4b: before an image is sent, the Nucleo asks
 * which model would answer this message (POST /api/orchestrator/route: the
 * role triage would pick from the text, the first model of its chain) and
 * whether that model reads images. It warns only when the adapter or the
 * provider says it does not (`images: false`); unknown says nothing, so
 * nothing is invented. The engine then names such an image instead of
 * sending it.
 */
import { useEffect, useState } from "react";

import { postJson } from "@/lib/api/client";
import type { Schemas } from "@/lib/api/types";
import { attachmentKind } from "@/lib/nucleo/attachmentIntake";
import { attachmentName, type CommandAttachment } from "@/lib/nucleo/attachments";

type CommandRoute = Schemas["CommandRoute"];

/** The text settles this long before the route is asked again. */
export const ROUTE_DEBOUNCE_MS = 400;

/** The model that would get this message's images and cannot read them, or null. */
export function useImageReader(text: string, attachments: CommandAttachment[]): string | null {
    const [unread, setUnread] = useState<string | null>(null);
    const images = attachments.some(
        (attachment) => attachmentKind(attachmentName(attachment)) === "image"
    );

    useEffect(() => {
        if (!images) {
            const clear = setTimeout(() => setUnread(null), 0);
            return () => clearTimeout(clear);
        }
        let current = true;
        const timer = setTimeout(() => {
            postJson<CommandRoute>("/api/orchestrator/route", { text, role: "" })
                .then((route) => {
                    if (current) setUnread(route.images === false ? route.model : null);
                })
                .catch(() => {
                    // No answer, no warning: the engine still names the image.
                    if (current) setUnread(null);
                });
        }, ROUTE_DEBOUNCE_MS);
        return () => {
            current = false;
            clearTimeout(timer);
        };
    }, [images, text]);

    return images ? unread : null;
}
