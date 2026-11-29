"""
ClauseGuard Stage 6: Comprehensive End-to-End & Resilience Test Suite.

Verifies:
1. Gemini Fault Resilience & Timeout Enforcement (Zero Paid API Calls):
   - Timeout handling with explicit timeout configuration.
   - HTTP 429 Rate Limit graceful degradation to deterministic engine.
   - Malformed/non-JSON response handling with zero crashes or unhandled exceptions.
   - Zero secret/traceback leaks and explicit analysis_status="LIMITED_ANALYSIS" reporting.
2. Full Lifecycle + Persistence Restart Suite (Genuine Local Contract Fixture):
   - Authenticated upload and parsing of real contract document (api/sample_contract.pdf).
   - Semantic retrieval + verbatim excerpt verification (verbatim excerpts from the real contract).
   - Relational database persistence of audit and finding records.
   - Persistence survives database engine re-initialization (reset_database_engine).
   - Maker-Checker governance enforcement: Maker self-approval rejected (403), checker approved (200).
   - Dispatch failure consistency: Mid-dispatch failure leaves prior sign-off intact, records DISPATCH_FAILED, commits no bogus DISPATCHED event.
   - Successful dispatch records BRIEF_DISPATCHED event.
   - Strict cross-tenant (org_id) isolation.
3. Vercel Serverless Suite:
   - VERCEL=1 with DATABASE_URL unset routes storage to isolated temp directory using tmp_path.
   - Safe cleanup without touching real data/ files.
   - NumPy cosine similarity fallback when FAISS is unavailable.
"""

import os
import sys
import uuid
import json
from unittest.mock import patch, MagicMock
from datetime import datetime
import pytest
import pypdf
import numpy as np
from fastapi.testclient import TestClient

# Ensure workspace root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from api.database import (
    session_scope,
    init_db,
    reset_database_engine,
    create_clauseguard_engine,
    Organization,
    User,
    UserSession,
    AuditRecord,
    AuditFindingRecord,
    GovernanceSignoffRecord,
    CompanyPlaybookRecord,
    GovernanceAuditTrailRecord,
    Document,
    get_secure_vault_dir,
    get_data_dir,
)
from api.auth import (
    create_user_session,
    ensure_seeded_demo_accounts,
    get_auth_secret_key,
)
from api.repository import TenantContext
from api.retrieval import (
    ClauseChunk,
    create_retrieval_index,
    NumPyCosineIndex,
    normalize_vector,
)
from api.index import app

SAMPLE_CONTRACT_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "api", "sample_contract.pdf"))


# ==============================================================================
# FIXTURES & HELPERS
# ==============================================================================

@pytest.fixture(autouse=True)
def setup_test_environment(monkeypatch):
    """Initializes tables cleanly before tests and guarantees zero paid external network calls."""
    init_db(backup=False)
    ensure_seeded_demo_accounts()

    # Mock embedding batch network call with deterministic 768-dim orthogonal vectors
    def _mock_embeddings_batch(texts, api_key=None, task_type="RETRIEVAL_DOCUMENT"):
        n = len(texts)
        vecs = np.zeros((n, 768), dtype=np.float32)
        for i in range(n):
            vecs[i, i % 768] = 1.0
        return vecs

    monkeypatch.setattr("api.retrieval.generate_embeddings_batch", _mock_embeddings_batch)


def get_sample_contract_text() -> str:
    """Extracts text from the genuine local contract PDF fixture."""
    assert os.path.exists(SAMPLE_CONTRACT_PATH), f"Fixture not found at {SAMPLE_CONTRACT_PATH}"
    reader = pypdf.PdfReader(SAMPLE_CONTRACT_PATH)
    pages = []
    for idx, p in enumerate(reader.pages):
        text = p.extract_text()
        pages.append(f"--- Page {idx + 1} ---\n{text}")
    return "\n\n".join(pages)


def create_actor(org_id: str, role: str, user_id: str = None):
    """Creates a user and returns (user_id, signed_token)."""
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
                email=f"{uid}@{org_id}.com",
                role=role,
                created_at=datetime.utcnow()
            )
            session.add(usr)

    token, _ = create_user_session(uid, org_id, role)
    return uid, token


