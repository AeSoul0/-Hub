/**
 * @file frontend/src/lib/nucleo/conversationPath.ts
 * @description The API path of a conversation of the Nucleo, apart from the
 * HISTORY panel so the panel can load only when its tab opens.
 */

/** The path of a conversation: "_" is the principal's own session, whose id is "". */
export function conversationPath(id: string): string {
    return `/api/conversations/${id ? encodeURIComponent(id) : "_"}`;
}
