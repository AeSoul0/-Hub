"""
@file backend/app/domain/models/documents.py
@description Files of the working folder indexed for document search (roadmap M13).

The chunks themselves live in memory_chunks (kind "document", untrusted), so
they share the hybrid retrieval of the long-term memory. This table records
what was indexed from each file, so a sync only re-reads files whose size,
modification time or content changed, and drops the chunks of deleted files.
"""

import uuid

from typing import Optional
from datetime import datetime
from sqlalchemy import Float, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.models.identity import Base
from app.core.clock import UTCDateTime, utc_now


class DocumentFile(Base):
    """
    One file of the working folder as last indexed for one workspace.

    `error` is set when the file could not be read (unsupported PDF, too
    large): the file then has no chunks until it changes.
    """

    __tablename__ = "document_files"
    __table_args__ = (UniqueConstraint("workspace_id", "path", name="uq_document_files_path"),)

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    workspace_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    # POSIX path relative to the working folder, or the full path of a file
    # in an agent folder (N3); also the citation name.
    path: Mapped[str] = mapped_column(String(1024), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    mtime: Mapped[float] = mapped_column(Float, nullable=False)
    chunks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    indexed_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, nullable=False)
