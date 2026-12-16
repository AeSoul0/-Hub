/**
 * @file frontend/src/components/control-plane/guide/manualLinks.ts
 * @description The addresses inside the documentation (ADR-115): a heading's
 * anchor, written as the backend (app/manual/library.py) and GitHub write it,
 * and where a link of a page leads: another page of the guide, a heading of
 * this one, a picture, a web page, or nowhere the app can open.
 */

/** A heading's anchor: lowercase, no punctuation but "-" and "_", spaces to "-". */
export function slug(text: string): string {
    return text
        .trim()
        .toLowerCase()
        .replace(/`|\*\*|__|\[|\]\([^)]*\)/g, "")
        .replace(/[^\p{L}\p{M}\p{N}_\- ]/gu, "")
        .replace(/ /g, "-");
}

/** Unique anchors in the order the headings come: "usage", "usage-1", … */
export function anchors(): (text: string) => string {
    const seen = new Map<string, number>();
    return (text: string) => {
        const base = slug(text);
        const count = seen.get(base) ?? 0;
        seen.set(base, count + 1);
        return count === 0 ? base : `${base}-${count}`;
    };
}

/**
 * A path relative to a page ("../user/guide.md" from "developers/api.md"),
 * as a path under docs/; null when it leaves the folder.
 */
export function resolvePath(from: string, target: string): string | null {
    const parts = from.split("/").slice(0, -1);
    for (const piece of target.split("/")) {
        if (piece === "" || piece === ".") {
            continue;
        }
        if (piece === "..") {
            if (parts.length === 0) {
                return null;
            }
            parts.pop();
        } else {
            parts.push(piece);
        }
    }
    return parts.length ? parts.join("/") : null;
}

export type Destination =
    | { kind: "heading"; anchor: string }
    | { kind: "page"; path: string; anchor: string }
    | { kind: "web"; href: string }
    | { kind: "none" };

/** Where a link of the page `from` leads. */
export function destination(from: string, href: string | undefined): Destination {
    const link = (href ?? "").trim();
    if (!link) {
        return { kind: "none" };
    }
    if (/^https?:\/\//i.test(link)) {
        return { kind: "web", href: link };
    }
    if (/^[a-z][a-z0-9+.-]*:/i.test(link)) {
        return { kind: "none" };
    }
    const [target, anchor = ""] = link.split("#", 2);
    if (!target) {
        return { kind: "heading", anchor: decodeURIComponent(anchor) };
    }
    const path = resolvePath(from, decodeURIComponent(target));
    if (path && /\.md$/i.test(path)) {
        return { kind: "page", path, anchor: decodeURIComponent(anchor) };
    }
    return { kind: "none" };
}

/** A picture's path under docs/, or null for one the guide cannot show. */
export function picturePath(from: string, src: string | undefined): string | null {
    const link = (src ?? "").trim();
    if (!link || /^[a-z][a-z0-9+.-]*:/i.test(link)) {
        return null;
    }
    const path = resolvePath(from, decodeURIComponent(link.split("#")[0].split("?")[0]));
    return path && /\.(png|jpe?g|gif|webp)$/i.test(path) ? path : null;
}
