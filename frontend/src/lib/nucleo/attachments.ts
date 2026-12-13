/**
 * @file frontend/src/lib/nucleo/attachments.ts
 * @description The two sources of an attachment and its label in the Nucleo.
 */
import type { DocumentFileInfo } from "@/lib/api/memory";

export type IndexedAttachment = Pick<DocumentFileInfo, "path" | "size">;
export type CommandAttachment = File | IndexedAttachment;

export function attachmentName(attachment: CommandAttachment): string {
    return attachment instanceof File ? attachment.name : attachment.path;
}
