/**
 * @file frontend/src/lib/settingFields.ts
 * @description Read settings in display order, keeping the first match and the existing remount key.
 */
import type { SettingField } from "@/lib/api/settings";

export function settingValue(fields: SettingField[] | undefined, name: string) {
    return fields?.find((field) => field.name === name)?.value;
}

export function settingFields(fields: SettingField[]) {
    const version = fields.map((field) => `${field.name}=${field.value}:${field.source}`).join("|");
    const pick = (names: string[]) =>
        names
            .map((name) => fields.find((field) => field.name === name))
            .filter((field): field is SettingField => Boolean(field));
    return { version, pick };
}
