"""
ClauseGuard Critical Security Remediation (Pre-Merge) Test Suite.

Verifies:
1. Unauthenticated HTTP calls to /api/send-brief are strictly rejected with HTTP 401.
2. CRLF injection in SendBriefRequest recipient_email is rejected by schema validator.
3. HTML injection (XSS) in executive brief dispatch is escaped via html.escape.
4. Production mode enforces mandatory verified sessions on /api/tenant/* and rejects raw X-Tenant-Org-ID headers.
5. Path traversal sequence '..' in TenantContext.org_id is rejected.
6. Zip bomb (excessive uncompressed size / compression ratio) and Zip Slip (..) are rejected.
7. DOCX XML entity expansion (XXE / DOCTYPE) is rejected.
8. Standard OWASP HTTP security headers are present on all responses.
9. Production mode requires high-entropy AUTH_SECRET_KEY (>= 32 chars).
10. Session identity mismatch in verify_active_session is rejected with AuthSecurityError.
"""

import os
import sys
import io
import zipfile
import uuid
import pytest
from unittest.mock import patch, MagicMock
from datetime import datetime
from fastapi.testclient import TestClient

# Ensure workspace root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from api.index import app
from api.security import (
    validate_uploaded_file,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
    CorruptedFileError,
)
from api.auth import (
    create_signed_token_string,
    create_user_session,
    verify_active_session,
    get_auth_secret_key,
    is_production_mode,
    AuthSecurityError,
    ProductionAuthConfigurationError,
    ensure_seeded_demo_accounts,
)
from api.repository import TenantContext
from api.database import init_db, session_scope, Organization, User, UserSession

client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_security_tests():
    init_db(backup=False)
    ensure_seeded_demo_accounts()


# ==============================================================================
# 1. SEND-BRIEF AUTHENTICATION, CRLF & HTML INJECTION REMEDIATION
# ==============================================================================

def test_unauthenticated_http_send_brief_rejected():
    """Unauthenticated HTTP callers attempting to dispatch an executive brief receive HTTP 401."""
    payload = {
        "recipient_email": "director@contractor.com",
        "project_name": "Solar Subcontract",
        "contract_risk_score": 85,
        "commercial_grade": "CRITICAL_RISK (D)",
        "critical_red_flags_count": 0,
        "high_priority_gaps_count": 0,
        "executive_summary": "Risk summary",
        "red_flags": []
    }
    # No Authorization header or cookie
    res = client.post("/api/send-brief", json=payload)
    assert res.status_code == 401
    assert "Authentication required" in res.json()["detail"]


def test_send_brief_crlf_injection_rejected():
    """CRLF newline injection into recipient_email is rejected by Pydantic validator."""
    malicious_payload = {
        "recipient_email": "director@contractor.com\r\nBcc: attacker@evil.com",
        "project_name": "Test Project",
        "contract_risk_score": 50,
        "commercial_grade": "A"
    }
    res = client.post("/api/send-brief", json=malicious_payload)
    assert res.status_code == 422  # Pydantic validation error


def test_send_brief_html_injection_escaped():
    """HTML tags and script injection in project_name or redlines are sanitized via html.escape."""
    from api.index import send_executive_brief, SendBriefRequest
    import asyncio

    req = SendBriefRequest(
        recipient_email="director@safebuilders.com",
        project_name="<script>alert('XSS')</script> Commercial Mall",
        executive_summary="<img src=x onerror=alert('PWNED')> Summary",
        red_flags=[
            {
                "clause_id": "<b style='color:red;'>14.1</b>",
                "clause_title": "<iframe src='evil.com'></iframe>",
                "commercial_risk_analysis": "<svg onload=alert(1)>",
                "recommended_redline": "<script>steal()</script>"
            }
        ]
    )

    # Calling send_executive_brief directly in simulated mode
    res = asyncio.run(send_executive_brief(req, raw_request=None, auth_user=None))
    assert res.status == "SIMULATED"
    html_out = res.html_preview

    # Assert raw HTML injection tags are NOT present in output
    assert "<script>alert('XSS')</script>" not in html_out
    assert "<img src=x onerror=alert('PWNED')>" not in html_out
    assert "<iframe src='evil.com'></iframe>" not in html_out
    assert "<svg onload=alert(1)>" not in html_out

    # Assert escaped entities ARE present
    assert "&lt;script&gt;alert(&#x27;XSS&#x27;)&lt;/script&gt;" in html_out
    assert "&lt;img src=x onerror=alert(&#x27;PWNED&#x27;)&gt;" in html_out
    assert "&lt;iframe src=&#x27;evil.com&#x27;&gt;&lt;/iframe&gt;" in html_out


