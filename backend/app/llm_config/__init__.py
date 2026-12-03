"""
@file backend/app/llm_config/__init__.py
@description The configuration of the models (ADR-081): providers and their
keys, prices, roles and routing. Pure data and parsing, read by the settings
(app.core) and by the agent engine; it never imports either of them beyond
app.core.runtime_config.
"""
