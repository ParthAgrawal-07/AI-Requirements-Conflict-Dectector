"""Document model (Role 5) — an uploaded SRS and its processing state (FR-01, FR-02, US-03)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, enum_column
from app.models.enums import DocumentFormat, DocumentStatus, ImportMode

if TYPE_CHECKING:
    from app.models.requirement import Requirement
    from app.models.user import User
    from app.models.workspace import Workspace


class Document(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("progress_percent BETWEEN 0 AND 100", name="progress_range"),
        CheckConstraint("size_bytes >= 0", name="size_non_negative"),
        Index("ix_documents_workspace_id_uploaded_at", "workspace_id", "uploaded_at"),
        Index("ix_documents_status", "status"),
        # Re-upload detection (US-01): "has this workspace already uploaded identical content?"
        Index("ix_documents_workspace_id_sha256", "workspace_id", "sha256"),
        Index("ix_documents_project_id_uploaded_at", "project_id", "uploaded_at"),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="RESTRICT")
    )
    # Every document belongs to a project (ADR-14); workspace_id stays for tenant scoping and
    # storage keys, and always equals the project's workspace.
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"))
    uploaded_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))

    filename: Mapped[str] = mapped_column(String(255))
    format: Mapped[DocumentFormat] = mapped_column(enum_column(DocumentFormat, "document_format"))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    # How the requirements enter the project (FR-01, SX-08): Approved baseline or Proposed.
    import_mode: Mapped[ImportMode] = mapped_column(
        enum_column(ImportMode, "document_import_mode"),
        default=ImportMode.PROPOSALS,
        server_default=ImportMode.PROPOSALS.value,
    )
    # Optional provenance supplied at upload and copied onto its requirements (FR-05, DR-11).
    stakeholder_group: Mapped[str | None] = mapped_column(String(120))
    # SHA-256 hex digest of the file — detects re-uploads of the same document.
    sha256: Mapped[str] = mapped_column(String(64))
    # Where the API stored the file for the worker to read (shared volume / object store key).
    storage_path: Mapped[str] = mapped_column(String(1024))

    processing_token: Mapped[uuid.UUID | None]
    processing_lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    status: Mapped[DocumentStatus] = mapped_column(
        enum_column(DocumentStatus, "document_status"),
        default=DocumentStatus.QUEUED,
        server_default=DocumentStatus.QUEUED.value,
    )
    progress_percent: Mapped[int] = mapped_column(server_default=text("0"), default=0)
    error_message: Mapped[str | None] = mapped_column(Text)
    task_id: Mapped[str | None] = mapped_column(String(64))  # Celery task id for the pipeline run

    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Set when a person removes the SRS from the project's list. The file is deleted; the
    # requirements, findings and baselines it produced stay (ADR-06: nothing is erased silently).
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archived_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )

    workspace: Mapped[Workspace] = relationship(back_populates="documents")
    uploader: Mapped[User] = relationship(foreign_keys=[uploaded_by])
    requirements: Mapped[list[Requirement]] = relationship(
        back_populates="document", passive_deletes=True, order_by="Requirement.order_index"
    )
