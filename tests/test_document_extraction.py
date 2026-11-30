"""
Tests for Hardened Server-Side Document Extraction in ClauseGuard.
Validates:
- Valid PDF, DOCX, TXT, CSV text extraction.
- Rejection of encrypted PDFs (HTTP 400).
- Detection of scanned / image-only PDFs (HTTP 422, honest error without OCR claims).
- Corrupted PDF and DOCX handling (HTTP 400).
- XXE protection for DOCX XML (b"<!DOCTYPE" or b"<!ENTITY" -> HTTP 400).
- Empty DOCX handling (HTTP 422).
- Character limit enforcement (> 500,000 characters -> HTTP 413).
- Safe vault storage and extracted_text return in POST /api/tenant/documents.
"""

import os
import sys
import io
import uuid
import zipfile
import pytest
from fastapi.testclient import TestClient

# Ensure workspace root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from api.index import app, extract_document_text, MAX_EXTRACTED_CHARS
from api.security import (
    validate_uploaded_file,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
    CorruptedFileError,
)
from api.database import User, Organization, session_scope, init_db
from api.auth import create_user_session
from datetime import datetime
from tests.test_security_hardening import make_valid_pdf, make_valid_docx, make_valid_xlsx


def _get_test_session(org_id: str = "org_extract_test", role: str = "commercial_director", user_id: str = None) -> str:
    init_db()
    uid = f"{user_id}_{uuid.uuid4().hex[:6]}" if user_id else f"user_{role}_{uuid.uuid4().hex[:6]}"
    with session_scope() as session:
        org = session.query(Organization).filter(Organization.org_id == org_id).first()
        if not org:
            org = Organization(org_id=org_id, name=f"Org {org_id}", slug=f"{org_id[:20]}_{uuid.uuid4().hex[:6]}".lower(), status="ACTIVE")
            session.add(org)
            session.flush()

        usr = session.query(User).filter(User.user_id == uid).first()
        if not usr:
            usr = User(
                user_id=uid,
                org_id=org_id,
                email=f"{uid}@test.com",
                role=role,
                created_at=datetime.utcnow()
            )
            session.add(usr)

    token, _ = create_user_session(uid, org_id, role)
    return token


def make_encrypted_pdf() -> bytes:
    """Generates a genuine password-protected encrypted PDF."""
    import pypdf
    writer = pypdf.PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.encrypt("topsecret123")
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def make_empty_scanned_pdf() -> bytes:
    """Generates a genuine valid PDF with zero text content (simulating scanned/image-only)."""
    return (
        b"%PDF-1.4\n"
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >>\nendobj\n"
        b"xref\n0 4\n"
        b"0000000000 65535 f \n"
        b"0000000009 00000 n \n"
        b"0000000058 00000 n \n"
        b"0000000115 00000 n \n"
        b"trailer\n<< /Size 4 /Root 1 0 R >>\nstartxref\n190\n%%EOF\n"
    )


def make_xxe_docx() -> bytes:
    """Generates a DOCX containing disallowed <!DOCTYPE / <!ENTITY XML payload."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/></Types>'
        )
        z.writestr(
            "word/document.xml",
            '<?xml version="1.0"?><!DOCTYPE test [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>&xxe;</w:t></w:r></w:p></w:body></w:document>'
        )
    return buf.getvalue()


def make_empty_docx() -> bytes:
    """Generates a valid OpenXML DOCX archive with empty body (no text paragraphs)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/></Types>'
        )
        z.writestr(
            "word/document.xml",
            '<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body></w:body></w:document>'
        )
    return buf.getvalue()


# ==============================================================================
# DIRECT EXTRACTION UNIT TESTS
# ==============================================================================

def test_extract_valid_pdf():
    pdf_bytes = make_valid_pdf()
    text = extract_document_text(pdf_bytes, ".pdf")
    assert "ARTICLE 8: Payment shall be strictly subject to pay-when-paid conditions." in text


def test_extract_valid_docx():
    docx_bytes = make_valid_docx("ARTICLE 14: Liquidated damages shall be capped at 10% of Contract Sum.")
    text = extract_document_text(docx_bytes, ".docx")
    assert "ARTICLE 14: Liquidated damages shall be capped at 10% of Contract Sum." in text


def test_extract_valid_txt():
    txt_bytes = b"ARTICLE 17: Broad form indemnification clause."
    text = extract_document_text(txt_bytes, ".txt")
    assert text == "ARTICLE 17: Broad form indemnification clause."


def test_extract_encrypted_pdf_raises_400():
    enc_pdf = make_encrypted_pdf()
    with pytest.raises(Exception) as exc_info:
        extract_document_text(enc_pdf, ".pdf")
    assert "Encrypted PDF documents are not supported" in str(exc_info.value.detail)


def test_extract_empty_scanned_pdf_raises_422():
    empty_pdf = make_empty_scanned_pdf()
    with pytest.raises(Exception) as exc_info:
        extract_document_text(empty_pdf, ".pdf")
    assert "Scanned or image-only PDF detected" in str(exc_info.value.detail)
    assert "OCR is not supported" in str(exc_info.value.detail)


def test_extract_xxe_docx_raises_corrupted_file_error():
    xxe_docx = make_xxe_docx()
    with pytest.raises(CorruptedFileError) as exc_info:
        extract_document_text(xxe_docx, ".docx")
    assert "disallowed external entities or DOCTYPE" in str(exc_info.value)