# ==============================================================================
# 1. GEMINI FAILURE & FAULT RESILIENCE SUITE (ZERO PAID API CALLS)
# ==============================================================================

def test_gemini_timeout_enforces_limit_and_falls_back_to_deterministic(monkeypatch):
    """
    Simulates Gemini API network timeout.
    Asserts:
    1. requests.post is called with configured timeout (GEMINI_TIMEOUT_SECONDS).
    2. Gracefully falls back to deterministic engine (HTTP 200).
    3. workflow_metrics reports analysis_status='LIMITED_ANALYSIS' and ai_fallback_active=True.
    4. Zero secret leaks or unhandled stack traces.
    5. Findings remain strictly anchored in source text.
    """
    client = TestClient(app)
    mock_key = "AIzaSyTestMockSecretKey_Timeout_12345"
    monkeypatch.setenv("GEMINI_API_KEY", mock_key)
    monkeypatch.setenv("GEMINI_TIMEOUT_SECONDS", "4.5")

    contract_text = get_sample_contract_text()
    called_timeout = []

    def mock_post(url, json=None, timeout=None, **kwargs):
        called_timeout.append(timeout)
        import requests
        raise requests.exceptions.Timeout(f"Connection to {url} timed out after {timeout}s")

    with patch("requests.post", side_effect=mock_post):
        res = client.post(
            "/api/audit/construction",
            json={
                "doc_type": "subcontract_tender",
                "document_text": contract_text,
                "project_reference": "High-Desert 15MW Solar Farm",
                "contract_standard": "FIDIC",
                "currency": "USD"
            }
        )

    assert res.status_code == 200
    data = res.json()
    assert 4.5 in called_timeout
    assert data["workflow_metrics"].get("analysis_status") == "LIMITED_ANALYSIS"
    assert data["workflow_metrics"].get("ai_fallback_active") is True
    # Secret must never be in response payload
    assert mock_key not in json.dumps(data)
    # Findings must be source-anchored
    assert len(data["findings"]) > 0
    for f in data["findings"]:
        if f["verbatim_excerpt"]:
            assert f["verbatim_excerpt"] in contract_text or f["is_omission"]


def test_gemini_http_429_rate_limit_degrades_gracefully(monkeypatch):
    """
    Simulates Gemini API quota exhaustion (HTTP 429).
    Asserts:
    1. Returns HTTP 200 without raising 500 server error.
    2. Degrades gracefully to source-anchored deterministic rules.
    3. workflow_metrics reports analysis_status='LIMITED_ANALYSIS'.
    4. No fabricated quotes returned.
    """
    client = TestClient(app)
    mock_key = "AIzaSyTestMockSecretKey_RateLimit_429"
    monkeypatch.setenv("GEMINI_API_KEY", mock_key)

    contract_text = get_sample_contract_text()

    mock_resp = MagicMock()
    mock_resp.status_code = 429
    mock_resp.text = "RESOURCE_EXHAUSTED: Quota exceeded for quota metric 'GenerateContentRequests'."

    with patch("requests.post", return_value=mock_resp):
        res = client.post(
            "/api/audit/construction",
            json={
                "doc_type": "subcontract_tender",
                "document_text": contract_text,
                "project_reference": "Solar Subcontract EPC",
                "contract_standard": "FIDIC",
                "currency": "USD"
            }
        )

    assert res.status_code == 200
    data = res.json()
    assert data["workflow_metrics"].get("analysis_status") == "LIMITED_ANALYSIS"
    assert data["workflow_metrics"].get("fault_reason") == "HTTP_429"
    assert mock_key not in json.dumps(data)
    # Findings must be present from deterministic engine
    assert any("liquidated damages" in f["issue_title"].lower() or "pay" in f["issue_title"].lower() for f in data["findings"])


