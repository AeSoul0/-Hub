"""
@file tests/agent_engine/test_vault.py
@description Z5 (ADR-059): the keys changed from the Control Plane, kept
encrypted in the database when ÆHub runs in Docker.

- AES-256-GCM under AEHUB_VAULT_KEY: the database holds no readable key, a
  value cannot be moved to another name, a wrong vault key reads nothing;
- at startup the vault's keys go over the environment;
- with the vault, the access key rotates from SISTEMA and provider keys
  are saved from the Control Plane, also outside the desktop app.
"""

from __future__ import annotations

import os

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core import vault
from app.core.config import settings
from app.core.db import Base
from app.core.security import Principal, RoleEnum, resolve_principal
from app.domain.models.identity import Session as SessionModel
from app.domain.models.vault import VaultSecret

OWNER = Principal(id="owner", role=RoleEnum.ADMIN, workspace_id="default-workspace")


@pytest.fixture
def database(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine, tables=[VaultSecret.__table__, SessionModel.__table__])
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr("app.core.db.SessionLocal", factory)
    monkeypatch.setenv(vault.VAULT_KEY, vault.new_vault_key())
    monkeypatch.setattr("app.desktop.launch._state.enabled", False)
    return factory


def test_values_are_sealed_and_bound_to_their_name():
    key = os.urandom(32)
    sealed = vault.seal("OPENAI_API_KEY", "sk-segreta", key)
    assert b"sk-segreta" not in sealed
    assert vault.unseal("OPENAI_API_KEY", sealed, key) == "sk-segreta"
    # A new nonce every time.
    assert vault.seal("OPENAI_API_KEY", "sk-segreta", key) != sealed

    with pytest.raises(vault.VaultError):
        vault.unseal("AEHUB_SECRET_KEY", sealed, key)
    with pytest.raises(vault.VaultError):
        vault.unseal("OPENAI_API_KEY", sealed, os.urandom(32))


def test_the_vault_key_must_be_a_real_key(monkeypatch):
    monkeypatch.delenv(vault.VAULT_KEY, raising=False)
    assert vault.vault_store() is None
    monkeypatch.setenv(vault.VAULT_KEY, "corta")
    with pytest.raises(vault.VaultError):
        vault.vault_store()
    # key_store says "nowhere" instead of failing.
    assert vault.key_store() is None


def test_the_database_holds_no_readable_key(database):
    store = vault.key_store()
    assert isinstance(store, vault.VaultStore)
    store.set("OPENROUTER_API_KEY", "sk-or-uno")
    store.set("OPENROUTER_API_KEY", "sk-or-due")

    with database() as db:
        [row] = db.query(VaultSecret).all()
    assert b"sk-or" not in row.sealed
    assert store.get("OPENROUTER_API_KEY") == "sk-or-due"
    assert store.get("GROQ_API_KEY") is None


def test_at_startup_the_vault_goes_over_the_environment(database, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "dal-launcher")
    monkeypatch.setattr(settings, "AEHUB_SECRET_KEY", "vecchia-chiave-di-accesso")
    store = vault.vault_store()
    store.set("OPENROUTER_API_KEY", "dal-control-plane")
    store.set("AEHUB_SECRET_KEY", "nuova-chiave-di-accesso-lunga")

    assert vault.load_into_environment() == ["AEHUB_SECRET_KEY", "OPENROUTER_API_KEY"]
    assert os.environ["OPENROUTER_API_KEY"] == "dal-control-plane"
    assert settings.AEHUB_SECRET_KEY == "nuova-chiave-di-accesso-lunga"


def test_a_wrong_vault_key_starts_with_the_launcher_s_keys(database, monkeypatch):
    vault.vault_store().set("OPENROUTER_API_KEY", "dal-control-plane")
    monkeypatch.setenv("OPENROUTER_API_KEY", "dal-launcher")
    monkeypatch.setenv(vault.VAULT_KEY, vault.new_vault_key())

    assert vault.load_into_environment() == []
    assert os.environ["OPENROUTER_API_KEY"] == "dal-launcher"


def test_with_the_vault_the_access_key_rotates_from_sistema(database, monkeypatch):
    from app.system import access_key

    monkeypatch.setattr(settings, "AEHUB_SECRET_KEY", "vecchia-chiave-di-accesso")
    assert access_key.can_rotate()

    with database() as db:
        key, closed = access_key.rotate(db, None)

    assert settings.AEHUB_SECRET_KEY == key != "vecchia-chiave-di-accesso"
    assert vault.vault_store().get("AEHUB_SECRET_KEY") == key
    with database() as db:
        assert key.encode() not in db.query(VaultSecret).one().sealed


def test_with_the_vault_provider_keys_are_saved_from_the_control_plane(database, monkeypatch):
    from app.api import desktop as desktop_api

    monkeypatch.setattr(desktop_api, "rebuild_engine", lambda: None)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    app = FastAPI()
    app.include_router(desktop_api.router)
    app.dependency_overrides[resolve_principal] = lambda: OWNER
    client = TestClient(app)

    assert client.get("/api/desktop").json() == {"desktop": False, "keyring": True}
    answer = client.put("/api/desktop/secrets", json={"GROQ_API_KEY": "gsk_nuova"})
    assert answer.json() == {"saved": ["GROQ_API_KEY"]}
    assert os.environ["GROQ_API_KEY"] == "gsk_nuova"
    assert vault.vault_store().get("GROQ_API_KEY") == "gsk_nuova"
    monkeypatch.delenv("GROQ_API_KEY")
