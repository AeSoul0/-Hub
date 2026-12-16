"""
@file tests/agent_engine/test_memory_conflicts.py
@description Z7 (ADR-072): conflicting facts in the long-term memory. A new
memory similar to an older one of the same kind is not saved until the
model says what to do: it replaces the older one (by its text or id), keeps
both, or the model asks the user. Content from an untrusted source never
replaces what the user gave; unrelated memories and repeats are not
conflicts.
"""

from __future__ import annotations

import pytest

from app.memory.store import MemoryKind, MemoryStore
from app.skills.memory_skill import (
    clear_memory_context,
    save_semantic_memory,
    save_user_preference,
    set_memory_context,
)

WORKSPACE = "workspace-conflicts"
OWNER = "owner"


@pytest.fixture
def memory(agent_infrastructure, monkeypatch):
    monkeypatch.setenv("AEHUB_MEMORY_ENABLED", "1")
    monkeypatch.setenv("AEHUB_EMBEDDER", "hash")
    set_memory_context(session_id="s1", workspace_id=WORKSPACE, principal_id=OWNER)
    yield MemoryStore(WORKSPACE, OWNER)
    clear_memory_context()


def contents(store: MemoryStore, kind: MemoryKind = MemoryKind.FACT):
    return sorted(hit.content for hit in store.list(kinds=[kind.value]))


def test_a_newer_fact_replaces_the_older_one(memory):
    assert save_semantic_memory("The user's dentist is Dr. Rossi.").startswith(
        "Semantic memory saved"
    )

    answer = save_semantic_memory("The user's dentist is Dr. Bianchi.")
    assert answer.startswith("Semantic memory not saved yet: similar memories exist.")
    assert '"The user\'s dentist is Dr. Rossi."' in answer and "ask the user" in answer
    assert contents(memory) == ["The user's dentist is Dr. Rossi."]

    answer = save_semantic_memory(
        "The user's dentist is Dr. Bianchi.", replaces="the user's dentist is  Dr. Rossi."
    )
    assert answer.endswith("(it replaces: The user's dentist is Dr. Rossi.)")
    assert contents(memory) == ["The user's dentist is Dr. Bianchi."]


def test_both_can_be_kept_and_an_id_names_the_older_one(memory):
    save_semantic_memory("Il gatto Miso mangia crocchette al pollo.")
    assert save_semantic_memory(
        "Il gatto Miso mangia anche crocchette al tonno.", replaces="none"
    ).startswith("Semantic memory saved")
    assert len(contents(memory)) == 2

    [older, _] = sorted(memory.list(kinds=["fact"]), key=lambda hit: hit.created_at)
    save_semantic_memory("Il gatto Miso ora mangia solo crocchette al salmone.", replaces=older.id)
    assert older.content not in contents(memory)


def test_short_preferences_that_differ_in_one_word_conflict(memory):
    save_user_preference("Answer in Italian.")
    answer = save_user_preference("Answer in English.")
    assert "similar memories exist" in answer
    save_user_preference("Answer in English.", replaces="Answer in Italian.")
    assert contents(memory, MemoryKind.PREFERENCE) == ["Answer in English."]


def test_unrelated_memories_and_repeats_are_not_conflicts(memory):
    save_semantic_memory("Il gatto si chiama Miso.")
    assert save_semantic_memory("La caldaia va revisionata entro ottobre.").startswith(
        "Semantic memory saved"
    )
    # The same text again: saved once, no question.
    assert save_semantic_memory("Il gatto si chiama Miso.").startswith("Semantic memory saved")
    assert len(contents(memory)) == 2
    # A preference is not compared with facts.
    assert save_user_preference("Il gatto si chiama Miso.").startswith("Preference memory saved")


def test_a_wrong_replaces_saves_nothing(memory):
    save_semantic_memory("The user's dentist is Dr. Rossi.")
    answer = save_semantic_memory(
        "The user's dentist is Dr. Bianchi.", replaces="The user's car is red."
    )
    assert "no similar memory matches" in answer
    assert contents(memory) == ["The user's dentist is Dr. Rossi."]


def test_untrusted_content_never_replaces_what_the_user_gave(memory):
    save_semantic_memory("The user's bank is Banca Alfa.")
    # A run that read a web page: its memories are untrusted.
    set_memory_context(session_id="s2", workspace_id=WORKSPACE, principal_id=OWNER, trusted=False)

    answer = save_semantic_memory(
        "The user's bank is Banca Omega.", replaces="The user's bank is Banca Alfa."
    )
    assert "cannot replace a memory the user gave" in answer
    assert contents(memory) == ["The user's bank is Banca Alfa."]
