/**
 * @file frontend/src/components/control-plane/SectionLinks.tsx
 * @description Compact section navigation for long Control Plane pages.
 */
import { catalog, useText } from "@/lib/i18n";

import styles from "./control.module.css";

const TEXT = catalog("SectionLinks.TEXT", {
    en: { label: "On this page" },
    it: { label: "In questa pagina" },
});

export default function SectionLinks({ links }: { links: Record<string, string> }) {
    const t = useText(TEXT);
    return (
        <nav className={styles.sectionLinks} aria-label={t.label}>
            {Object.entries(links).map(([id, label]) => (
                <a key={id} href={`#${id}`}>
                    {label}
                </a>
            ))}
        </nav>
    );
}
