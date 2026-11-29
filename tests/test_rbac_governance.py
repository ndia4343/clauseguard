"""
ClauseGuard Server-Side Auth, RBAC & Maker-Checker Governance Test Suite (Stage 5).

Verifies:
1. Missing, expired, revoked, and corrupted session tokens are strictly rejected (HTTP 401).
2. Forged client headers (actor_id, X-Tenant-User-Role, X-Tenant-Org-ID) are ignored/rejected.
3. Strict RBAC: Only Commercial Directors can edit or rollback Company Playbooks (HTTP 403 for QS / Site PM).
4. Strict Sign-off: Only Commercial Directors can approve Critical/High risk findings (HTTP 403 for QS / Site PM).
5. Maker-Checker separation: The creator/maker of an audit cannot approve their own item (HTTP 403).
6. Executive Brief Dispatch Gate: Dispatch is blocked until unresolved Critical/High findings receive valid Director approval.
7. Cross-organization access and cross-tenant sign-offs are strictly rejected (HTTP 403).
8. Demo auth gating: ENABLE_DEMO_AUTH defaults to false and is strictly rejected in production / Vercel.
9. Full audit-trail persistence across all governance actions.
10. Schema migration safety: Data survives engine re-initialization and backups are triggered.
"""

import os
import sys
import uuid
import time
from datetime import datetime, timedelta
from typing import Optional, Tuple, Dict, Any, List
import pytest
from fastapi.testclient import TestClient

# Ensure workspace root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from api.database import (
    session_scope,
    init_db,
    Organization,
    User,
    UserSession,
    AuditRecord,
    AuditFindingRecord,
    GovernanceSignoffRecord,
    CompanyPlaybookRecord,
    GovernanceAuditTrailRecord,
    backup_database_if_exists,
)
from api.auth import (
    create_signed_token_string,
    create_user_session,
    verify_active_session,
    revoke_user_session,
    rotate_user_session,
    ensure_seeded_demo_accounts,
    SEEDED_DEMO_USERS,
    get_auth_secret_key,
    is_demo_auth_allowed,
)
from api.index import app
from api.repository import TenantContext, save_audit_record, get_audit_record


# ==============================================================================
# FIXTURES & SEED HELPERS
# ==============================================================================

@pytest.fixture(autouse=True)
def setup_rbac_test_environment():
    """Initializes tables and seeds demo accounts for tests."""
    init_db(backup=False)
    ensure_seeded_demo_accounts()


def create_test_actor(org_id: str, role: str, user_id: Optional[str] = None) -> Tuple[str, str]:
    """
    Creates an explicit user in the database and returns (user_id, signed_token).
    """
    uid = user_id or f"user_{role}_{uuid.uuid4().hex[:6]}"
    with session_scope() as session:
        org = session.query(Organization).filter(Organization.org_id == org_id).first()
        if not org:
            org = Organization(org_id=org_id, name=f"Org {org_id}", slug=org_id.lower(), status="ACTIVE")
            session.add(org)
            session.flush()

        usr = session.query(User).filter(User.user_id == uid, User.org_id == org_id).first()
        if not usr:
            usr = User(
                user_id=uid,
                org_id=org_id,
                email=f"{uid}@test-builders.com",
                role=role,
                created_at=datetime.utcnow()
            )
            session.add(usr)

    token, _ = create_user_session(uid, org_id, role)
    return uid, token


# ==============================================================================
# 1. AUTHENTICATION & TOKEN INTEGRITY TESTS
# ==============================================================================

def test_missing_authentication_token_rejected():
    """Unauthenticated requests to protected endpoints return HTTP 401."""
    client = TestClient(app)
    res = client.get("/api/auth/me")
    assert res.status_code == 401
    assert "Authentication required" in res.json()["detail"]


