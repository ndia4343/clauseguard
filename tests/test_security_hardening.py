"""
ClauseGuard Security Hardening & Secret Hygiene Test Suite (Stage 4).

Verifies 4 commercial security guardrails:
1. Strict CORS origin validation (no wildcards with credentials, supports origin regex).
2. Magic-byte file signature verification and 15MB size enforcement.
3. API endpoints rejection of spoofed, corrupted, or null-byte payloads (HTTP 400, 413, 415).
4. Centralized environment configuration and secret hygiene (never leaks keys or server paths).
"""

import os
import sys
import io
import uuid
import zipfile
from datetime import datetime
import pytest
from fastapi.testclient import TestClient

# Ensure workspace root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from api.database import User, Organization, session_scope, init_db
from api.auth import create_user_session

from api.security import (
    MAX_FILE_SIZE_BYTES,
    DEFAULT_ALLOWED_ORIGINS,
    get_allowed_origins,
    get_allowed_origin_regex,
    get_gemini_model,
    DEFAULT_GEMINI_MODEL,
    SUPPORTED_GEMINI_MODELS,
    validate_uploaded_file,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
    CorruptedFileError,
    mask_secret,
    sanitize_error_detail,
)
from api.index import app
from api.repository import TenantContext


# ==============================================================================
# TEST FIXTURES & PAYLOAD GENERATORS
# ==============================================================================

def make_valid_pdf(num_pages: int = 1) -> bytes:
    """Generates a genuine valid PDF document with contract text stream."""
    text_content = "ARTICLE 8: Payment shall be strictly subject to pay-when-paid conditions."
    stream_bytes = f"BT /F1 12 Tf 72 700 Td ({text_content}) Tj ET".encode("latin-1")
    length = len(stream_bytes)
    pdf_content = (
        b"%PDF-1.4\n"
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n"
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
        b"5 0 obj\n<< /Length " + str(length).encode("ascii") + b" >>\nstream\n"
        + stream_bytes + b"\nendstream\nendobj\n"
        b"xref\n0 6\n"
        b"0000000000 65535 f \n"
        b"0000000009 00000 n \n"
        b"0000000058 00000 n \n"
        b"0000000115 00000 n \n"
        b"0000000244 00000 n \n"
        b"0000000318 00000 n \n"
        b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n490\n%%EOF\n"
    )
    return pdf_content


def make_valid_docx(clause_text: str = "ARTICLE 8: Payment shall be net 30 days.") -> bytes:
    """Generates a genuine valid OpenXML .docx archive containing word/document.xml."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '</Types>'
        )
        z.writestr(
            "word/document.xml",
            f'<?xml version="1.0" encoding="UTF-8"?>'
            f'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f'<w:body><w:p><w:r><w:t>{clause_text}</w:t></w:r></w:p></w:body>'
            f'</w:document>'
        )
    return buf.getvalue()


def make_valid_xlsx() -> bytes:
    """Generates a genuine valid OpenXML .xlsx archive containing xl/workbook.xml."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>'
        )
        z.writestr("xl/workbook.xml", '<?xml version="1.0" encoding="UTF-8"?><workbook/>')
    return buf.getvalue()


# ==============================================================================
# 1. STRICT CORS CONFIGURATION TESTS
# ==============================================================================

def test_cors_default_origins():
    """Confirms default allowed origins when ALLOWED_ORIGINS env is unset."""
    old_env = os.environ.pop("ALLOWED_ORIGINS", None)
    try:
        origins = get_allowed_origins()
        assert "http://localhost:3000" in origins
        assert "http://127.0.0.1:3000" in origins
        assert "*" not in origins
    finally:
        if old_env is not None:
            os.environ["ALLOWED_ORIGINS"] = old_env


def test_cors_wildcard_stripping():
    """Guarantees wildcard '*' is stripped to prevent credentialed CORS vulnerabilities."""
    old_env = os.environ.get("ALLOWED_ORIGINS")
    try:
        os.environ["ALLOWED_ORIGINS"] = "*,http://builder-portal.internal.com,*"
        origins = get_allowed_origins()
        assert "*" not in origins
        assert "http://builder-portal.internal.com" in origins
    finally:
        if old_env is not None:
            os.environ["ALLOWED_ORIGINS"] = old_env
        else:
            os.environ.pop("ALLOWED_ORIGINS", None)


