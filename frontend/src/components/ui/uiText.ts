/**
 * @file frontend/src/components/ui/uiText.ts
 * @description The texts the shared components show on their own (Z2).
 */
import { catalog } from "@/lib/i18n";

export const TEXT = catalog("uiText.TEXT", {
    en: {
        loading: "Loading…",
        retry: "Try again",
        empty: "Nothing here yet.",
    },
    it: {
        loading: "Caricamento…",
        retry: "Riprova",
        empty: "Ancora niente qui.",
    },
});