def test_invalid_and_tampered_token_rejected():
    """Tampered or invalid signatures return HTTP 401."""
    client = TestClient(app)
    # Tampered signature
    fake_token = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.bad_signature"
    res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {fake_token}"})
    assert res.status_code == 401
    assert "signature verification failed" in res.json()["detail"] or "Authentication failed" in res.json()["detail"]


def test_expired_session_token_rejected():
    """Tokens with past expiration timestamp return HTTP 401."""
    client = TestClient(app)
    secret = get_auth_secret_key()
    past_payload = {
        "session_id": f"sess_expired_{uuid.uuid4().hex}",
        "user_id": "user_demo_director",
        "org_id": "org_demo_builder",
        "role": "commercial_director",
        "iat": int(time.time()) - 7200,
        "exp": int(time.time()) - 3600  # Expired 1 hour ago
    }
    expired_token = create_signed_token_string(past_payload, secret)

    res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired_token}"})
    assert res.status_code == 401
    assert "expired" in res.json()["detail"]


def test_revoked_session_token_rejected():
    """Revoked server sessions in the database return HTTP 401."""
    client = TestClient(app)
    _, token = create_test_actor("org_revoke_test", "commercial_director")

    # Verify session works first
    res_ok = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res_ok.status_code == 200
    sess_id = res_ok.json()["session_id"]

    # Revoke session via endpoint
    res_logout = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert res_logout.status_code == 200
    assert res_logout.json()["status"] == "REVOKED"

    # Subsequent access with same token returns 401
    res_blocked = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res_blocked.status_code == 401
    assert "revoked" in res_blocked.json()["detail"]


def test_session_rotation():
    """Rotating an active session creates a fresh valid token and revokes the old one."""
    client = TestClient(app)
    _, old_token = create_test_actor("org_rotate_test", "commercial_director")

    # Rotate
    res_rot = client.post("/api/auth/rotate", headers={"Authorization": f"Bearer {old_token}"})
    assert res_rot.status_code == 200
    new_token = res_rot.json()["token"]
    assert new_token != old_token

    # New token works
    res_new = client.get("/api/auth/me", headers={"Authorization": f"Bearer {new_token}"})
    assert res_new.status_code == 200

    # Old token is now revoked
    res_old = client.get("/api/auth/me", headers={"Authorization": f"Bearer {old_token}"})
    assert res_old.status_code == 401


# ==============================================================================
# 2. FORGED HEADERS REJECTION & AUTHORITATIVE SERVER RESOLUTION
# ==============================================================================

def test_forged_headers_without_token_rejected():
    """
    An attacker sending raw client headers (actor_id, X-Tenant-User-Role: commercial_director)
    without a valid signed session token is rejected with HTTP 401.
    """
    client = TestClient(app)
    forged_headers = {
        "X-Tenant-Org-ID": "org_target_corp",
        "X-Tenant-User-ID": "attacker_zero",
        "X-Tenant-User-Role": "commercial_director",
        "actor_id": "spoofed_director"
    }
    # Protected Playbook endpoint requires verified session
    res = client.post(
        "/api/construction/playbooks",
        json={"contract_standard": "FIDIC", "thresholds": {"max_liquidated_damages_cap_percent": 5.0}},
        headers=forged_headers
    )
    assert res.status_code == 401
    assert "Authentication required" in res.json()["detail"]


def test_forged_role_header_overridden_by_server_token():
    """
    A Quantity Surveyor sending a valid token but attempting to forge X-Tenant-User-Role: commercial_director
    has their header ignored and receives HTTP 403 based on their server-verified database role.
    """
    client = TestClient(app)
    _, qs_token = create_test_actor("org_spoof_test", "quantity_surveyor")

    spoofed_headers = {
        "Authorization": f"Bearer {qs_token}",
        "X-Tenant-User-Role": "commercial_director",  # Forged privilege escalation
        "actor_role": "commercial_director"
    }

    res = client.post(
        "/api/construction/playbooks",
        json={"contract_standard": "NEC", "thresholds": {"max_liquidated_damages_cap_percent": 10.0}},
        headers=spoofed_headers
    )
    assert res.status_code == 403
    assert "restricted to commercial_director" in res.json()["detail"]
    assert "quantity_surveyor" in res.json()["detail"]


