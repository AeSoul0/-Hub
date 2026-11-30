/**
 * @file frontend/src/lib/duration.ts
 * @description Durations as people read them (Z1): 0.3 s, 4.2 s, 42 s,
 * 1 min 20 s. Used by the response times on SISTEMA and by the Nucleo's
 * "usually about" line.
 */

/** Seconds as people read them; `dash` when there is no value. */
export function seconds(value: number | null, dash: string): string {
    if (value === null) {
        return dash;
    }
    if (value < 60) {
        return `${value < 10 ? value.toFixed(1) : Math.round(value)} s`;
    }
    const minutes = Math.floor(value / 60);
    const rest = Math.round(value % 60);
    return rest ? `${minutes} min ${rest} s` : `${minutes} min`;
}
