"""
Unit and integration tests for Stage 3: Multi-Tenant Relational Persistence Layer.

Verifies:
1. Cross-tenant reads, updates, deletes, document access, and sign-offs are strictly rejected.
2. Persistence survives database engine / repository reinitialization.
3. Missing or invalid tenant context (empty, whitespace, SQL injection characters) is rejected.
4. Atomic multi-finding transaction rollback on error (no orphan records).
5. Concurrent updates execute reliably under parameterized transactions.
6. Explicit reporting of authentication limitations (never claims production-grade isolation on header alone).
"""

import os
import sys
import uuid
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
import pytest
from datetime import datetime
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from api.database import (
    Base,
    create_clauseguard_engine,
    session_scope,
    get_session_factory,
    init_db,
    AuditRecord,
    AuditFindingRecord,
    GovernanceSignoffRecord,
    Document,
    User,
    Organization,
)
from api.auth import create_user_session
from api.repository import (
    TenantContext,
    TenantSecurityError,
    TenantContextMissingError,
    InvalidTenantContextError,
    TenantAccessDeniedError,
    ResourceNotFoundError,
    save_audit_record,
    get_audit_record,
    list_audit_records,
    delete_audit_record,
    submit_governance_signoff,
    list_governance_signoffs,
    save_customer_document,
    read_customer_document_bytes,
    delete_customer_document,
    get_tenant_isolation_status
)
from api.index import app

@pytest.fixture(scope="module")
def client():
    return TestClient(app)

@pytest.fixture(scope="module", autouse=True)
def setup_test_db():
    """Ensure database schema is created before tests run."""
    init_db()


def create_test_session(org_id: str, role: str = "commercial_director", user_id: str = None):
    """Creates organization, user, and active session token."""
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


# ==============================================================================
# TEST 1: AUTHENTICATION LIMITATION EXPLICIT REPORTING
# ==============================================================================

def test_tenant_isolation_status_and_auth_boundary_notice(client):
    """Verifies that the system explicitly reports the lack of production OAuth/JWT."""
    status = get_tenant_isolation_status()
    assert status["isolation_model"] == "PARAMETRIC_RELATIONAL_MULTI_TENANCY"
    assert status["server_enforced_org_filter"] is True
    assert status["production_auth_integrated"] is False
    assert "LIMITATION NOTICE" in status["auth_boundary_notice"]
    assert "Do not rely solely on client-supplied headers" in status["auth_boundary_notice"]

    # Verify via API endpoint
    res = client.get("/api/tenant/status")
    assert res.status_code == 200
    data = res.json()
    assert data["production_auth_integrated"] is False


# ==============================================================================
# TEST 2: MISSING & MALFORMED TENANT CONTEXT REJECTION
# ==============================================================================

def test_missing_tenant_context_rejected():
    """Operations without TenantContext must fail immediately."""
    with pytest.raises(TenantContextMissingError, match="Tenant context is required"):
        save_audit_record(None, {"audit_id": "AUDIT-001"})

    with pytest.raises(TenantContextMissingError, match="Tenant context is required"):
        get_audit_record(None, "AUDIT-001")

    with pytest.raises(TenantContextMissingError, match="Tenant context is required"):
        save_customer_document(None, "doc.pdf", "subcontract_tender", b"PDF content")


def test_malformed_tenant_context_rejected():
    """Empty, whitespace, default, or SQL injection org_ids must be rejected."""
    # Empty / whitespace
    with pytest.raises(ValueError):
        TenantContext(org_id="")

    with pytest.raises(ValueError):
        TenantContext(org_id="   ")

    # Insecure 'default' or 'null' placeholder
    with pytest.raises(ValueError, match="Default or empty"):
        TenantContext(org_id="default")

    with pytest.raises(ValueError, match="Default or empty"):
        TenantContext(org_id="null")

    # SQL injection characters
    with pytest.raises(ValueError, match="disallowed characters"):
        TenantContext(org_id="org_1' OR 1=1 --")

    with pytest.raises(ValueError, match="disallowed characters"):
        TenantContext(org_id="org/sub/path")


