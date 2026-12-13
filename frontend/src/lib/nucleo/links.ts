/**
 * @file frontend/src/lib/nucleo/links.ts
 * @description Links in a spoken answer (1.0.3): never said aloud, shown in
 * the conversation as links you can click. The backend leaves them out of
 * the voice too (backend/app/voice/links.py); this side keeps a sentence
 * that was only a link from becoming a silent piece that stops the rest.
 */

/** A web address: http(s), or one that starts with www. */
const URL_PATTERN =
    /(?:\bhttps?:\/\/|\bwww\.)[^\s<>"'[\]{}()]+(?:\([^\s()]*\)[^\s<>"'[\]{}()]*)*/gi;
/** Punctuation that ends the sentence, not the address. */
const TRAILING = /[.,;:!?…»”’]+$/;
/** [label](address): the label is said. */
const MARKDOWN = /!?\[([^\]]*)\]\(\s*<?[^)\s>]*>?\s*\)/g;

export type LinkPart = string | { href: string; text: string };

/** The text with its addresses as links; the punctuation after an address stays text. */
export function splitLinks(text: string): LinkPart[] {
    const parts: LinkPart[] = [];
    let last = 0;
    for (const match of text.matchAll(URL_PATTERN)) {
        const address = match[0].replace(TRAILING, "");
        const start = match.index ?? 0;
        if (start > last) {
            parts.push(text.slice(last, start));
        }
        // Only web pages: an address can never start a program or open a file.
        parts.push({
            href: address.startsWith("www.") ? `https://${address}` : address,
            text: address,
        });
        last = start + address.length;
    }
    if (last < text.length) {
        parts.push(text.slice(last));
    }
    return parts;
}

/** What the voice says: the labels of Markdown links, no address. */
export function withoutLinks(text: string): string {
    return text
        .replace(MARKDOWN, "$1")
        .replace(URL_PATTERN, (address) => address.slice(address.replace(TRAILING, "").length))
        .replace(/\(\s*\)|\[\s*\]|<\s*>|«\s*»/g, " ")
        .replace(/[ \t]+/g, " ")
        .replace(/\s+([.,;:!?…])/g, "$1")
        .replace(/[:,]\s*([.!?…])/g, "$1")
        .replace(/(^|[.!?…]\s*)[.,;:]+(?=\s|$)/g, "$1")
        .replace(/[:,]\s*$/, "")
        .replace(/\s+/g, " ")
        .trim();
}
