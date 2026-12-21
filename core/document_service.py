"""Upload, store, review and list the signed-in user's documents.

owner_id always comes from the server-side session (core.auth.current_user_id).
Business ids and document ids from the browser are always checked against owner_id.
"""
from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, timezone
from typing import Optional

from core.assessment_service import load_latest_assessment
from core.database import get_session
from db import crud
from documents.analyze import analyze_document
from documents.extract import extract
from documents.files import UploadError, validate_upload
from documents.review import review_document

logger = logging.getLogger(__name__)

MAX_DOCUMENTS_PER_BUSINESS = 20


def _latest_requirements(owner_id: uuid.UUID, business_id) -> Optional[list]:
    try:
        assessment = load_latest_assessment(owner_id, str(business_id))
    except Exception:
        logger.warning("Could not load the latest assessment for the checklist comparison")
        return None
    return assessment["requirements"] if assessment else None


def _save_review(owner_id: uuid.UUID, document_id: uuid.UUID, data: dict) -> None:
    data = {**data, "reviewed_at": datetime.now(timezone.utc)}
    with get_session() as session:
        crud.update_document_review(session, owner_id, document_id, data)


def review_stored_document(owner_id: uuid.UUID, document_id: uuid.UUID, use_ai: bool) -> dict:
    """Reads the stored file again and saves a fresh review. Raises LookupError if it is not the user's."""
    with get_session() as session:
        found = crud.get_document_with_content(session, owner_id, document_id)
        if found is None:
            raise LookupError("Document not found.")
        doc, content = found
        kind, business_id = doc.file_type, doc.business_id
        business = crud.get_business(session, owner_id, business_id)
        business_name = business.name if business else ""

    requirements = _latest_requirements(owner_id, business_id)
    try:
        extracted = extract(content, kind)
        analysis = analyze_document(extracted.text, use_ai) if extracted.text.strip() else None
        result = review_document(analysis, extracted, business_name, requirements, date.today())
    except Exception:
        logger.exception("Document review failed")
        _save_review(owner_id, document_id, {
            "review_status": "failed", "review_summary": "The review failed. Please try again with Review again.",
        })
        return {"status": "failed", "summary": "The review failed."}

    _save_review(owner_id, document_id, result)
    return {"status": result["review_status"], "summary": result["review_summary"]}


def upload_document(owner_id: uuid.UUID, business_id: str, filename: str, data: bytes, use_ai: bool) -> dict:
    """Validates, stores and reviews an upload. Raises UploadError with a friendly message."""
    valid = validate_upload(filename, data)
    bid = uuid.UUID(business_id)
    with get_session() as session:
        if crud.count_documents(session, owner_id, bid) >= MAX_DOCUMENTS_PER_BUSINESS:
            raise UploadError(f"You can store up to {MAX_DOCUMENTS_PER_BUSINESS} documents. Please delete one first.")
        if crud.find_duplicate(session, owner_id, bid, valid.sha256) is not None:
            raise UploadError("This file has already been uploaded.")
        doc = crud.create_document(session, owner_id, bid, {
            "filename": valid.filename, "file_type": valid.kind,
            "file_size_bytes": valid.size, "content_sha256": valid.sha256,
        }, data)
        doc_id = doc.id
    result = review_stored_document(owner_id, doc_id, use_ai)
    result["filename"] = valid.filename
    return result


def list_documents_view(owner_id: uuid.UUID, business_id: str) -> list[dict]:
    with get_session() as session:
        docs = crud.list_documents(session, owner_id, uuid.UUID(business_id))
        view = [{
            "id": str(d.id), "filename": d.filename, "file_type": d.file_type, "size": d.file_size_bytes,
            "uploaded_at": d.uploaded_at, "document_type": d.document_type,
            "issue_date": d.issue_date, "expiry_date": d.expiry_date,
            "review_status": d.review_status, "review_summary": d.review_summary or "",
            "fields": dict(d.fields or {}), "review": dict(d.review or {}),
            "extraction_method": d.extraction_method, "ocr_confidence": d.ocr_confidence,
            "used_ai": d.used_ai,
        } for d in docs]
    return sorted(view, key=lambda d: d["uploaded_at"], reverse=True)


def delete_document(owner_id: uuid.UUID, document_id: uuid.UUID) -> bool:
    with get_session() as session:
        return crud.delete_document(session, owner_id, document_id)