"""All database queries.

RULE: every function that touches customer data takes `owner_id` and filters by it.
Never fetch a business, document or task by id alone.
"""
from __future__ import annotations

import uuid
from typing import Optional

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from db.models import (
    AssessmentItem, Business, ComplianceAssessment, ComplianceTask, DocumentFile, UploadedDocument, User,
)
# ------------------------------------------------------------ users (authentication only)
def get_user_by_email(session: Session, email: str) -> Optional[User]:
    return session.scalar(select(User).where(User.email == email))


def create_user(session: Session, email: str, full_name: str, password_hash: str) -> User:
    user = User(email=email, full_name=full_name, password_hash=password_hash)
    session.add(user)
    session.flush()  # assigns user.id and raises IntegrityError on a duplicate email
    return user


# ------------------------------------------------------------ businesses (owner-scoped)
def list_businesses(session: Session, owner_id: uuid.UUID) -> list[Business]:
    stmt = select(Business).where(Business.owner_id == owner_id).order_by(Business.created_at)
    return list(session.scalars(stmt))


def get_business(session: Session, owner_id: uuid.UUID, business_id: uuid.UUID) -> Optional[Business]:
    stmt = select(Business).where(Business.id == business_id, Business.owner_id == owner_id)
    return session.scalar(stmt)


def count_businesses(session: Session, owner_id: uuid.UUID) -> int:
    stmt = select(func.count()).select_from(Business).where(Business.owner_id == owner_id)
    return int(session.scalar(stmt) or 0)


_BUSINESS_FIELDS = {
    "name", "business_type", "business_structure", "province", "city",
    "address", "staff_count", "operating_status", "details",
}


def create_business(session: Session, owner_id: uuid.UUID, data: dict) -> Business:
    business = Business(owner_id=owner_id, **{k: v for k, v in data.items() if k in _BUSINESS_FIELDS})
    session.add(business)
    session.flush()
    return business


def update_business(session: Session, owner_id: uuid.UUID, business_id: uuid.UUID, data: dict) -> Optional[Business]:
    """Returns None if the business does not belong to owner_id."""
    business = get_business(session, owner_id, business_id)
    if business is None:
        return None
    for key, value in data.items():
        if key in _BUSINESS_FIELDS:
            setattr(business, key, value)
    session.flush()
    return business


# ------------------------------------------------------------ tasks and documents (owner-scoped)
def list_tasks(session: Session, owner_id: uuid.UUID, business_id: Optional[uuid.UUID] = None) -> list[ComplianceTask]:
    stmt = select(ComplianceTask).where(ComplianceTask.owner_id == owner_id)
    if business_id is not None:
        stmt = stmt.where(ComplianceTask.business_id == business_id)
    return list(session.scalars(stmt.order_by(ComplianceTask.created_at)))


def list_documents(session: Session, owner_id: uuid.UUID, business_id: Optional[uuid.UUID] = None) -> list[UploadedDocument]:
    stmt = select(UploadedDocument).where(UploadedDocument.owner_id == owner_id)
    if business_id is not None:
        stmt = stmt.where(UploadedDocument.business_id == business_id)
    return list(session.scalars(stmt.order_by(UploadedDocument.uploaded_at)))

# ------------------------------------------------------------ assessments (owner-scoped)
_ITEM_FIELDS = {
    "area", "requirement_name", "department", "applicability", "legal_nature", "explanation",
    "conditions", "required_documents", "sources", "verification_status", "needs_review", "review_reason",
}
_ASSESSMENT_FIELDS = {"status", "model_name", "profile_snapshot", "missing_info", "notes"}


def create_assessment(session: Session, owner_id: uuid.UUID, business_id: uuid.UUID,
                      data: dict, items: list[dict]) -> ComplianceAssessment:
    """Raises PermissionError if the business does not belong to owner_id."""
    if get_business(session, owner_id, business_id) is None:
        raise PermissionError("Business not found for this user.")
    assessment = ComplianceAssessment(
        owner_id=owner_id, business_id=business_id,
        **{k: v for k, v in data.items() if k in _ASSESSMENT_FIELDS},
    )
    session.add(assessment)
    session.flush()
    for position, item in enumerate(items):
        session.add(AssessmentItem(
            assessment_id=assessment.id, owner_id=owner_id, position=position,
            **{k: v for k, v in item.items() if k in _ITEM_FIELDS},
        ))
    session.flush()
    return assessment


