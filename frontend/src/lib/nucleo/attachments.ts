import type { DocumentFileInfo } from "@/lib/api/memory";

export type IndexedAttachment = Pick<DocumentFileInfo, "path" | "size">;
export type CommandAttachment = File | IndexedAttachment;

export function attachmentName(attachment: CommandAttachment): string {
    return attachment instanceof File ? attachment.name : attachment.path;
}
