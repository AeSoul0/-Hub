/**
 * @file frontend/src/components/control-plane/guide/guideText.ts
 * @description The words of the GUIDE page (ADR-115), in English and Italian.
 */
import { catalog } from "@/lib/i18n";

export const GUIDE_TEXT = catalog("control-plane.guide.TEXT", {
    en: {
        title: "GUIDE",
        intro: "ÆHub's documentation, the same pages as in the repository. It opens only on the computer ÆHub runs on.",
        search: "Search the guide",
        searchPlaceholder: "e.g. backup, voice, /api/runs",
        searching: "Searching…",
        noHits: "Nothing in the guide matches these words.",
        hits: "Results",
        pages: "Pages",
        contents: "On this page",
        notAvailable: "The documentation is not available in this installation.",
        notFound: "This page is not in the documentation.",
        notOpened: "The page could not be opened.",
        notLoaded: "The guide could not be read.",
        picture: "Picture not available",
        offGuide: "outside the guide",
        groups: {
            user: "For you",
            general: "General",
            developers: "Developers and API",
            architecture: "Architecture",
            security: "Security",
            releases: "Releases",
            adr: "Decisions (ADR)",
            coverage: "Coverage",
        } as Record<string, string>,
    },
    it: {
        title: "GUIDA",
        intro: "La documentazione di ÆHub, le stesse pagine del repository. Si apre solo sul computer dove gira ÆHub.",
        search: "Cerca nella guida",
        searchPlaceholder: "es. backup, voce, /api/runs",
        searching: "Ricerca…",
        noHits: "Nella guida non c'è niente con queste parole.",
        hits: "Risultati",
        pages: "Pagine",
        contents: "In questa pagina",
        notAvailable: "La documentazione non è disponibile in questa installazione.",
        notFound: "Questa pagina non c'è nella documentazione.",
        notOpened: "Non è stato possibile aprire la pagina.",
        notLoaded: "Non è stato possibile leggere la guida.",
        picture: "Immagine non disponibile",
        offGuide: "fuori dalla guida",
        groups: {
            user: "Per te",
            general: "Generale",
            developers: "Sviluppatori e API",
            architecture: "Architettura",
            security: "Sicurezza",
            releases: "Versioni",
            adr: "Decisioni (ADR)",
            coverage: "Copertura",
        } as Record<string, string>,
    },
});
