/**
 * @file frontend/src/lib/nucleo/attachments.ts
 * @description The three sources of an attachment and its label in the
 * Nucleo: a file uploaded from this device, an indexed document, and a file
 * chosen in the app's own picker from the allowed folders.
 */
import type { DocumentFileInfo } from "@/lib/api/memory";

export type IndexedAttachment = Pick<DocumentFileInfo, "path" | "size">;
/** A file of the allowed folders, read by the backend from its path. */
export interface DiskAttachment {
    path: string;
    size: number;
    disk: true;
}
export type CommandAttachment = File | IndexedAttachment | DiskAttachment;

export function isDiskAttachment(attachment: CommandAttachment): attachment is DiskAttachment {
    return !(attachment instanceof File) && "disk" in attachment;
}

export function attachmentName(attachment: CommandAttachment): string {
    if (attachment instanceof File) return attachment.name;
    if (isDiskAttachment(attachment))
        return attachment.path.split(/[\\/]/).pop() || attachment.path;
    return attachment.path;
}
