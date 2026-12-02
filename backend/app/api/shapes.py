"""
@file backend/app/api/shapes.py
@description The base of every response body the API declares (Z3, ADR-050).

A route that returns a Shape has its fields in the OpenAPI schema, and the
frontend's types are generated from that schema (frontend/openapi.json,
npm run api:types). `extra="forbid"`: a field the route sends but does not
declare fails the response, so the schema cannot fall behind what the
backend really sends; the tests that call the route catch it.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class Shape(BaseModel):
    """A response body: every field declared, nothing else."""

    model_config = ConfigDict(extra="forbid")


__all__ = ["Shape"]
