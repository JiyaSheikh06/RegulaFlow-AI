"""Database tables for RegulaFlow AI."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Optional

from sqlalchemy import JSON, Date, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def _created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


def _updated() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


# ------------------------------------------------------------ users
class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))  # bcrypt hash, never the password
    is_active: Mapped[bool] = mapped_column(default=True, server_default="true")
    failed_login_attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    locked_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()


# ------------------------------------------------------------ customer data (owner-scoped)
class Business(Base):
    __tablename__ = "businesses"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(150))
    business_type: Mapped[str] = mapped_column(String(50))
    city: Mapped[str] = mapped_column(String(80))
    address: Mapped[Optional[str]] = mapped_column(Text)
    staff_count: Mapped[int] = mapped_column(default=0, server_default="0")
    business_structure: Mapped[str] = mapped_column(String(40), default="other", server_default="other")
    province: Mapped[str] = mapped_column(String(40), default="Punjab", server_default="Punjab")
    operating_status: Mapped[str] = mapped_column(String(20), default="planning", server_default="planning")
    details: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()


class UploadedDocument(Base):
    __tablename__ = "uploaded_documents"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    file_type: Mapped[str] = mapped_column(String(50))
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    storage_path: Mapped[str] = mapped_column(String(500))
    review_status: Mapped[str] = mapped_column(String(30), default="not_reviewed", server_default="not_reviewed")
    review_summary: Mapped[Optional[str]] = mapped_column(Text)
    uploaded_at: Mapped[datetime] = _created()
    # Phase 5: review results
    document_type: Mapped[str] = mapped_column(String(40), default="unknown", server_default="unknown")
    issue_date: Mapped[Optional[date]] = mapped_column(Date)
    expiry_date: Mapped[Optional[date]] = mapped_column(Date)
    fields: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    review: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    extraction_method: Mapped[str] = mapped_column(String(20), default="", server_default="")
    ocr_confidence: Mapped[Optional[float]] = mapped_column(Float)
    content_sha256: Mapped[str] = mapped_column(String(64), default="", server_default="")
    used_ai: Mapped[bool] = mapped_column(default=False, server_default="false")
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class ComplianceTask(Base):
    __tablename__ = "compliance_tasks"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    requirement_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("compliance_requirements.id", ondelete="SET NULL")
    )
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[Optional[str]] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(20), default="medium", server_default="medium")
    status: Mapped[str] = mapped_column(String(20), default="not_started", server_default="not_started")
    due_date: Mapped[Optional[date]] = mapped_column(Date)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()


# ------------------------------------------------------------ public regulatory knowledge
# Filled later, and ONLY from official documents you have verified. Never user-owned.
class RegulatorySource(Base):
    __tablename__ = "regulatory_sources"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(300))
    issuing_authority: Mapped[str] = mapped_column(String(200))
    source_url: Mapped[Optional[str]] = mapped_column(String(1000))
    document_type: Mapped[Optional[str]] = mapped_column(String(80))
    jurisdiction: Mapped[Optional[str]] = mapped_column(String(120))
    publication_date: Mapped[Optional[date]] = mapped_column(Date)
    verification_status: Mapped[str] = mapped_column(
        String(30), default="needs_verification", server_default="needs_verification"
    )
    notes: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


class ComplianceRequirement(Base):
    __tablename__ = "compliance_requirements"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("regulatory_sources.id", ondelete="RESTRICT"), index=True
    )
    title: Mapped[str] = mapped_column(String(300))
    summary: Mapped[str] = mapped_column(Text)
    category: Mapped[Optional[str]] = mapped_column(String(100))
    source_reference: Mapped[Optional[str]] = mapped_column(String(200))
    verification_status: Mapped[str] = mapped_column(
        String(30), default="needs_verification", server_default="needs_verification"
    )
    created_at: Mapped[datetime] = _created()

    # ------------------------------------------------------------ Phase 4: assessments (owner-scoped)
class ComplianceAssessment(Base):
    __tablename__ = "compliance_assessments"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20))
    model_name: Mapped[str] = mapped_column(String(80), default="")
    profile_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    missing_info: Mapped[list] = mapped_column(JSON, default=list)
    notes: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = _created()


class AssessmentItem(Base):
    __tablename__ = "assessment_items"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    assessment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("compliance_assessments.id", ondelete="CASCADE"), index=True
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    area: Mapped[str] = mapped_column(String(150))
    requirement_name: Mapped[str] = mapped_column(String(300))
    department: Mapped[str] = mapped_column(String(200))
    applicability: Mapped[str] = mapped_column(String(40))
    legal_nature: Mapped[str] = mapped_column(String(40))
    explanation: Mapped[str] = mapped_column(Text)
    conditions: Mapped[list] = mapped_column(JSON, default=list)
    required_documents: Mapped[list] = mapped_column(JSON, default=list)
    sources: Mapped[list] = mapped_column(JSON, default=list)
    verification_status: Mapped[str] = mapped_column(String(40))
    needs_review: Mapped[bool] = mapped_column(default=False)
    review_reason: Mapped[str] = mapped_column(Text, default="")


    # ------------------------------------------------------------ Phase 5: stored upload bytes (owner-scoped)
class DocumentFile(Base):
    """The stored bytes of an upload, in their own table so document lists never load file contents.
    Customer files live ONLY here, never in the public regulatory index (data/chroma)."""
    __tablename__ = "document_files"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("uploaded_documents.id", ondelete="CASCADE"), unique=True, index=True
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    content: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = _created()