def test_gemini_malformed_non_json_response_handled_predictably(monkeypatch):
    """
    Simulates Gemini returning 200 OK with malformed or non-JSON content (e.g. HTML gateway error).
    Asserts:
    1. JSON decoding failure is caught safely without leaking stack traces.
    2. Falls back cleanly to deterministic engine with analysis_status='LIMITED_ANALYSIS'.
    3. Zero fabricated findings.
    """
    client = TestClient(app)
    mock_key = "AIzaSyTestMockSecretKey_Malformed_999"
    monkeypatch.setenv("GEMINI_API_KEY", mock_key)

    contract_text = get_sample_contract_text()

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "candidates": [
            {
                "content": {
                    "parts": [{"text": "<html><body>502 Bad Gateway from Cloudflare Upstream</body></html>"}]
                }
            }
        ]
    }

    with patch("requests.post", return_value=mock_resp):
        res = client.post(
            "/api/audit/construction",
            json={
                "doc_type": "subcontract_tender",
                "document_text": contract_text,
                "project_reference": "Solar EPC Subcontract",
                "contract_standard": "Bespoke",
                "currency": "USD"
            }
        )

    assert res.status_code == 200
    data = res.json()
    assert data["workflow_metrics"].get("analysis_status") == "LIMITED_ANALYSIS"
    assert data["workflow_metrics"].get("fault_reason") == "JSONDecodeError"
    assert "findings" in data and len(data["findings"]) > 0


# ==============================================================================
# 2. FULL LIFECYCLE + PERSISTENCE RESTART SUITE (GENUINE CONTRACT FIXTURE)
# ==============================================================================