# ==============================================================================
# 2. PRODUCTION MODE TENANT HEADER SPOOFING REJECTION
# ==============================================================================

def test_production_mode_rejects_unauthenticated_tenant_headers():
    """
    In production mode (e.g. VERCEL=1 or ENVIRONMENT=production), callers cannot
    access tenant documents or audits by merely supplying X-Tenant-Org-ID.
    """
    with patch.dict(os.environ, {"VERCEL": "1", "AUTH_SECRET_KEY": "a" * 32}):
        headers = {"X-Tenant-Org-ID": "victim_organization"}

        # 1. Listing tenant audits without token returns 401
        res_audits = client.get("/api/tenant/audits", headers=headers)
        assert res_audits.status_code == 401

        # 2. Reading tenant documents without token returns 401
        res_doc = client.get("/api/tenant/documents/DOC-12345", headers=headers)
        assert res_doc.status_code == 401

        # 3. Deleting tenant documents without token returns 401
        res_del = client.delete("/api/tenant/documents/DOC-12345", headers=headers)
        assert res_del.status_code == 401


# ==============================================================================
# 3. PATH TRAVERSAL IN TENANT CONTEXT & VAULT
# ==============================================================================

def test_tenant_context_path_traversal_rejected():
    """TenantContext rejects path traversal sequence '..' in org_id."""
    with pytest.raises(ValueError, match="Path traversal sequence"):
        TenantContext(org_id="../escaped_org")

    with pytest.raises(ValueError, match="Path traversal sequence"):
        TenantContext(org_id="org/../../etc")


# ==============================================================================
# 4. ZIP BOMB & ZIP SLIP (PATH TRAVERSAL) UPLOAD PROTECTION
# ==============================================================================

def test_zip_slip_path_traversal_in_docx_rejected():
    """DOCX files containing path traversal member filenames (Zip Slip) are rejected."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("../evil_script.sh", "echo pwned")
        z.writestr("word/document.xml", "<w:document><w:body/></w:document>")

    with pytest.raises(UnsupportedMediaTypeError, match="unsafe path traversal"):
        validate_uploaded_file(buf.getvalue(), "exploit.docx")


def test_zip_bomb_excessive_uncompressed_size_rejected():
    """ZIP archives with excessive uncompressed size (> 50 MB) raise PayloadTooLargeError."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        # Create a single member with declared size exceeding 50 MB
        z.writestr("word/large.dat", b"0" * (51 * 1024 * 1024))

    with pytest.raises(PayloadTooLargeError, match="Decompressed archive size exceeds"):
        validate_uploaded_file(buf.getvalue(), "bomb.docx")