def test_cors_origin_regex_configuration():
    """Validates regex pattern matching for preview environments."""
    old_env = os.environ.get("ALLOWED_ORIGIN_REGEX")
    try:
        os.environ["ALLOWED_ORIGIN_REGEX"] = r"^https:\/\/.*\.vercel\.app$"
        regex = get_allowed_origin_regex()
        assert regex == r"^https:\/\/.*\.vercel\.app$"
    finally:
        if old_env is not None:
            os.environ["ALLOWED_ORIGIN_REGEX"] = old_env
        else:
            os.environ.pop("ALLOWED_ORIGIN_REGEX", None)


def test_cors_middleware_allowed_origin():
    """Tests live FastAPI TestClient to verify allowed origin gets CORS response header."""
    client = TestClient(app)
    response = client.get("/api/health", headers={"Origin": "http://localhost:3000"})
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert response.headers.get("access-control-allow-credentials") == "true"


def test_cors_middleware_untrusted_origin_rejected():
    """Tests live FastAPI TestClient to verify untrusted origin does NOT receive allow header."""
    client = TestClient(app)
    response = client.get("/api/health", headers={"Origin": "http://evil-attacker.example.com"})
    assert response.status_code == 200
    # Starlette CORSMiddleware does NOT set access-control-allow-origin for unauthorized origins
    assert response.headers.get("access-control-allow-origin") != "http://evil-attacker.example.com"


# ==============================================================================
# 2. MAGIC-BYTE FILE SIGNATURE & CONTENT VALIDATION TESTS
# ==============================================================================

def test_magic_bytes_valid_pdf():
    """Confirms genuine PDF passes magic byte inspection."""
    pdf_bytes = make_valid_pdf()
    res = validate_uploaded_file(pdf_bytes, "subcontract_tender.pdf")
    assert res["status"] == "VALIDATED"
    assert res["detected_mime_type"] == "application/pdf"
    assert res["extension"] == ".pdf"
    assert len(res["sha256"]) == 64


def test_magic_bytes_spoofed_pdf_rejected():
    """Rejects spoofed PDF (shell script or executable renamed to .pdf)."""
    fake_pdf = b"#!/bin/bash\nrm -rf / --no-preserve-root\n"
    with pytest.raises(UnsupportedMediaTypeError) as exc_info:
        validate_uploaded_file(fake_pdf, "malicious_script.pdf")
    assert "Invalid PDF signature" in str(exc_info.value)


def test_magic_bytes_valid_docx():
    """Confirms genuine OpenXML DOCX archive passes inspection."""
    docx_bytes = make_valid_docx()
    res = validate_uploaded_file(docx_bytes, "fitout_specification.docx")
    assert res["status"] == "VALIDATED"
    assert "wordprocessingml" in res["detected_mime_type"]


def test_magic_bytes_spoofed_docx_rejected():
    """Rejects non-zip file or zip archive missing word/ internal directory."""
    # Case A: Plain text disguised as docx
    fake_docx_plain = b"This is just plain text, not a zip file."
    with pytest.raises(UnsupportedMediaTypeError) as exc_info:
        validate_uploaded_file(fake_docx_plain, "fake.docx")
    assert "not a valid OpenXML ZIP package" in str(exc_info.value)

    # Case B: Real zip archive but without word/ structure
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("evil_payload.sh", "echo owned")
    spoofed_zip = buf.getvalue()

    with pytest.raises(UnsupportedMediaTypeError) as exc_info:
        validate_uploaded_file(spoofed_zip, "spoofed.docx")
    assert "missing required 'word/' document structure" in str(exc_info.value)


def test_magic_bytes_valid_xlsx():
    """Confirms genuine OpenXML XLSX spreadsheet archive passes inspection."""
    xlsx_bytes = make_valid_xlsx()
    res = validate_uploaded_file(xlsx_bytes, "sov_rate_card.xlsx")
    assert res["status"] == "VALIDATED"
    assert "spreadsheetml" in res["detected_mime_type"]