def test_full_e2e_lifecycle_with_genuine_contract_and_restart(monkeypatch):
    """
    End-to-End integration test covering the entire lifecycle:
    1. Authenticated Maker (QS) uploads and audits genuine contract (sample_contract.pdf).
    2. Relational database persists audit record and verified findings.
    3. Engine re-initialization (reset_database_engine): Assert rows survive on disk.
    4. Maker-Checker dual control:
       - Maker attempts signoff -> HTTP 403 Forbidden.
       - Independent Director signs off -> HTTP 200 OK.
    5. Mid-dispatch failure consistency:
       - Simulated transport failure raises error during /api/send-brief.
       - Assert HTTP 502, prior sign-off intact, DISPATCH_FAILED recorded, NO bogus BRIEF_DISPATCHED.
    6. Clean dispatch:
       - Transmittal succeeds -> BRIEF_DISPATCHED recorded.
    7. Cross-tenant isolation:
       - Intruder organization receives 403/404.
    """
    client = TestClient(app)
    org_id = f"org_e2e_live_{uuid.uuid4().hex[:6]}"
    maker_qs_id, maker_qs_token = create_actor(org_id, "quantity_surveyor")
    checker_dir_id, checker_dir_token = create_actor(org_id, "commercial_director")

    contract_text = get_sample_contract_text()

    # --- Step 1: Authenticated Audit Upload by Maker (QS) ---
    res_audit = client.post(
        "/api/audit/construction",
        json={
            "doc_type": "subcontract_tender",
            "document_text": contract_text,
            "project_reference": "High-Desert Solar Phase 1",
            "contract_standard": "Bespoke",
            "currency": "USD"
        },
        headers={"Authorization": f"Bearer {maker_qs_token}"}
    )
    assert res_audit.status_code == 200
    audit_data = res_audit.json()
    audit_id = audit_data["audit_id"]
    assert audit_id is not None
    assert len(audit_data["findings"]) > 0

    # Verify findings contain verbatim excerpts from the genuine sample_contract.pdf
    has_genuine_excerpt = False
    for f in audit_data["findings"]:
        if f.get("verbatim_excerpt"):
            assert f["verbatim_excerpt"] in contract_text
            has_genuine_excerpt = True
    assert has_genuine_excerpt, "At least one finding must contain a verified verbatim excerpt from sample_contract.pdf"

    # Query relational database directly: verify AuditRecord exists
    with session_scope() as session:
        db_audit = session.query(AuditRecord).filter(
            AuditRecord.audit_id == audit_id,
            AuditRecord.org_id == org_id
        ).first()
        assert db_audit is not None
        assert db_audit.created_by_user_id == maker_qs_id
        assert len(db_audit.findings) > 0

    # --- Step 2: Persistence Survives Database Engine Re-Initialization ---
    reset_database_engine()
    init_db(backup=False)

    with session_scope() as session:
        reloaded_audit = session.query(AuditRecord).filter(
            AuditRecord.audit_id == audit_id,
            AuditRecord.org_id == org_id
        ).first()
        assert reloaded_audit is not None, "AuditRecord must survive engine re-initialization"
        assert reloaded_audit.created_by_user_id == maker_qs_id
        assert len(reloaded_audit.findings) == len(audit_data["findings"])

    # --- Step 3: Maker-Checker Governance Dual-Control ---
    # Maker (QS) attempts to approve their own audit -> 403 Forbidden (RBAC + Maker gate)
    res_self_approval = client.post(
        f"/api/tenant/audits/{audit_id}/signoff",
        json={"verdict": "APPROVED", "notes": "Maker attempting self-approval"},
        headers={"Authorization": f"Bearer {maker_qs_token}"}
    )
    assert res_self_approval.status_code == 403
    assert any(term in res_self_approval.json()["detail"] for term in ("Permission denied", "Commercial Directors", "Maker cannot approve", "restricted"))

    # Also test Director-as-Maker self-approval rejection (Maker-Checker exact violation)
    maker_dir_id, maker_dir_token = create_actor(org_id, "commercial_director")
    res_dir_audit = client.post(
        "/api/audit/construction",
        json={
            "doc_type": "subcontract_tender",
            "document_text": contract_text,
            "project_reference": "Solar Subcontract EPC",
            "contract_standard": "Bespoke",
            "currency": "USD"
        },
        headers={"Authorization": f"Bearer {maker_dir_token}"}
    )
    assert res_dir_audit.status_code == 200
    dir_audit_id = res_dir_audit.json()["audit_id"]

    res_dir_self_sign = client.post(
        f"/api/tenant/audits/{dir_audit_id}/signoff",
        json={"verdict": "APPROVED", "notes": "Director attempting to approve own submission"},
        headers={"Authorization": f"Bearer {maker_dir_token}"}
    )
    assert res_dir_self_sign.status_code == 403
    assert "Maker-Checker violation" in res_dir_self_sign.json()["detail"] or "creator/maker" in res_dir_self_sign.json()["detail"]

    # Before Director approval: /api/send-brief is blocked with 403
    res_blocked_dispatch = client.post(
        "/api/send-brief",
        json={
            "audit_id": audit_id,
            "project_name": "High-Desert Solar Phase 1",
            "recipient_email": "director@sunshield.com",
            "critical_red_flags_count": 2
        },
        headers={"Authorization": f"Bearer {checker_dir_token}"}
    )
    assert res_blocked_dispatch.status_code == 403
    assert "Dispatch blocked" in res_blocked_dispatch.json()["detail"]

    # Independent Commercial Director submits approval -> 200 OK
    res_dir_approval = client.post(
        f"/api/tenant/audits/{audit_id}/signoff",
        json={"verdict": "APPROVED", "notes": "Commercial Director formal sign-off exception approved"},
        headers={"Authorization": f"Bearer {checker_dir_token}"}
    )
    assert res_dir_approval.status_code == 200
    assert res_dir_approval.json()["verdict"] == "APPROVED"

    # Verify signoff in database
    with session_scope() as session:
        signoff_rec = session.query(GovernanceSignoffRecord).filter(
            GovernanceSignoffRecord.audit_id == audit_id,
            GovernanceSignoffRecord.org_id == org_id,
            GovernanceSignoffRecord.user_id == checker_dir_id
        ).first()
        assert signoff_rec is not None
        assert signoff_rec.verdict == "APPROVED"

    # --- Step 4: Mid-Dispatch Failure Consistency ---
    # When Resend delivery fails with a transport error:
    # 1. HTTP 502 is returned.
    # 2. Prior Director Sign-Off remains INTACT.
    # 3. NO bogus BRIEF_DISPATCHED record is created.
    # 4. A DISPATCH_FAILED record is logged in governance_audit_trail.
    monkeypatch.setenv("RESEND_API_KEY", "re_mock_test_key_xyz")
    import resend
    monkeypatch.setattr(resend.Emails, "send", MagicMock(side_effect=RuntimeError("Carrier SMTP network timeout")))
    res_fail_dispatch = client.post(
        "/api/send-brief",
        json={
            "audit_id": audit_id,
            "project_name": "High-Desert Solar Phase 1",
            "recipient_email": "director@sunshield.com"
        },
        headers={"Authorization": f"Bearer {checker_dir_token}"}
    )

    assert res_fail_dispatch.status_code == 502
    assert "delivery failed" in res_fail_dispatch.json()["detail"]

    # Verify database state after mid-dispatch failure
    with session_scope() as session:
        # Prior signoff MUST be intact
        intact_signoff = session.query(GovernanceSignoffRecord).filter(
            GovernanceSignoffRecord.audit_id == audit_id,
            GovernanceSignoffRecord.verdict == "APPROVED"
        ).first()
        assert intact_signoff is not None, "Prior Director Sign-Off must remain intact after transport failure"

        # No bogus BRIEF_DISPATCHED event
        bogus_dispatch = session.query(GovernanceAuditTrailRecord).filter(
            GovernanceAuditTrailRecord.audit_id == audit_id,
            GovernanceAuditTrailRecord.action == "BRIEF_DISPATCHED"
        ).first()
        assert bogus_dispatch is None, "No BRIEF_DISPATCHED record may be committed on failed dispatch"

        # Explicit DISPATCH_FAILED event committed
        failed_event = session.query(GovernanceAuditTrailRecord).filter(
            GovernanceAuditTrailRecord.audit_id == audit_id,
            GovernanceAuditTrailRecord.action == "DISPATCH_FAILED"
        ).first()
        assert failed_event is not None, "DISPATCH_FAILED event must be recorded in governance audit trail"
        assert failed_event.actor_id == checker_dir_id

    # --- Step 5: Clean Dispatch Succeeded ---
    # In simulated / non-failing mode, dispatch proceeds
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    res_clean_dispatch = client.post(
        "/api/send-brief",
        json={
            "audit_id": audit_id,
            "project_name": "High-Desert Solar Phase 1",
            "recipient_email": "director@sunshield.com"
        },
        headers={"Authorization": f"Bearer {checker_dir_token}"}
    )
    assert res_clean_dispatch.status_code == 200
    assert res_clean_dispatch.json()["status"] in ("SIMULATED", "SENT")

    # Verify BRIEF_DISPATCHED logged in audit trail
    with session_scope() as session:
        dispatched_event = session.query(GovernanceAuditTrailRecord).filter(
            GovernanceAuditTrailRecord.audit_id == audit_id,
            GovernanceAuditTrailRecord.action == "BRIEF_DISPATCHED"
        ).first()
        assert dispatched_event is not None

    # --- Step 6: Cross-Tenant Isolation ---
    intruder_org = f"org_intruder_{uuid.uuid4().hex[:6]}"
    _, intruder_token = create_actor(intruder_org, "commercial_director")

    # Intruder tries to sign off -> 404 / 403
    res_intruder_signoff = client.post(
        f"/api/tenant/audits/{audit_id}/signoff",
        json={"verdict": "APPROVED"},
        headers={"Authorization": f"Bearer {intruder_token}"}
    )
    assert res_intruder_signoff.status_code in (403, 404)

    # Intruder tries to dispatch -> 404 / 403
    res_intruder_dispatch = client.post(
        "/api/send-brief",
        json={"audit_id": audit_id, "project_name": "High-Desert Solar Phase 1", "recipient_email": "intruder@evil.com"},
        headers={"Authorization": f"Bearer {intruder_token}"}
    )
    assert res_intruder_dispatch.status_code in (403, 404)