# ==============================================================================
# TEST 3: CROSS-TENANT ISOLATION (READ, DELETE, SIGNOFF, VAULT)
# ==============================================================================

def test_cross_tenant_audit_isolation():
    """Asserts Tenant B cannot read, delete, or sign off on Tenant A's audit."""
    ctx_a = TenantContext(org_id="ORG-ALPHA-COMMERCIAL", user_id="USER-A-01", user_role="commercial_director")
    ctx_b = TenantContext(org_id="ORG-BETA-FITOUT", user_id="USER-B-01", user_role="commercial_director")

    audit_id = f"AUDIT-CROSS-{uuid.uuid4().hex[:6].upper()}"
    audit_data = {
        "audit_id": audit_id,
        "doc_type": "subcontract_tender",
        "currency": "USD",
        "contract_standard": "Bespoke",
        "project_reference": "Alpha Tower Glazing Package",
        "overall_risk_score": 88,
        "risk_grade": "CRITICAL_RISK (D)",
        "compliance_status": "REJECTED_NON_COMPLIANT",
        "executive_summary": "Alpha commercial director pre-bid risk analysis.",
        "findings": [
            {
                "finding_id": f"F-{audit_id}-01",
                "category": "PAY_WHEN_PAID",
                "severity": "CRITICAL",
                "issue_title": "Contingent Pay Trap",
                "verbatim_excerpt": "Payment contingent upon owner receipt.",
                "commercial_impact": "Severe cashflow risk.",
                "policy_or_threshold_breached": "Prohibited under Playbook.",
                "recommended_action": "Strike.",
                "suggested_redline": "STRIKE"
            }
        ]
    }

    # 1. Tenant A saves the audit
    save_audit_record(ctx_a, audit_data)

    # 2. Tenant A can read it
    rec_a = get_audit_record(ctx_a, audit_id)
    assert rec_a is not None
    assert rec_a["audit_id"] == audit_id
    assert len(rec_a["findings"]) == 1

    # 3. Tenant B attempts to read Tenant A's audit -> MUST RAISE TenantAccessDeniedError
    with pytest.raises(TenantAccessDeniedError, match="belongs to a different organization"):
        get_audit_record(ctx_b, audit_id)

    # 4. Tenant B attempts to delete Tenant A's audit -> MUST RAISE TenantAccessDeniedError
    with pytest.raises(TenantAccessDeniedError, match="cannot delete another organization's audit"):
        delete_audit_record(ctx_b, audit_id)

    # 5. Tenant B attempts to submit sign-off on Tenant A's audit -> MUST RAISE TenantAccessDeniedError
    with pytest.raises(TenantAccessDeniedError, match="cannot sign off an audit from another organization"):
        submit_governance_signoff(ctx_b, audit_id, verdict="APPROVED", notes="Malicious cross-signoff")

    # 6. Tenant B listing audits must NOT include Tenant A's audit
    b_list = list_audit_records(ctx_b)
    assert not any(a["audit_id"] == audit_id for a in b_list)

    # Clean up with Tenant A
    assert delete_audit_record(ctx_a, audit_id) is True