def test_docx_xxe_entity_injection_rejected():
    """DOCX containing XML DOCTYPE or ENTITY definitions is rejected with CorruptedFileError."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(
            "word/document.xml",
            '<?xml version="1.0"?><!DOCTYPE root [<!ENTITY test SYSTEM "file:///etc/passwd">]><root>&test;</root>'
        )

    res = client.post(
        "/api/audit-contract",
        files={"file": ("xxe.docx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
    )
    assert res.status_code == 400
    assert "disallowed external entities" in res.json()["detail"] or "Corrupted" in res.json().get("error", "")


# ==============================================================================
# 5. OWASP HTTP SECURITY HEADERS
# ==============================================================================

def test_security_headers_present_on_all_responses():
    """All API responses include standard OWASP HTTP security headers."""
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "DENY"
    assert res.headers["X-XSS-Protection"] == "1; mode=block"
    assert res.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "geolocation=()" in res.headers["Permissions-Policy"]


# ==============================================================================
# 6. PRODUCTION SECRET ENTROPY & SESSION INTEGRITY
# ==============================================================================

def test_production_mode_fails_closed_on_weak_secret():
    """In production mode, AUTH_SECRET_KEY with less than 32 characters raises ProductionAuthConfigurationError."""
    with patch.dict(os.environ, {"ENVIRONMENT": "production", "AUTH_SECRET_KEY": "too_short_key"}):
        assert is_production_mode() is True
        with pytest.raises(ProductionAuthConfigurationError, match="at least 32 characters"):
            get_auth_secret_key()


def test_session_identity_mismatch_rejected():
    """verify_active_session rejects tokens where user_id or org_id does not match the session record."""
    org_id = f"org_vic_{uuid.uuid4().hex[:6]}"
    uid = f"user_vic_{uuid.uuid4().hex[:6]}"
    secret = get_auth_secret_key()

    # Create real session in database for user_victim in org_victim
    with session_scope() as session:
        org = Organization(org_id=org_id, name="Victim Org", slug=org_id, status="ACTIVE")
        session.add(org)
        usr = User(user_id=uid, org_id=org_id, email=f"{uid}@org.com", role="commercial_director")
        session.add(usr)
        session.flush()

    token, payload = create_user_session(uid, org_id, "commercial_director")

    # Tamper payload: change user_id to attacker while keeping the same session_id signed with same secret
    tampered_payload = dict(payload)
    tampered_payload["user_id"] = "user_attacker"
    tampered_token = create_signed_token_string(tampered_payload, secret)

    # Verification must reject due to identity mismatch between token and database session record
    with pytest.raises(AuthSecurityError, match="Session identity mismatch"):
        verify_active_session(tampered_token)


# ==============================================================================
# 7. REGRESSION TESTS: X-TENANT REJECTION, PLAYBOOK ROLLBACK & PERSISTENCE,
#    LATEST DIRECTOR SIGNOFF POLICY, AND RESEND_FROM_EMAIL CONFIG
# ==============================================================================

def _create_test_session(org_id: str, role: str = "commercial_director", user_id: str = None):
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
    return uid, token


def test_unauthenticated_tenant_header_fails_with_401_in_development():
    """Unauthenticated X-Tenant-Org-ID fails with 401 even when ENVIRONMENT/VERCEL are unset."""
    with patch.dict(os.environ, {"ENVIRONMENT": "", "VERCEL": "", "NODE_ENV": ""}, clear=False):
        res = client.get("/api/tenant/audits", headers={"X-Tenant-Org-ID": "dev_test_org"})
        assert res.status_code == 401
        assert "Authentication required" in res.json()["detail"]


def test_playbook_rollback_returns_version_and_deserialized_thresholds():
    """Playbook rollback returns version, active_version, and deserialized thresholds dictionary."""
    org_id = f"org_pb_{uuid.uuid4().hex[:6]}"
    uid, token = _create_test_session(org_id, role="commercial_director")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Update FIDIC playbook to version 1
    v1_thresh = {
        "currency": "AED",
        "max_liquidated_damages_cap_pct": 8.0,
        "allow_pay_if_paid": False,
        "allow_uncapped_indemnity": False,
        "require_material_escalation": True,
        "standard_overhead_markup_pct": 12.0,
        "standard_profit_markup_pct": 6.0,
        "min_general_liability_per_occurrence": 2000000.0,
        "min_general_liability_aggregate": 4000000.0,
        "min_umbrella_liability": 5000000.0,
        "require_workers_comp": True,
        "require_additional_insured": True,
        "require_waiver_of_subrogation": True,
        "min_retention_pct": 5.0,
        "max_retention_pct": 10.0,
        "notice_window_days": 21
    }
    res_v1 = client.post(
        "/api/construction/playbooks",
        json={"contract_standard": "FIDIC", "thresholds": v1_thresh, "change_summary": "v1 update"},
        headers=headers
    )
    assert res_v1.status_code == 200
    assert res_v1.json()["version"] == 1

    # 2. Update FIDIC playbook to version 2 with different max_liquidated_damages_cap_pct
    v2_thresh = dict(v1_thresh)
    v2_thresh["max_liquidated_damages_cap_pct"] = 15.0
    res_v2 = client.post(
        "/api/construction/playbooks",
        json={"contract_standard": "FIDIC", "thresholds": v2_thresh, "change_summary": "v2 update"},
        headers=headers
    )
    assert res_v2.status_code == 200
    assert res_v2.json()["version"] == 2

    # 3. Rollback to version 1
    res_rb = client.post("/api/construction/playbooks/FIDIC/rollback/1", headers=headers)
    assert res_rb.status_code == 200
    rb_data = res_rb.json()
    assert rb_data["status"] == "PLAYBOOK_ROLLED_BACK"
    assert rb_data["version"] == 1
    assert rb_data["active_version"] == 1
    assert isinstance(rb_data["thresholds"], dict)
    assert rb_data["thresholds"]["max_liquidated_damages_cap_pct"] == 8.0
    assert rb_data["thresholds"]["notice_window_days"] == 21


def test_playbook_save_get_audit_persistence_and_isolation():
    """
    Playbook save -> GET reload -> /api/audit/construction uses saved thresholds
    -> persists across re-init -> isolated across orgs.
    """
    org_a = f"org_pba_{uuid.uuid4().hex[:6]}"
    org_b = f"org_pbb_{uuid.uuid4().hex[:6]}"
    _, token_a = _create_test_session(org_a, role="commercial_director")
    _, token_b = _create_test_session(org_b, role="commercial_director")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # 1. Org A saves custom FIDIC playbook with LD cap of 7.0%
    thresh_a = {
        "currency": "AED",
        "max_liquidated_damages_cap_pct": 7.0,
        "allow_pay_if_paid": False,
        "allow_uncapped_indemnity": False,
        "require_material_escalation": True,
        "standard_overhead_markup_pct": 11.0,
        "standard_profit_markup_pct": 5.5,
        "min_general_liability_per_occurrence": 2000000.0,
        "min_general_liability_aggregate": 4000000.0,
        "min_umbrella_liability": 5000000.0,
        "require_workers_comp": True,
        "require_additional_insured": True,
        "require_waiver_of_subrogation": True,
        "min_retention_pct": 5.0,
        "max_retention_pct": 10.0,
        "notice_window_days": 28
    }
    res_save = client.post(
        "/api/construction/playbooks",
        json={"contract_standard": "FIDIC", "thresholds": thresh_a, "change_summary": "Org A custom FIDIC"},
        headers=headers_a
    )
    assert res_save.status_code == 200

    # 2. GET reload by Org A shows custom thresholds
    res_get_a = client.get("/api/construction/playbooks", headers=headers_a)
    assert res_get_a.status_code == 200
    playbooks_a = res_get_a.json()["playbooks"]
    assert playbooks_a["FIDIC"]["max_liquidated_damages_cap_pct"] == 7.0

    # 3. Org B GET reload sees standard preset (10.0%), proving org isolation
    res_get_b = client.get("/api/construction/playbooks", headers=headers_b)
    assert res_get_b.status_code == 200
    playbooks_b = res_get_b.json()["playbooks"]
    assert playbooks_b["FIDIC"]["max_liquidated_damages_cap_pct"] == 10.0

    # 4. /api/audit/construction by Org A without explicit thresholds uses Org A's saved thresholds (7.0%)
    # Document has 9% LD cap. Under standard 10%, 9% wouldn't breach. Under 7.0%, 9% triggers a breach!
    doc_text = """
    ARTICLE 14: LIQUIDATED DAMAGES
    14.1 Liquidated damages shall be capped at 9.0% of the Contract Sum.
    """
    res_audit_a = client.post(
        "/api/audit/construction",
        json={
            "doc_type": "subcontract_tender",
            "contract_standard": "FIDIC",
            "currency": "AED",
            "document_text": doc_text
        },
        headers=headers_a
    )
    assert res_audit_a.status_code == 200
    findings_a = res_audit_a.json()["findings"]
    # Finding should be flagged because 9.0% > 7.0%
    ld_findings = [f for f in findings_a if f["category"] == "LIQUIDATED_DAMAGES"]
    assert len(ld_findings) >= 1
    assert "7%" in ld_findings[0]["policy_or_threshold_breached"]

    # 5. Persists across simulated re-init (reading from DB again)
    res_get_reinit = client.get("/api/construction/playbooks", headers=headers_a)
    assert res_get_reinit.json()["playbooks"]["FIDIC"]["max_liquidated_damages_cap_pct"] == 7.0


def test_director_approved_then_rejected_blocks_send_brief_with_403():
    """Director APPROVED followed by REJECTED or CHANGES_REQUESTED returns 403 on /api/send-brief."""
    org_id = f"org_sign_{uuid.uuid4().hex[:6]}"
    maker_qs_id, maker_token = _create_test_session(org_id, role="quantity_surveyor")
    checker_dir_id, dir_token = _create_test_session(org_id, role="commercial_director")
    maker_headers = {"Authorization": f"Bearer {maker_token}"}
    dir_headers = {"Authorization": f"Bearer {dir_token}"}

    # 1. Maker creates an audit with Critical finding
    doc_text = """
    ARTICLE 4: PAYMENT TERMS
    4.1 Pay-When-Paid: Receipt of payment from the Owner is an absolute express condition precedent.
    ARTICLE 14: LIQUIDATED DAMAGES
    14.1 Liquidated damages shall be uncapped.
    """
    res_audit = client.post(
        "/api/audit/construction",
        json={
            "doc_type": "subcontract_tender",
            "contract_standard": "Bespoke",
            "currency": "USD",
            "document_text": doc_text,
            "project_reference": "Governance Gate Tower"
        },
        headers=maker_headers
    )
    assert res_audit.status_code == 200
    audit_id = res_audit.json()["audit_id"]

    brief_payload = {
        "audit_id": audit_id,
        "recipient_email": "director@contractor.com",
        "project_name": "Governance Gate Tower",
        "contract_risk_score": 85,
        "commercial_grade": "CRITICAL_RISK (D)",
        "critical_red_flags_count": 1,
        "high_priority_gaps_count": 0,
        "executive_summary": "Risk brief with critical finding",
        "red_flags": [{"clause_id": "CRITICAL-01", "clause_title": "Pay-when-paid", "severity": "CRITICAL"}]
    }

    # Before signoff: dispatch is blocked with 403
    res_before = client.post("/api/send-brief", json=brief_payload, headers=dir_headers)
    assert res_before.status_code == 403

    # 2. Director signs off with APPROVED
    res_sign1 = client.post(
        f"/api/tenant/audits/{audit_id}/signoff",
        json={"verdict": "APPROVED", "notes": "Initial approval"},
        headers=dir_headers
    )
    assert res_sign1.status_code == 200

    # Dispatch is now allowed
    res_allowed = client.post("/api/send-brief", json=brief_payload, headers=dir_headers)
    assert res_allowed.status_code == 200

    # 3. Director subsequently signs off with REJECTED
    res_sign2 = client.post(
        f"/api/tenant/audits/{audit_id}/signoff",
        json={"verdict": "REJECTED", "notes": "New risks uncovered, rescinding approval"},
        headers=dir_headers
    )
    assert res_sign2.status_code == 200

    # Latest sign-off policy: dispatch MUST now be blocked with 403!
    res_blocked_after_reject = client.post("/api/send-brief", json=brief_payload, headers=dir_headers)
    assert res_blocked_after_reject.status_code == 403
    assert "latest Commercial Director sign-off verdict to be APPROVED" in res_blocked_after_reject.json()["detail"]

    # 4. Director signs off with CHANGES_REQUESTED
    res_sign3 = client.post(
        f"/api/tenant/audits/{audit_id}/signoff",
        json={"verdict": "CHANGES_REQUESTED", "notes": "Need indemnification redline"},
        headers=dir_headers
    )
    assert res_sign3.status_code == 200

    # Dispatch MUST still be blocked with 403!
    res_blocked_after_cr = client.post("/api/send-brief", json=brief_payload, headers=dir_headers)
    assert res_blocked_after_cr.status_code == 403
    assert "latest Commercial Director sign-off verdict to be APPROVED" in res_blocked_after_cr.json()["detail"]


def test_resend_from_email_used_in_dispatch():
    """RESEND_FROM_EMAIL env var is used in the outgoing Resend payload and CRLF is rejected."""
    custom_from = "ClauseGuard Legal <legal@contractor-firm.com>"
    crlf_from = "ClauseGuard Legal <legal@contractor-firm.com>\r\nBcc: evil@hacker.com"

    org_id = f"org_resend_{uuid.uuid4().hex[:6]}"
    _, dir_token = _create_test_session(org_id, role="commercial_director")
    dir_headers = {"Authorization": f"Bearer {dir_token}"}

    brief_payload = {
        "recipient_email": "client@developer.com",
        "project_name": "Resend Config Project",
        "contract_risk_score": 20,
        "commercial_grade": "A",
        "critical_red_flags_count": 0,
        "high_priority_gaps_count": 0,
        "executive_summary": "Low risk project",
        "red_flags": []
    }

    # 1. CRLF in RESEND_FROM_EMAIL returns HTTP 400
    with patch.dict(os.environ, {"RESEND_FROM_EMAIL": crlf_from}):
        res_crlf = client.post("/api/send-brief", json=brief_payload, headers=dir_headers)
        assert res_crlf.status_code == 400
        assert "CRLF injection" in res_crlf.json()["detail"]

    # 2. Custom RESEND_FROM_EMAIL is used when calling resend.Emails.send
    mock_send = MagicMock(return_value={"id": "msg_test_12345"})
    mock_resend = MagicMock()
    mock_resend.Emails.send = mock_send

    with patch.dict(os.environ, {
        "RESEND_API_KEY": "re_valid_test_key_12345",
        "RESEND_FROM_EMAIL": custom_from
    }):
        with patch.dict("sys.modules", {"resend": mock_resend}):
            res = client.post("/api/send-brief", json=brief_payload, headers=dir_headers)
            assert res.status_code == 200
            assert mock_send.call_count == 1
            call_args = mock_send.call_args[0][0]
            assert call_args["from"] == custom_from
            assert call_args["to"] == ["client@developer.com"]
