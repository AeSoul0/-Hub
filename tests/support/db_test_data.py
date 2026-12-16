"""
@file tests/support/db_test_data.py
@description Create an independent session and context manager for SQLAlchemy boundary tests.
"""

from __future__ import annotations

from unittest.mock import MagicMock


def mock_session():
    """
    Build a mocked SQLAlchemy session context.
    """
    session = MagicMock()
    context = MagicMock()
    context.__enter__.return_value = session
    context.__exit__.return_value = False
    return context, session