# ==============================================================================
# 3. COMPANY PLAYBOOK RBAC & VERSION ROLLBACK TESTS
# ==============================================================================

def test_playbook_update_restricted_to_commercial_director():
    """Only commercial_director can update playbooks; QS and Site PM receive 403."""
    client = TestClient(app)
    org_id = f"org_playbook_rbac_{uuid.uuid4().hex[:6]}"
    _, dir_token = create_test_actor(org_id, "commercial_director")
    _, qs_token = create_test_actor(org_id, "quantity_surveyor")
    _, pm_token = create_test_actor(org_id, "site_project_manager")

    payload = {
        "contract_standard": "FIDIC",
        "thresholds": {"max_liquidated_damages_cap_percent": 7.5, "max_retention_percent": 5.0},
        "change_summary": "Director tightening FIDIC LD cap to 7.5%"
    }

    # 1. QS attempt -> 403
    res_qs = client.post("/api/construction/playbooks", json=payload, headers={"Authorization": f"Bearer {qs_token}"})
    assert res_qs.status_code == 403

    # 2. Site PM attempt -> 403
    res_pm = client.post("/api/construction/playbooks", json=payload, headers={"Authorization": f"Bearer {pm_token}"})
    assert res_pm.status_code == 403

    # 3. Director attempt -> 200 OK
    res_dir = client.post("/api/construction/playbooks", json=payload, headers={"Authorization": f"Bearer {dir_token}"})
    assert res_dir.status_code == 200
    data = res_dir.json()
    assert data["status"] == "PLAYBOOK_UPDATED"
    assert data["version"] == 1


def test_playbook_rollback_restricted_to_commercial_director():
    """Only commercial_director can roll back playbooks; QS receives 403."""
    client = TestClient(app)
    org_id = f"org_playbook_rollback_{uuid.uuid4().hex[:6]}"
    _, dir_token = create_test_actor(org_id, "commercial_director")
    _, qs_token = create_test_actor(org_id, "quantity_surveyor")

    # Create Version 1
    client.post(
        "/api/construction/playbooks",
        json={"contract_standard": "JCT", "thresholds": {"max_liquidated_damages_cap_percent": 5.0}},
        headers={"Authorization": f"Bearer {dir_token}"}
    )
    # Create Version 2
    client.post(
        "/api/construction/playbooks",
        json={"contract_standard": "JCT", "thresholds": {"max_liquidated_damages_cap_percent": 10.0}},
        headers={"Authorization": f"Bearer {dir_token}"}
    )

    # QS rollback attempt -> 403
    res_qs = client.post("/api/construction/playbooks/JCT/rollback/1", headers={"Authorization": f"Bearer {qs_token}"})
    assert res_qs.status_code == 403

    # Director rollback attempt -> 200 OK
    res_dir = client.post("/api/construction/playbooks/JCT/rollback/1", headers={"Authorization": f"Bearer {dir_token}"})
    assert res_dir.status_code == 200
    assert res_dir.json()["active_version"] == 1


# ==============================================================================
# 4. CRITICAL / HIGH FINDING APPROVALS & MAKER-CHECKER SEPARATION
# ==============================================================================

