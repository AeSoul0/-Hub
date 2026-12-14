/**
 * @file frontend/src/lib/api/upload.ts
 * @description A form POST that reports how much of it has left (roadmap
 * point 4): fetch cannot tell how far an upload is, XMLHttpRequest can. It
 * answers with a standard Response, so the caller reads it as any other,
 * and fails with a TypeError when the connection drops, as fetch does.
 */
import { API_BASE_URL } from "./client";

/** Below this, an upload is too quick for a progress bar to say anything. */
export const UPLOAD_PROGRESS_BYTES = 512 * 1024;

export interface UploadProgress {
    loaded: number;
    total: number;
}

/** The bytes of the files in a form. */
export function uploadBytes(form: FormData): number {
    let total = 0;
    form.forEach((value) => {
        if (typeof value !== "string") total += value.size;
    });
    return total;
}

export function postWithProgress(
    endpoint: string,
    form: FormData,
    onProgress: (progress: UploadProgress) => void
): Promise<Response> {
    return new Promise((resolve, reject) => {
        const request = new XMLHttpRequest();
        request.open("POST", new URL(endpoint, API_BASE_URL).toString());
        request.withCredentials = true;
        // The answers of a form POST are JSON: text carries them whole.
        request.responseType = "text";
        request.upload.onprogress = (event) => {
            if (event.lengthComputable) onProgress({ loaded: event.loaded, total: event.total });
        };
        request.onload = () => {
            const headers = new Headers();
            for (const line of request
                .getAllResponseHeaders()
                .trim()
                .split(/[\r\n]+/)) {
                const colon = line.indexOf(":");
                if (colon > 0)
                    headers.append(line.slice(0, colon).trim(), line.slice(colon + 1).trim());
            }
            // A Response cannot carry the statuses below 200 or a body on 204/304.
            const empty = request.status === 204 || request.status === 304;
            resolve(
                new Response(empty ? null : request.responseText, {
                    status: request.status || 502,
                    statusText: request.statusText,
                    headers,
                })
            );
        };
        request.onerror = () => reject(new TypeError("Failed to fetch"));
        request.onabort = () => reject(new DOMException("The upload was stopped.", "AbortError"));
        request.send(form);
    });
}