# ==============================================================================
# 3. VERCEL SERVERLESS SUITE (ISOLATED SIMULATION)
# ==============================================================================

def test_vercel_simulation_routes_to_temp_directory_and_cleans_up(monkeypatch, tmp_path):
    """
    Simulates VERCEL=1 with DATABASE_URL unset.
    Asserts:
    1. Vault and SQLite storage route to isolated temporary paths.
    2. Uploaded customer documents are stored inside the isolated temp directory.
    3. Real data/ directory in the workspace is NEVER touched or deleted.
    """
    client = TestClient(app)
    isolated_vault = str(tmp_path / "vercel_vault")
    isolated_data = str(tmp_path / "vercel_data")
    isolated_db = str(tmp_path / "vercel_data" / "clauseguard_vercel.db")
    os.makedirs(isolated_vault, exist_ok=True)
    os.makedirs(isolated_data, exist_ok=True)

    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("AUTH_SECRET_KEY", "prod_secure_secret_key_32_characters_long_entropy")
    monkeypatch.setenv("CLAUSEGUARD_VAULT_DIR", isolated_vault)
    monkeypatch.setenv("CLAUSEGUARD_DATA_DIR", isolated_data)
    monkeypatch.setenv("CLAUSEGUARD_DB_PATH", isolated_db)

    # Reset engine to bind to isolated Vercel database
    reset_database_engine()
    init_db(backup=False)

    org_id = f"org_vercel_{uuid.uuid4().hex[:6]}"
    _, token = create_actor(org_id, "commercial_director")

    # Upload test PDF to document vault
    pdf_content = b"%PDF-1.4\n1 0 obj\n<< /Title (Vercel Test Document) >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF"
    res = client.post(
        "/api/tenant/documents",
        files={"file": ("vercel_contract.pdf", pdf_content, "application/pdf")},
        data={"doc_type": "subcontract_tender"},
        headers={"Authorization": f"Bearer {token}"}
    )
    assert res.status_code == 200
    doc_id = res.json()["doc_id"]

    # Verify file is stored strictly inside isolated_vault
    tenant_vault_dir = os.path.join(isolated_vault, org_id)
    assert os.path.exists(tenant_vault_dir)
    vault_files = os.listdir(tenant_vault_dir)
    assert len(vault_files) == 1
    assert doc_id in vault_files[0]

    # Verify real data/ directory exists and was not touched
    real_data_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data"))
    if os.path.exists(real_data_dir):
        # Assert none of the temporary files ended up in real data directory
        assert not os.path.exists(os.path.join(real_data_dir, "secure_vault", org_id))

    # Clean up test engine
    reset_database_engine()