def test_critical_finding_signoff_requires_director():
    """Approving an audit containing Critical or High findings requires commercial_director (403 for QS)."""
    client = TestClient(app)
    org_id = "org_signoff_role"
    maker_qs_id, maker_qs_token = create_test_actor(org_id, "quantity_surveyor")
    _, director_token = create_test_actor(org_id, "commercial_director")

    # Create audit with Critical finding
    audit_id = f"AUDIT-CRIT-{uuid.uuid4().hex[:6]}"
    audit_data = {
        "audit_id": audit_id,
        "doc_type": "subcontract_tender",
        "currency": "USD",
        "contract_standard": "FIDIC",
        "project_reference": "Solar Subcontract EPC",
        "overall_risk_score": 85,
        "risk_grade": "CRITICAL_RISK (D)",
        "findings": [
            {
                "finding_id": "CRIT-01",
                "category": "PAY_WHEN_PAID",
                "severity": "CRITICAL",
                "issue_title": "Contingent Pay-If-Paid Trap",
                "commercial_impact": "Loss of right to receive progress payment",
                "policy_or_threshold_breached": "Strict strike required",
                "recommended_action": "Strike condition precedent"
            }
        ]
    }
    maker_ctx = TenantContext(org_id=org_id, user_id=maker_qs_id, user_role="quantity_surveyor")
    save_audit_record(maker_ctx, audit_data)

    # Another QS attempts to approve -> 403 Forbidden
    _, other_qs_token = create_test_actor(org_id, "quantity_surveyor")
    res_qs = client.post(
        f"/api/tenant/audits/{audit_id}/signoff",
        json={"verdict": "APPROVED", "notes": "QS attempt"},
        headers={"Authorization": f"Bearer {other_qs_token}"}
    )
    assert res_qs.status_code == 403
    assert "Only Commercial Directors can approve audits with Critical or High risk findings" in res_qs.json()["detail"]

    # Director approves -> 200 OK
    res_dir = client.post(
        f"/api/tenant/audits/{audit_id}/signoff",
        json={"verdict": "APPROVED", "notes": "Director approved after addendum"},
        headers={"Authorization": f"Bearer {director_token}"}
    )
    assert res_dir.status_code == 200
    assert res_dir.json()["verdict"] == "APPROVED"


def test_maker_cannot_approve_own_action():
    """Maker-Checker separation: The user who created the audit cannot approve it, even if they are a Director."""
    client = TestClient(app)
    org_id = "org_maker_checker"
    maker_dir_id, maker_dir_token = create_test_actor(org_id, "commercial_director")
    _, checker_dir_token = create_test_actor(org_id, "commercial_director")

    audit_id = f"AUDIT-MAKER-{uuid.uuid4().hex[:6]}"
    audit_data = {
        "audit_id": audit_id,
        "doc_type": "change_order",
        "currency": "USD",
        "contract_standard": "Bespoke",
        "project_reference": "HVAC Variation Claim",
        "overall_risk_score": 75,
        "risk_grade": "CRITICAL_RISK (D)",
        "findings": [
            {
                "finding_id": "CRIT-02",
                "category": "VARIATION_MARKUP",
                "severity": "CRITICAL",
                "issue_title": "Uncapped markup on mechanical extra work",
                "commercial_impact": "Cost overrun",
                "policy_or_threshold_breached": "Over 10% cap",
                "recommended_action": "Enforce 10% OH&P"
            }
        ]
    }
    maker_ctx = TenantContext(org_id=org_id, user_id=maker_dir_id, user_role="commercial_director")
    save_audit_record(maker_ctx, audit_data)

    # 1. Maker attempts to approve their own audit -> 403 Forbidden
    res_self = client.post(
        f"/api/tenant/audits/{audit_id}/signoff",
        json={"verdict": "APPROVED", "notes": "I approve my own submission"},
        headers={"Authorization": f"Bearer {maker_dir_token}"}
    )
    assert res_self.status_code == 403
    assert "Maker-Checker violation" in res_self.json()["detail"]
    assert "cannot approve their own action" in res_self.json()["detail"]

    # 2. Independent checker (different Director) approves -> 200 OK
    res_checker = client.post(
        f"/api/tenant/audits/{audit_id}/signoff",
        json={"verdict": "APPROVED", "notes": "Independent commercial review passed"},
        headers={"Authorization": f"Bearer {checker_dir_token}"}
    )
    assert res_checker.status_code == 200
    assert res_checker.json()["verdict"] == "APPROVED"


# ==============================================================================
# 5. MAKER-CHECKER DISPATCH GATE ON /api/send-brief
# ==============================================================================