def test_cross_tenant_document_vault_isolation():
    """Asserts Tenant B cannot read or delete Tenant A's private vault documents."""
    ctx_a = TenantContext(org_id="ORG-DOCS-ALPHA", user_id="USER-A-02")
    ctx_b = TenantContext(org_id="ORG-DOCS-BETA", user_id="USER-B-02")

    doc_id = f"DOC-SECRET-{uuid.uuid4().hex[:6].upper()}"
    confidential_content = b"%PDF-1.7 Confidential Subcontract Pricing Agreement - $15M"

    # Tenant A saves private document
    doc_rec = save_customer_document(
        ctx_a,
        filename="Commercial_Subcontract.pdf",
        doc_type="subcontract_tender",
        file_bytes=confidential_content,
        doc_id=doc_id
    )

    assert doc_rec.doc_id == doc_id
    # Assert file is stored in secure_vault (never in public/ or static web directories)
    assert "public" not in doc_rec.storage_path
    assert "secure_vault" in doc_rec.storage_path
    assert ctx_a.org_id in doc_rec.storage_path

    # Tenant A can read it
    read_bytes = read_customer_document_bytes(ctx_a, doc_id)
    assert read_bytes == confidential_content

    # Tenant B reading Tenant A's document must fail with TenantAccessDeniedError
    with pytest.raises(TenantAccessDeniedError, match="belongs to a different organization"):
        read_customer_document_bytes(ctx_b, doc_id)

    # Tenant B deleting Tenant A's document must fail with TenantAccessDeniedError
    with pytest.raises(TenantAccessDeniedError, match="cannot delete another organization's document"):
        delete_customer_document(ctx_b, doc_id)

    # Clean up with Tenant A
    assert delete_customer_document(ctx_a, doc_id) is True
    assert not os.path.exists(doc_rec.storage_path)


# ==============================================================================
# TEST 4: SURVIVAL ACROSS DATABASE REINITIALIZATION (PROCESS RESTART)
# ==============================================================================

def test_persistence_survives_engine_reinitialization():
    """
    Verifies that persistent data in SQLite survives engine/session factory closure
    and reinitialization (simulating server restarts).
    """
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp_db:
        temp_db_path = tmp_db.name

    try:
        db_url = f"sqlite:///{temp_db_path}"
        engine_1 = create_clauseguard_engine(db_url)
        init_db(engine_1)

        ctx = TenantContext(org_id="ORG-PERSIST-TEST", user_id="DIRECTOR-01")
        audit_id = f"AUDIT-PERSIST-{uuid.uuid4().hex[:6]}"

        # Save record with Engine 1
        from sqlalchemy.orm import sessionmaker
        Session1 = sessionmaker(bind=engine_1)
        with Session1() as session:
            from api.database import Organization, AuditRecord, AuditFindingRecord
            org = Organization(org_id=ctx.org_id, name="Persist Test Org", slug=ctx.org_id.lower())
            session.add(org)
            session.flush()

            rec = AuditRecord(
                audit_id=audit_id,
                org_id=ctx.org_id,
                doc_type="change_order",
                currency="GBP",
                contract_standard="JCT",
                project_reference="London Commercial Fit-Out",
                audit_timestamp="2026-11-28T14:00:00Z",
                overall_risk_score=92,
                risk_grade="CRITICAL_RISK (D)",
                compliance_status="REJECTED_NON_COMPLIANT",
                executive_summary="Persistent executive summary surviving re-init.",
                workflow_metrics_json="{}"
            )
            session.add(rec)
            finding = AuditFindingRecord(
                id=f"{audit_id}_FIND-1",
                finding_id=f"FIND-{audit_id}-1",
                audit_id=audit_id,
                org_id=ctx.org_id,
                category="DELAY_EOT",
                severity="CRITICAL",
                issue_title="Waived Delay Claims",
                verbatim_excerpt="Subcontractor waives all EOT claims.",
                commercial_impact="Direct delay damages without relief.",
                policy_or_threshold_breached="JCT Clause 4.1 Breached.",
                recommended_action="Strike.",
                evidence_status="VERIFIED_EXCERPT"
            )
            session.add(finding)
            session.commit()

        # Explicitly dispose engine 1 (simulating process exit)
        engine_1.dispose()

        # Create completely fresh Engine 2 pointing to the same database file
        engine_2 = create_clauseguard_engine(db_url)
        from sqlalchemy.orm import sessionmaker
        Session2 = sessionmaker(bind=engine_2)
        fresh_session = Session2()

        retrieved_audit = fresh_session.query(AuditRecord).filter(
            AuditRecord.org_id == ctx.org_id,
            AuditRecord.audit_id == audit_id
        ).first()

        assert retrieved_audit is not None
        assert retrieved_audit.audit_id == audit_id
        assert retrieved_audit.overall_risk_score == 92
        assert retrieved_audit.contract_standard == "JCT"
        assert len(retrieved_audit.findings) == 1
        assert retrieved_audit.findings[0].category == "DELAY_EOT"
        assert retrieved_audit.findings[0].verbatim_excerpt == "Subcontractor waives all EOT claims."

        fresh_session.close()
        engine_2.dispose()
    finally:
        if os.path.exists(temp_db_path):
            try:
                os.remove(temp_db_path)
            except OSError:
                pass