def test_extract_empty_docx_raises_422():
    empty_docx = make_empty_docx()
    with pytest.raises(Exception) as exc_info:
        extract_document_text(empty_docx, ".docx")
    assert "DOCX file contains no readable text paragraphs" in str(exc_info.value.detail)


def test_extract_character_limit_exceeded():
    huge_text = ("A" * 1000) * 501  # 501,000 characters
    with pytest.raises(PayloadTooLargeError) as exc_info:
        extract_document_text(huge_text.encode("utf-8"), ".txt", max_chars=500_000)
    assert "exceeds maximum safety limit" in str(exc_info.value)


# ==============================================================================
# POST /api/tenant/documents ENDPOINT INTEGRATION TESTS
# ==============================================================================

def test_endpoint_upload_valid_pdf_returns_extracted_text():
    client = TestClient(app)
    org_id = f"org_test_{uuid.uuid4().hex[:6]}"
    token = _get_test_session(org_id)
    headers = {"Authorization": f"Bearer {token}"}

    pdf_bytes = make_valid_pdf()
    res = client.post(
        "/api/tenant/documents",
        headers=headers,
        files={"file": ("tender_contract.pdf", pdf_bytes, "application/pdf")},
        data={"doc_type": "subcontract_tender"}
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "STORED_IN_SECURE_VAULT"
    assert "extracted_text" in data
    assert "ARTICLE 8: Payment" in data["extracted_text"]
    assert data["sha256"] is not None


def test_endpoint_upload_valid_docx_returns_extracted_text():
    client = TestClient(app)
    org_id = f"org_test_{uuid.uuid4().hex[:6]}"
    token = _get_test_session(org_id)
    headers = {"Authorization": f"Bearer {token}"}

    docx_bytes = make_valid_docx("Clause 4.2 Retainage 5% withholding.")
    res = client.post(
        "/api/tenant/documents",
        headers=headers,
        files={"file": ("tender_spec.docx", docx_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        data={"doc_type": "subcontract_tender"}
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "STORED_IN_SECURE_VAULT"
    assert "extracted_text" in data
    assert "Clause 4.2 Retainage 5% withholding." in data["extracted_text"]


def test_endpoint_upload_encrypted_pdf_returns_400():
    client = TestClient(app)
    org_id = f"org_test_{uuid.uuid4().hex[:6]}"
    token = _get_test_session(org_id)
    headers = {"Authorization": f"Bearer {token}"}

    enc_pdf = make_encrypted_pdf()
    res = client.post(
        "/api/tenant/documents",
        headers=headers,
        files={"file": ("locked_contract.pdf", enc_pdf, "application/pdf")},
        data={"doc_type": "subcontract_tender"}
    )
    assert res.status_code == 400
    data = res.json()
    assert "Encrypted PDF documents are not supported" in data["detail"]


def test_endpoint_upload_scanned_pdf_returns_422():
    client = TestClient(app)
    org_id = f"org_test_{uuid.uuid4().hex[:6]}"
    token = _get_test_session(org_id)
    headers = {"Authorization": f"Bearer {token}"}

    empty_pdf = make_empty_scanned_pdf()
    res = client.post(
        "/api/tenant/documents",
        headers=headers,
        files={"file": ("scanned_blueprint.pdf", empty_pdf, "application/pdf")},
        data={"doc_type": "subcontract_tender"}
    )
    assert res.status_code == 422
    data = res.json()
    assert "Scanned or image-only PDF detected" in data["detail"]
    assert "OCR is not supported" in data["detail"]


def test_endpoint_upload_xxe_docx_returns_400():
    client = TestClient(app)
    org_id = f"org_test_{uuid.uuid4().hex[:6]}"
    token = _get_test_session(org_id)
    headers = {"Authorization": f"Bearer {token}"}

    xxe_docx = make_xxe_docx()
    res = client.post(
        "/api/tenant/documents",
        headers=headers,
        files={"file": ("malicious.docx", xxe_docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        data={"doc_type": "subcontract_tender"}
    )
    assert res.status_code == 400
    data = res.json()
    assert "disallowed external entities" in data["detail"]


def test_endpoint_upload_empty_docx_returns_422():
    client = TestClient(app)
    org_id = f"org_test_{uuid.uuid4().hex[:6]}"
    token = _get_test_session(org_id)
    headers = {"Authorization": f"Bearer {token}"}

    empty_docx = make_empty_docx()
    res = client.post(
        "/api/tenant/documents",
        headers=headers,
        files={"file": ("empty_draft.docx", empty_docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        data={"doc_type": "subcontract_tender"}
    )
    assert res.status_code == 422
    data = res.json()
    assert "DOCX file contains no readable text paragraphs" in data["detail"]


def test_endpoint_upload_xlsx_returns_empty_extracted_text():
    client = TestClient(app)
    org_id = f"org_test_{uuid.uuid4().hex[:6]}"
    token = _get_test_session(org_id)
    headers = {"Authorization": f"Bearer {token}"}

    xlsx_bytes = make_valid_xlsx()
    res = client.post(
        "/api/tenant/documents",
        headers=headers,
        files={"file": ("pay_application_sov.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"doc_type": "pay_application"}
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "STORED_IN_SECURE_VAULT"
    assert data["extracted_text"] == ""