def test_magic_bytes_spoofed_xlsx_rejected():
    """Rejects zip file missing xl/ directory with .xlsx extension."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("data.txt", "some random data")
    spoofed_zip = buf.getvalue()

    with pytest.raises(UnsupportedMediaTypeError) as exc_info:
        validate_uploaded_file(spoofed_zip, "spoofed.xlsx")
    assert "missing required 'xl/' workbook structure" in str(exc_info.value)


def test_magic_bytes_valid_text_and_csv():
    """Confirms clean UTF-8 text and CSV files pass validation."""
    valid_txt = "ARTICLE 1: Scope of Work\nContractor shall supply all labor.".encode("utf-8")
    res_txt = validate_uploaded_file(valid_txt, "scope.txt")
    assert res_txt["status"] == "VALIDATED"
    assert res_txt["detected_mime_type"] == "text/plain"

    valid_csv = "Item,Description,Rate\n1,Demolition,45.00\n".encode("utf-8")
    res_csv = validate_uploaded_file(valid_csv, "boq_schedule.csv")
    assert res_csv["status"] == "VALIDATED"
    assert res_csv["detected_mime_type"] == "text/csv"


def test_magic_bytes_binary_null_byte_text_rejected():
    """Rejects binary payload disguised as text/csv (presence of null bytes)."""
    binary_disguised = b"Plain looking text\x00\x01\x02\x03\x04\x00with null bytes"
    with pytest.raises(UnsupportedMediaTypeError) as exc_info:
        validate_uploaded_file(binary_disguised, "trojan.txt")
    assert "Binary payload detected" in str(exc_info.value)


def test_unsupported_file_extensions_rejected():
    """Rejects unsupported extensions like .exe, .sh, .bin, .js."""
    for bad_ext in [".exe", ".sh", ".bin", ".js", ".bat"]:
        with pytest.raises(UnsupportedMediaTypeError) as exc_info:
            validate_uploaded_file(b"content", f"payload{bad_ext}")
        assert "Unsupported file extension" in str(exc_info.value)


def test_file_size_limit_15mb():
    """Rejects payloads exceeding the 15 MB threshold with PayloadTooLargeError."""
    # 16 MB dummy payload
    oversized_bytes = b"0" * (16 * 1024 * 1024)
    with pytest.raises(PayloadTooLargeError) as exc_info:
        validate_uploaded_file(oversized_bytes, "giant_contract.pdf")
    assert "exceeds maximum allowed limit" in str(exc_info.value)


def test_corrupted_empty_file_rejected():
    """Rejects zero-byte uploaded payloads with CorruptedFileError."""
    with pytest.raises(CorruptedFileError) as exc_info:
        validate_uploaded_file(b"", "empty_document.pdf")
    assert "Uploaded file payload is empty" in str(exc_info.value)


# ==============================================================================
# 3. ENDPOINT INTEGRATION & SPOOFING REJECTION TESTS
# ==============================================================================

def test_api_audit_contract_valid_pdf_upload():
    """Tests POST /api/audit-contract with genuine PDF file."""
    client = TestClient(app)
    pdf_bytes = make_valid_pdf(num_pages=1)
    response = client.post(
        "/api/audit-contract",
        files={"file": ("contract_spec.pdf", pdf_bytes, "application/pdf")},
        data={"project_reference": "Solar Farm EPC Tender"}
    )
    assert response.status_code == 200
    data = response.json()
    assert "project_reference" in data
    assert "red_flag_clauses" in data
    assert "overall_contract_risk_score" in data
    assert data["total_pages_scanned"] >= 1
    assert data["faiss_chunks_indexed"] >= 1


def test_api_audit_contract_valid_docx_upload():
    """Tests POST /api/audit-contract with genuine OpenXML DOCX archive."""
    client = TestClient(app)
    docx_bytes = make_valid_docx("ARTICLE 8: Payment shall be strictly subject to pay-when-paid conditions.")
    response = client.post(
        "/api/audit-contract",
        files={"file": ("commercial_agreement.docx", docx_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        data={"project_reference": "Commercial Joinery Subcontract"}
    )
    assert response.status_code == 200
    data = response.json()
    assert "project_reference" in data
    assert "red_flag_clauses" in data
    assert "overall_contract_risk_score" in data
    assert data["total_pages_scanned"] >= 1
    assert data["faiss_chunks_indexed"] >= 1


def test_api_audit_contract_spoofed_pdf_returns_415():
    """Tests POST /api/audit-contract returns HTTP 415 when fake PDF bytes are uploaded."""
    client = TestClient(app)
    fake_pdf = b"MZ\x90\x00\x03\x00\x00\x00FakeWindowsExecutable"
    response = client.post(
        "/api/audit-contract",
        files={"file": ("disguised_executable.pdf", fake_pdf, "application/pdf")}
    )
    assert response.status_code == 415
    data = response.json()
    assert data["error"] == "UnsupportedMediaType"
    assert "Invalid PDF signature" in data["detail"]


def test_api_audit_contract_null_byte_override_returns_400():
    """Tests POST /api/audit-contract returns HTTP 400 when contract_text_override has null bytes."""
    client = TestClient(app)
    response = client.post(
        "/api/audit-contract",
        data={"contract_text_override": "Valid looking text with hidden \x00 binary null byte " * 5}
    )
    assert response.status_code == 400
    assert "null bytes detected" in response.json()["detail"]


def test_api_audit_construction_null_bytes_rejected():
    """Tests POST /api/audit/construction returns HTTP 400 when document_text contains null bytes."""
    client = TestClient(app)
    payload = {
        "doc_type": "subcontract_tender",
        "project_reference": "Office Fit-Out",
        "document_text": "Clause 1.1: Scope\x00BinaryInjectedData",
        "currency": "USD"
    }
    response = client.post("/api/audit/construction", json=payload)
    assert response.status_code == 400
    assert "null bytes detected" in response.json()["detail"]


def _get_test_session(org_id: str, role: str = "commercial_director", user_id: str = None) -> str:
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


def test_tenant_document_vault_lifecycle():
    """
    Tests secure document storage in tenant vault:
    1. Upload valid PDF with authenticated session -> 200 OK & STORED_IN_SECURE_VAULT.
    2. Download file bytes via GET /api/tenant/documents/{doc_id} -> matching bytes.
    3. Cross-tenant access attempt -> 403 Forbidden.
    4. Delete document -> 200 DELETED.
    """
    client = TestClient(app)
    org_a = f"org_sec_a_{uuid.uuid4().hex[:4]}"
    org_b = f"org_sec_b_{uuid.uuid4().hex[:4]}"
    token_a = _get_test_session(org_a, "commercial_director", "user_alpha")
    token_b = _get_test_session(org_b, "commercial_director", "user_beta")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    pdf_bytes = make_valid_pdf()

    # 1. Upload genuine PDF
    upload_res = client.post(
        "/api/tenant/documents",
        headers=headers_a,
        files={"file": ("contract_vault_test.pdf", pdf_bytes, "application/pdf")},
        data={"doc_type": "subcontract_tender"}
    )
    assert upload_res.status_code == 200
    upload_data = upload_res.json()
    assert upload_data["status"] == "STORED_IN_SECURE_VAULT"
    doc_id = upload_data["doc_id"]
    assert doc_id.startswith("DOC-")

    # 2. Download from Org A (Owner)
    dl_res = client.get(f"/api/tenant/documents/{doc_id}", headers=headers_a)
    assert dl_res.status_code == 200
    assert dl_res.content == pdf_bytes

    # 3. Download attempt from Org B (Cross-Tenant Breach Attempt) -> 403
    cross_res = client.get(f"/api/tenant/documents/{doc_id}", headers=headers_b)
    assert cross_res.status_code == 403

    # 4. Delete document
    del_res = client.delete(f"/api/tenant/documents/{doc_id}", headers=headers_a)
    assert del_res.status_code == 200
    assert del_res.json()["status"] == "DELETED"


def test_tenant_document_vault_spoofed_file_returns_415():
    """Tests POST /api/tenant/documents rejects spoofed files before writing to vault."""
    client = TestClient(app)
    org_id = f"org_vault_{uuid.uuid4().hex[:4]}"
    token = _get_test_session(org_id, "commercial_director", "user_1")
    headers = {"Authorization": f"Bearer {token}"}
    fake_pdf = b"malicious shell script disguised as pdf"

    res = client.post(
        "/api/tenant/documents",
        headers=headers,
        files={"file": ("injected.pdf", fake_pdf, "application/pdf")},
        data={"doc_type": "subcontract_tender"}
    )
    assert res.status_code == 415
    assert res.json()["error"] == "UnsupportedMediaType"


# ==============================================================================
# 4. SECRET HYGIENE & LOG SANITIZATION TESTS
# ==============================================================================

def test_secret_masking():
    """Confirms mask_secret masks API keys properly without leaking sensitive credentials."""
    assert mask_secret(None) == "[NOT_CONFIGURED]"
    assert mask_secret("") == "[NOT_CONFIGURED]"
    assert mask_secret("your_gemini_api_key_here") == "[NOT_CONFIGURED]"
    assert mask_secret("short") == "[MASKED]"

    # Real key shape
    real_key = "AIzaSyD-1234567890abcdefghijklmnopqrstuv"
    masked = mask_secret(real_key)
    assert masked == "AIza...stuv"
    assert "1234567890" not in masked


def test_error_sanitization():
    """Confirms sanitize_error_detail redacts keys, passwords, and internal paths."""
    # API key leak attempt
    raw_key_err = Exception("Failed connecting to Gemini with key=AIzaSyD-secret_api_key_123")
    sanitized = sanitize_error_detail(raw_key_err)
    assert "AIzaSyD-secret_api_key_123" not in sanitized
    assert "key=[REDACTED]" in sanitized

    # Database connection string password leak attempt
    raw_db_err = Exception("OperationalError: postgresql://admin:super_secret_password@db.supabase.co:5432/main")
    sanitized_db = sanitize_error_detail(raw_db_err)
    assert "super_secret_password" not in sanitized_db
    assert "[REDACTED]" in sanitized_db

    # Windows file path leak
    raw_path_err = Exception("IOError: file not found at C:\\Users\\Administrator\\clauseguard\\private.key")
    sanitized_path = sanitize_error_detail(raw_path_err)
    assert "C:\\Users\\Administrator" not in sanitized_path
    assert "[REDACTED_PATH]" in sanitized_path


def test_health_endpoint_never_leaks_secrets():
    """Confirms /api/health returns security telemetry without exposing raw environment values."""
    client = TestClient(app)
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["security_hardened"] is True
    assert isinstance(data["cors_allowed_origins"], list)
    assert data["max_upload_size_bytes"] == 15 * 1024 * 1024
    # Ensure boolean flags are used instead of exposing keys
    assert isinstance(data["gemini_api_configured"], bool)
    assert isinstance(data["resend_api_configured"], bool)
    assert "AIza" not in str(data)
    assert data["configured_gemini_model"] == "gemini-3.5-flash-lite"
    assert data["gemini_embedding_model"] == "models/gemini-embedding-001"


def test_gemini_model_configuration_and_fallbacks():
    """Validates configurable GEMINI_MODEL defaulting to gemini-3.5-flash-lite and supporting gemini-3.8-flash."""
    old_model = os.environ.get("GEMINI_MODEL")
    try:
        # Default when unset
        os.environ.pop("GEMINI_MODEL", None)
        assert get_gemini_model() == "gemini-3.5-flash-lite"
        assert DEFAULT_GEMINI_MODEL == "gemini-3.5-flash-lite"

        # Explicit configuration of gemini-3.8-flash
        os.environ["GEMINI_MODEL"] = "gemini-3.8-flash"
        assert get_gemini_model() == "gemini-3.8-flash"

        # With models/ prefix
        os.environ["GEMINI_MODEL"] = "models/gemini-3.8-flash"
        assert get_gemini_model() == "gemini-3.8-flash"

        # Unsupported or retired model falls back safely
        os.environ["GEMINI_MODEL"] = "deprecated-retired-model"
        assert get_gemini_model() == "gemini-3.5-flash-lite"

        os.environ["GEMINI_MODEL"] = "some-random-unknown-model"
        assert get_gemini_model() == "gemini-3.5-flash-lite"
    finally:
        if old_model is not None:
            os.environ["GEMINI_MODEL"] = old_model
        else:
            os.environ.pop("GEMINI_MODEL", None)