# ==============================================================================
# TEST 5: TRANSACTION ROLLBACK & ATOMIC INTEGRITY
# ==============================================================================

def test_atomic_transaction_rollback_on_failure():
    """
    Verifies that if finding insertion encounters an unhandled failure,
    the entire transaction (including the parent audit record) is rolled back.
    No orphan or partial records may persist.
    """
    ctx = TenantContext(org_id="ORG-ROLLBACK-TEST", user_id="PM-01")
    audit_id = f"AUDIT-FAIL-{uuid.uuid4().hex[:6]}"

    malformed_audit_data = {
        "audit_id": audit_id,
        "doc_type": "subcontract_tender",
        "currency": "USD",
        "contract_standard": "Bespoke",
        "project_reference": "Failing Audit",
        "overall_risk_score": 75,
        "findings": [
            {
                "finding_id": f"F-VALID-01",
                "category": "PAY_WHEN_PAID",
                "severity": "HIGH",
                "issue_title": "Valid First Finding",
                "commercial_impact": "Risk",
                "policy_or_threshold_breached": "Rule",
                "recommended_action": "Fix"
            },
            # Intentionally cause an error on the second finding: pass an object that cannot be processed
            object()
        ]
    }

    # Operation must raise an exception
    with pytest.raises(Exception):
        save_audit_record(ctx, malformed_audit_data)

    # Verify that the parent audit record was completely rolled back and DOES NOT exist
    with session_scope() as session:
        orphan = session.query(AuditRecord).filter(AuditRecord.audit_id == audit_id).first()
        assert orphan is None, "Transaction failed to roll back: orphan AuditRecord persisted."

        orphan_findings = session.query(AuditFindingRecord).filter(AuditFindingRecord.audit_id == audit_id).all()
        assert len(orphan_findings) == 0, "Transaction failed to roll back: orphan findings persisted."


# ==============================================================================
# TEST 6: CONCURRENT SIGN-OFF UPDATES
# ==============================================================================

def test_concurrent_governance_signoffs():
    """
    Asserts concurrent sign-offs from multiple organizational seats on the same audit
    execute safely without race conditions or database deadlocks.
    """
    ctx = TenantContext(org_id="ORG-CONCURRENT-AUDIT", user_id="INIT-USER")
    audit_id = f"AUDIT-CONC-{uuid.uuid4().hex[:6]}"
    audit_data = {
        "audit_id": audit_id,
        "doc_type": "change_order",
        "currency": "USD",
        "contract_standard": "AIA",
        "project_reference": "Concurrent Sign-off Test",
        "overall_risk_score": 60,
        "findings": []
    }
    save_audit_record(ctx, audit_data)

    roles = [
        ("USER-DIR-01", "commercial_director", "APPROVED"),
        ("USER-QS-01", "quantity_surveyor", "CHANGES_REQUESTED"),
        ("USER-PM-01", "site_project_manager", "APPROVED"),
        ("USER-EST-01", "estimator", "APPROVED"),
    ]

    errors = []

    def execute_signoff(u_id, r_name, v_verdict):
        try:
            user_ctx = TenantContext(org_id="ORG-CONCURRENT-AUDIT", user_id=u_id, user_role=r_name)
            submit_governance_signoff(user_ctx, audit_id, verdict=v_verdict, notes=f"Signoff by {r_name}")
        except Exception as e:
            errors.append(e)

    threads = []
    for u_id, r_name, v_verdict in roles:
        t = threading.Thread(target=execute_signoff, args=(u_id, r_name, v_verdict))
        threads.append(t)
        t.start()

    for t in threads:
        t.join()

    assert len(errors) == 0, f"Concurrent sign-off errors: {errors}"

    signoffs = list_governance_signoffs(ctx, audit_id)
    assert len(signoffs) == 4
    recorded_roles = {s["role"] for s in signoffs}
    assert recorded_roles == {"commercial_director", "quantity_surveyor", "site_project_manager", "estimator"}


