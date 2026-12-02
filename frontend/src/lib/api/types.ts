/**
 * @file frontend/src/lib/api/types.ts
 * @description The bodies the backend answers with, generated from its
 * OpenAPI schema (Z3, ADR-050). `npm run api:types` writes gen/schema.ts from
 * frontend/openapi.json; CI fails when either differs from the backend.
 * A page names a body as `Schemas["VoiceStatus"]`, never by hand.
 */

import type { components } from "./gen/schema";

export type Schemas = components["schemas"];