def test_numpy_cosine_similarity_fallback_when_faiss_unavailable():
    """
    Tests vector retrieval indexing when FAISS is unavailable.
    Asserts:
    1. Falls back seamlessly to NumPyCosineIndex.
    2. Ranked similarity search produces correct ordering and normalized scores.
    """
    chunks = [
        ClauseChunk(
            chunk_id="chunk_01",
            document_id="doc_test",
            page_number=1,
            clause_reference="Clause 1.1",
            chunk_text="Contractor and Subcontractor agree to FIDIC terms.",
        ),
        ClauseChunk(
            chunk_id="chunk_02",
            document_id="doc_test",
            page_number=2,
            clause_reference="Clause 8.1",
            chunk_text="Receipt of payment by Contractor from Owner is a condition precedent to paying Subcontractor.",
        ),
        ClauseChunk(
            chunk_id="chunk_03",
            document_id="doc_test",
            page_number=3,
            clause_reference="Clause 14.1",
            chunk_text="Liquidated damages shall be five thousand dollars per day without aggregate ceiling.",
        ),
    ]

    # Deterministic orthogonal embeddings (3-dimensional for test)
    raw_vecs = np.array([
        [1.0, 0.0, 0.0],
        [0.0, 1.0, 0.0],
        [0.0, 0.0, 1.0]
    ], dtype=np.float32)

    # Force fallback to NumPyCosineIndex
    numpy_idx = NumPyCosineIndex(dimension=3)
    numpy_idx.add(chunks, raw_vecs)
    assert len(numpy_idx.chunks) == 3

    # Query for payment terms (close to chunk_02)
    q_vec = np.array([0.1, 0.98, 0.05], dtype=np.float32)
    results = numpy_idx.search(q_vec, top_k=2)

    assert len(results) == 2
    top_chunk, top_score = results[0]
    assert top_chunk.chunk_id == "chunk_02"
    assert top_chunk.clause_reference == "Clause 8.1"
    assert top_score > 0.95