# ==============================================================================
# TEST 7: FASTAPI HTTP ENDPOINT ENFORCEMENT OF TENANT CONTEXT
# ==============================================================================

def test_fastapi_tenant_endpoints_security(client):
    """
    Tests FastAPI endpoints:
    - 401 Unauthorized when session is missing, even with client X-Tenant-* headers.
    - Real signed session via create_user_session establishes authoritative TenantContext.
    - Automatic persistence when authenticated with /api/audit/construction.
    - Cross-tenant isolation blocks unauthorized access with 403 Forbidden.
    """
    # 1. Accessing tenant audits without session returns 401
    res = client.get("/api/tenant/audits")
    assert res.status_code == 401

    # 2. Accessing tenant audits with client-supplied header but no session returns 401 (unconditional rejection)
    res = client.get("/api/tenant/audits", headers={"X-Tenant-Org-ID": "bad' OR 1=1"})
    assert res.status_code == 401

    # 3. Create authentic signed session for Tenant A
    org_id = f"ORG-AUTO-PERSIST-{uuid.uuid4().hex[:4].upper()}"
    uid_a, token_a = create_test_session(org_id, role="commercial_director", user_id="SEAT-DIR-01")
    auth_headers_a = {"Authorization": f"Bearer {token_a}"}

    doc_text = """
    ARTICLE 4: PAYMENT TERMS
    4.1 Pay-When-Paid: Receipt of payment from the Owner is an absolute express condition precedent.
    ARTICLE 14: LIQUIDATED DAMAGES
    14.1 Liquidated damages shall be $5,000 per day uncapped.
    """

    res = client.post(
        "/api/audit/construction",
        json={
            "document_text": doc_text,
            "doc_type": "subcontract_tender",
            "currency": "USD",
            "contract_standard": "Bespoke",
            "project_reference": "Auto Persist Tower"
        },
        headers=auth_headers_a
    )

    assert res.status_code == 200
    audit_id = res.json()["audit_id"]

    # 4. Fetch the automatically persisted audit via the tenant endpoint
    res_get = client.get(f"/api/tenant/audits/{audit_id}", headers=auth_headers_a)
    assert res_get.status_code == 200
    saved_data = res_get.json()
    assert saved_data["audit_id"] == audit_id
    assert saved_data["org_id"] == org_id
    assert len(saved_data["findings"]) >= 2

    # 5. Cross-tenant attempt via HTTP: Foreign org receives 403 Forbidden
    org_foreign = f"ORG-FOREIGN-HACKER-{uuid.uuid4().hex[:4].upper()}"
    uid_b, token_b = create_test_session(org_foreign, role="commercial_director")
    auth_headers_b = {"Authorization": f"Bearer {token_b}"}

    res_hack = client.get(f"/api/tenant/audits/{audit_id}", headers=auth_headers_b)
    assert res_hack.status_code == 403
    assert "belongs to a different organization" in res_hack.json()["detail"]


# ==============================================================================
# TEST 8: VERCEL ENVIRONMENT STORAGE FALLBACK
# ==============================================================================

def test_vercel_secure_vault_fallback():
    """Verifies that data/secure_vault falls back to /tmp/secure_vault when VERCEL is set."""
    from unittest.mock import patch
    from api.database import get_secure_vault_dir, get_data_dir, get_default_sqlite_path

    with patch.dict(os.environ, {"VERCEL": "1"}):
        assert get_data_dir() == "/tmp"
        assert get_secure_vault_dir() == "/tmp/secure_vault"
        assert get_default_sqlite_path() == "/tmp/clauseguard_persistent.db"