def get_latest_assessment(session: Session, owner_id: uuid.UUID, business_id: uuid.UUID):
    """Returns (assessment, items) for the newest assessment of this user's business, or None."""
    stmt = (
        select(ComplianceAssessment)
        .where(ComplianceAssessment.owner_id == owner_id, ComplianceAssessment.business_id == business_id)
        .order_by(ComplianceAssessment.created_at.desc())
        .limit(1)
    )
    assessment = session.scalar(stmt)
    if assessment is None:
        return None
    items = list(session.scalars(
        select(AssessmentItem)
        .where(AssessmentItem.assessment_id == assessment.id, AssessmentItem.owner_id == owner_id)
        .order_by(AssessmentItem.position)
    ))
    return assessment, items


# ------------------------------------------------------------ documents (owner-scoped)
_DOC_CREATE_FIELDS = {"filename", "file_type", "file_size_bytes", "content_sha256"}
_DOC_REVIEW_FIELDS = {
    "document_type", "issue_date", "expiry_date", "fields", "review", "extraction_method",
    "ocr_confidence", "used_ai", "review_status", "review_summary", "reviewed_at",
}


def count_documents(session: Session, owner_id: uuid.UUID, business_id: uuid.UUID) -> int:
    stmt = (select(func.count()).select_from(UploadedDocument)
            .where(UploadedDocument.owner_id == owner_id, UploadedDocument.business_id == business_id))
    return int(session.scalar(stmt) or 0)


def find_duplicate(session: Session, owner_id: uuid.UUID, business_id: uuid.UUID, sha256: str):
    stmt = select(UploadedDocument).where(
        UploadedDocument.owner_id == owner_id, UploadedDocument.business_id == business_id,
        UploadedDocument.content_sha256 == sha256,
    )
    return session.scalar(stmt)


def create_document(session: Session, owner_id: uuid.UUID, business_id: uuid.UUID,
                    data: dict, content: bytes) -> UploadedDocument:
    """Raises PermissionError if the business does not belong to owner_id."""
    if get_business(session, owner_id, business_id) is None:
        raise PermissionError("Business not found for this user.")
    doc = UploadedDocument(
        owner_id=owner_id, business_id=business_id, storage_path="database",
        **{k: v for k, v in data.items() if k in _DOC_CREATE_FIELDS},
    )
    session.add(doc)
    session.flush()
    session.add(DocumentFile(document_id=doc.id, owner_id=owner_id, content=content))
    doc.storage_path = f"database:document_files/{doc.id}"
    session.flush()
    return doc


def get_document(session: Session, owner_id: uuid.UUID, document_id: uuid.UUID) -> Optional[UploadedDocument]:
    stmt = select(UploadedDocument).where(
        UploadedDocument.id == document_id, UploadedDocument.owner_id == owner_id
    )
    return session.scalar(stmt)


def get_document_with_content(session: Session, owner_id: uuid.UUID, document_id: uuid.UUID):
    """Returns (document, bytes) or None. Only the owner can read a file."""
    doc = get_document(session, owner_id, document_id)
    if doc is None:
        return None
    content = session.scalar(
        select(DocumentFile.content).where(
            DocumentFile.document_id == doc.id, DocumentFile.owner_id == owner_id
        )
    )
    return (doc, bytes(content)) if content is not None else None


def update_document_review(session: Session, owner_id: uuid.UUID, document_id: uuid.UUID, data: dict):
    doc = get_document(session, owner_id, document_id)
    if doc is None:
        return None
    for key, value in data.items():
        if key in _DOC_REVIEW_FIELDS:
            setattr(doc, key, value)
    session.flush()
    return doc


def delete_document(session: Session, owner_id: uuid.UUID, document_id: uuid.UUID) -> bool:
    doc = get_document(session, owner_id, document_id)
    if doc is None:
        return False
    session.execute(delete(DocumentFile).where(
        DocumentFile.document_id == doc.id, DocumentFile.owner_id == owner_id))
    session.delete(doc)
    session.flush()
    return True