"""
@file backend/app/contracts/__init__.py
@description The data the core and the agent engine share (ADR-081): the
engine's models (runs, tool specs and proposals, policy decisions) and its
errors. It depends on nothing above app.core.clock, so both layers can use
it without importing each other.
"""