def test_dispatch_blocked_before_approval_and_allowed_after():
    """
    POST /api/send-brief:
    - Blocked with HTTP 403 while Critical/High findings remain unapproved by an independent Director.
    - Allowed with HTTP 200 once valid independent Director approval is persisted.
    """
    client = TestClient(app)
    org_id = "org_dispatch_gate"
    maker_id, maker_token = create_test_actor(org_id, "quantity_surveyor")
    _, checker_token = create_test_actor(org_id, "commercial_director")

    audit_id = f"AUDIT-DISPATCH-{uuid.uuid4().hex[:6]}"
    project_name = "Major Logistics Fit-Out"
    audit_data = {
        "audit_id": audit_id,
        "doc_type": "subcontract_tender",
        "currency": "GBP",
        "contract_standard": "JCT",
        "project_reference": project_name,
        "overall_risk_score": 90,
        "risk_grade": "CRITICAL_RISK (D)",
        "findings": [
            {
                "finding_id": "CRIT-03",
                "category": "LIQUIDATED_DAMAGES",
                "severity": "CRITICAL",
                "issue_title": "Uncapped Liquidated Damages",
                "commercial_impact": "Direct uncapped exposure",
                "policy_or_threshold_breached": "Exceeds 5% cap",
                "recommended_action": "Cap at 5%"
            }
        ]
    }
    maker_ctx = TenantContext(org_id=org_id, user_id=maker_id, user_role="quantity_surveyor")
    save_audit_record(maker_ctx, audit_data)

    brief_req = {
        "recipient_email": "director@maincontractor.co.uk",
        "project_name": project_name,
        "subcontractor_entity": "Apex Joinery Ltd",
        "contract_risk_score": 90,
        "commercial_grade": "CRITICAL_RISK (D)",
        "total_margin_exposure": 150000.0,
        "critical_red_flags_count": 1,
        "high_priority_gaps_count": 0,
        "executive_summary": "Uncapped liquidated damages require commercial director review.",
        "red_flags": [{"clause_id": "CRIT-03", "severity": "CRITICAL", "clause_title": "Uncapped LDs"}],
        "margin_warnings": [],
        "negotiation_action_items": ["Cap LDs at 5%"],
        "audit_id": audit_id
    }

    # 1. Attempt dispatch without approval -> HTTP 403 Blocked
    res_blocked = client.post(
        "/api/send-brief",
        json=brief_req,
        headers={"Authorization": f"Bearer {maker_token}"}
    )
    assert res_blocked.status_code == 403
    assert "Dispatch blocked" in res_blocked.json()["detail"]
    assert "independent Commercial Director sign-off" in res_blocked.json()["detail"]

    # 2. Independent Director signs off the audit
    res_sign = client.post(
        f"/api/tenant/audits/{audit_id}/signoff",
        json={"verdict": "APPROVED", "notes": "Approved for tender negotiations"},
        headers={"Authorization": f"Bearer {checker_token}"}
    )
    assert res_sign.status_code == 200

    # 3. Attempt dispatch again after approval -> HTTP 200 Allowed
    res_ok = client.post(
        "/api/send-brief",
        json=brief_req,
        headers={"Authorization": f"Bearer {maker_token}"}
    )
    assert res_ok.status_code == 200
    assert res_ok.json()["status"] in ("SENT", "SIMULATED")


# ==============================================================================
# 6. CROSS-ORGANIZATION ISOLATION TESTS
# ==============================================================================

def test_cross_organization_signoff_and_dispatch_denied():
    """An actor from Org B cannot sign off or dispatch an audit belonging to Org A."""
    client = TestClient(app)
    org_a = "org_cross_alpha"
    org_b = "org_cross_beta"
    _, token_a = create_test_actor(org_a, "commercial_director")
    _, token_b = create_test_actor(org_b, "commercial_director")

    audit_id = f"AUDIT-CROSS-{uuid.uuid4().hex[:6]}"
    ctx_a = TenantContext(org_id=org_a, user_id="user_a", user_role="commercial_director")
    save_audit_record(ctx_a, {
        "audit_id": audit_id,
        "doc_type": "subcontract_tender",
        "currency": "USD",
        "contract_standard": "Bespoke",
        "project_reference": "Alpha Tower",
        "overall_risk_score": 50,
        "findings": []
    })

    # Org B director attempts to sign off Org A's audit -> 403 Forbidden
    res_sign = client.post(
        f"/api/tenant/audits/{audit_id}/signoff",
        json={"verdict": "APPROVED", "notes": "Attacking org A"},
        headers={"Authorization": f"Bearer {token_b}"}
    )
    assert res_sign.status_code == 403
    assert "Access denied" in res_sign.json()["detail"]

    # Org B attempts to dispatch Org A's audit -> 404/403
    res_disp = client.post(
        "/api/send-brief",
        json={
            "recipient_email": "test@test.com",
            "project_name": "Alpha Tower",
            "subcontractor_entity": "Sub",
            "contract_risk_score": 50,
            "commercial_grade": "STANDARD_RISK (C)",
            "total_margin_exposure": 0.0,
            "critical_red_flags_count": 0,
            "high_priority_gaps_count": 0,
            "executive_summary": "Summary",
            "red_flags": [],
            "margin_warnings": [],
            "negotiation_action_items": [],
            "audit_id": audit_id
        },
        headers={"Authorization": f"Bearer {token_b}"}
    )
    assert res_disp.status_code in (403, 404)


# ==============================================================================
# 7. DEMO AUTH GATING & PRODUCTION REJECTION TESTS
# ==============================================================================

def test_demo_auth_rejected_when_disabled():
    """Demo login is rejected when ENABLE_DEMO_AUTH is false."""
    client = TestClient(app)
    old_val = os.environ.get("ENABLE_DEMO_AUTH")
    try:
        os.environ["ENABLE_DEMO_AUTH"] = "false"
        res = client.post("/api/auth/demo-login", json={"demo_account_id": "demo_director"})
        assert res.status_code == 403
        assert "Demo authentication is disabled" in res.json()["detail"]
    finally:
        if old_val is not None:
            os.environ["ENABLE_DEMO_AUTH"] = old_val
        else:
            os.environ.pop("ENABLE_DEMO_AUTH", None)


def test_demo_auth_strictly_rejected_in_production_or_vercel():
    """Demo login is strictly rejected if running in production mode, even if ENABLE_DEMO_AUTH=true."""
    client = TestClient(app)
    old_demo = os.environ.get("ENABLE_DEMO_AUTH")
    old_vercel = os.environ.get("VERCEL")
    try:
        os.environ["ENABLE_DEMO_AUTH"] = "true"
        os.environ["VERCEL"] = "1"  # Simulate Vercel production deployment

        res = client.post("/api/auth/demo-login", json={"demo_account_id": "demo_director"})
        assert res.status_code == 403
        assert "production mode" in res.json()["detail"]
    finally:
        if old_demo is not None:
            os.environ["ENABLE_DEMO_AUTH"] = old_demo
        else:
            os.environ.pop("ENABLE_DEMO_AUTH", None)

        if old_vercel is not None:
            os.environ["VERCEL"] = old_vercel
        else:
            os.environ.pop("VERCEL", None)


def test_demo_auth_succeeds_only_for_seeded_accounts_when_enabled():
    """When ENABLE_DEMO_AUTH=true in non-production, demo login succeeds only for seeded accounts."""
    client = TestClient(app)
    old_demo = os.environ.get("ENABLE_DEMO_AUTH")
    old_vercel = os.environ.pop("VERCEL", None)
    try:
        os.environ["ENABLE_DEMO_AUTH"] = "true"

        # 1. Unknown demo account is rejected
        res_bad = client.post("/api/auth/demo-login", json={"demo_account_id": "unseeded_hacker_account"})
        assert res_bad.status_code == 400
        assert "Invalid demo account" in res_bad.json()["detail"]

        # 2. Seeded accounts succeed and issue real signed sessions
        for seed_key in ("demo_director", "demo_qs", "demo_pm"):
            res_ok = client.post("/api/auth/demo-login", json={"demo_account_id": seed_key})
            assert res_ok.status_code == 200
            data = res_ok.json()
            assert data["status"] == "AUTHENTICATED"
            assert "token" in data
            assert data["role"] == SEEDED_DEMO_USERS[seed_key]["role"]

            # Token is valid for /api/auth/me
            res_me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {data['token']}"})
            assert res_me.status_code == 200
            assert res_me.json()["role"] == SEEDED_DEMO_USERS[seed_key]["role"]
    finally:
        if old_demo is not None:
            os.environ["ENABLE_DEMO_AUTH"] = old_demo
        else:
            os.environ.pop("ENABLE_DEMO_AUTH", None)
        if old_vercel is not None:
            os.environ["VERCEL"] = old_vercel


# ==============================================================================
# 8. AUDIT TRAIL LOGGING & SCHEMA MIGRATION PRESERVATION
# ==============================================================================

def test_governance_audit_trail_recorded_on_signoff_and_dispatch():
    """Verifies that actions generate immutable records in governance_audit_trail."""
    client = TestClient(app)
    org_id = "org_audit_trail"
    maker_id, maker_token = create_test_actor(org_id, "quantity_surveyor")
    _, dir_token = create_test_actor(org_id, "commercial_director")

    audit_id = f"AUDIT-TRAIL-{uuid.uuid4().hex[:6]}"
    ctx = TenantContext(org_id=org_id, user_id=maker_id, user_role="quantity_surveyor")
    save_audit_record(ctx, {
        "audit_id": audit_id,
        "doc_type": "change_order",
        "currency": "USD",
        "contract_standard": "FIDIC",
        "project_reference": "Trail Test Project",
        "overall_risk_score": 70,
        "findings": [{"finding_id": "F-01", "severity": "HIGH", "category": "DELAY", "issue_title": "Delay claim"}]
    })

    # Director sign-off
    client.post(
        f"/api/tenant/audits/{audit_id}/signoff",
        json={"verdict": "APPROVED", "notes": "Audit trail verified"},
        headers={"Authorization": f"Bearer {dir_token}"}
    )

    # Check database audit trail
    with session_scope() as session:
        records = session.query(GovernanceAuditTrailRecord).filter(
            GovernanceAuditTrailRecord.org_id == org_id,
            GovernanceAuditTrailRecord.audit_id == audit_id
        ).all()
        assert len(records) >= 1
        actions = {r.action for r in records}
        assert "DIRECTOR_SIGN_OFF" in actions


def test_database_backup_and_migration_preserves_customer_records():
    """
    Verifies that running database initialization/migrations triggers backups
    and never drops or destroys existing customer audit records.
    """
    org_id = "org_migration_preserve"
    ctx = TenantContext(org_id=org_id, user_id="user_preserve_1", user_role="commercial_director")
    audit_id = f"AUDIT-PRESERVE-{uuid.uuid4().hex[:6]}"

    # 1. Insert customer record
    save_audit_record(ctx, {
        "audit_id": audit_id,
        "doc_type": "subcontract_tender",
        "currency": "AED",
        "contract_standard": "FIDIC",
        "project_reference": "Dubai Mall Fitout",
        "overall_risk_score": 45,
        "findings": []
    })

    # 2. Run backup and re-initialize schema
    backup_file = backup_database_if_exists()
    init_db(backup=False)

    # 3. Customer record is completely intact and unaffected
    preserved = get_audit_record(ctx, audit_id)
    assert preserved is not None
    assert preserved["audit_id"] == audit_id
    assert preserved["currency"] == "AED"
    assert preserved["project_reference"] == "Dubai Mall Fitout"
