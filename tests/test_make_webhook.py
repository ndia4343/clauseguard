"""
Unit and Integration Tests for Make.com Outbound Email Webhook Dispatch.
Covers:
- SSRF guardrail validation (strictly https:// and *.make.com or *.integromat.com).
- Rejection of invalid schemes, attacker domains, internal hosts, and embedded credentials.
- Dispatch payload formatting (recipient_email, subject, body, project_name, contract_standard, dispatched_by_role, audit_id, dispatched_at).
- Graceful handling of timeouts, HTTP 500s, and connection failures.
- End-to-end integration via POST /api/send-brief with audit governance logging.
"""

import os
import sys
import uuid
import pytest
import httpx
from unittest.mock import patch, AsyncMock, MagicMock
from fastapi.testclient import TestClient

# Ensure workspace root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from api.config import (
    validate_make_webhook_url,
    get_make_transmittal_webhook_url,
    dispatch_make_transmittal_webhook,
    MAKE_TRANSMITTAL_WEBHOOK_URL_ENV,
)
from api.index import app
from api.auth import create_user_session
from api.database import User, Organization, session_scope, init_db


def _create_director_session(org_id: str) -> str:
    init_db()
    uid = f"dir_{uuid.uuid4().hex[:6]}"
    with session_scope() as session:
        org = session.query(Organization).filter(Organization.org_id == org_id).first()
        if not org:
            org = Organization(org_id=org_id, name=f"Org {org_id}", slug=org_id.lower(), status="ACTIVE")
            session.add(org)
            session.flush()

        usr = session.query(User).filter(User.user_id == uid).first()
        if not usr:
            usr = User(user_id=uid, org_id=org_id, email=f"{uid}@contractor.com", role="commercial_director")
            session.add(usr)

    token, _ = create_user_session(uid, org_id, "commercial_director")
    return token


# ==============================================================================
# 1. SSRF GUARDRAIL TESTS
# ==============================================================================

def test_validate_valid_make_urls():
    assert validate_make_webhook_url("https://hook.eu1.make.com/abc123xyz") is True
    assert validate_make_webhook_url("https://hook.us1.make.com/webhooks/v1/dispatch") is True
    assert validate_make_webhook_url("https://hook.integromat.com/custom_hook_456") is True
    assert validate_make_webhook_url("https://make.com/webhook") is True


def test_validate_rejects_non_https():
    with pytest.raises(ValueError) as exc:
        validate_make_webhook_url("http://hook.eu1.make.com/abc123xyz")
    assert "strictly use HTTPS" in str(exc.value)

    with pytest.raises(ValueError) as exc:
        validate_make_webhook_url("ftp://hook.make.com/file")
    assert "strictly use HTTPS" in str(exc.value)


def test_validate_rejects_arbitrary_and_attacker_domains():
    invalid_urls = [
        "https://attacker.com/webhook",
        "https://evil-make.com/hook",
        "https://make.com.attacker.com/hook",
        "https://integromat.com.fake.com/hook",
        "https://google.com",
    ]
    for url in invalid_urls:
        with pytest.raises(ValueError) as exc:
            validate_make_webhook_url(url)
        assert "Host must end with" in str(exc.value)


def test_validate_rejects_internal_and_private_ips():
    internal_urls = [
        "https://localhost:8000/webhook",
        "https://127.0.0.1:8000/webhook",
        "https://192.168.1.1/hook",
        "https://169.254.169.254/latest/meta-data/",
    ]
    for url in internal_urls:
        with pytest.raises(ValueError):
            validate_make_webhook_url(url)


def test_validate_rejects_embedded_credentials():
    with pytest.raises(ValueError) as exc:
        validate_make_webhook_url("https://user:pass@hook.make.com/webhook")
    assert "embedded credentials" in str(exc.value)


# ==============================================================================
# 2. DISPATCH FUNCTIONALITY & ERROR RESILIENCE
# ==============================================================================

@pytest.mark.anyio
async def test_dispatch_when_webhook_url_unset():
    with patch.dict(os.environ, {MAKE_TRANSMITTAL_WEBHOOK_URL_ENV: ""}):
        success, msg = await dispatch_make_transmittal_webhook({"test": "data"})
        assert success is False
        assert "Email Webhook Not Configured" in msg


@pytest.mark.anyio
async def test_dispatch_when_url_invalid():
    with patch.dict(os.environ, {MAKE_TRANSMITTAL_WEBHOOK_URL_ENV: "https://evil.com/hook"}):
        success, msg = await dispatch_make_transmittal_webhook({"test": "data"})
        assert success is False
        assert "Invalid Make.com webhook" in msg


@pytest.mark.anyio
async def test_dispatch_successful():
    mock_response = MagicMock(status_code=200, text="Accepted")
    with patch.object(httpx.AsyncClient, "post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_response
        webhook_url = "https://hook.eu1.make.com/valid_endpoint_123"

        payload = {
            "recipient_email": "contracts@developer.com",
            "subject": "[ContractOps Audit Brief] - Tower EPC",
            "body": "Formal commercial transmittal content",
            "project_name": "Tower EPC",
            "contract_standard": "FIDIC",
            "dispatched_by_role": "commercial_director",
            "audit_id": "AUD-12345",
            "dispatched_at": "2026-11-30T12:00:00Z"
        }

        success, msg = await dispatch_make_transmittal_webhook(payload, webhook_url=webhook_url)
        assert success is True
        assert msg == "Dispatched via Email Webhook"
        assert mock_post.call_count == 1
        call_args = mock_post.call_args
        assert call_args[0][0] == webhook_url
        assert call_args[1]["json"]["recipient_email"] == "contracts@developer.com"
        assert call_args[1]["json"]["contract_standard"] == "FIDIC"


@pytest.mark.anyio
async def test_dispatch_timeout_handled_gracefully():
    with patch.object(httpx.AsyncClient, "post", new_callable=AsyncMock) as mock_post:
        mock_post.side_effect = httpx.TimeoutException("Connection timed out")
        webhook_url = "https://hook.eu1.make.com/timeout_endpoint"

        success, msg = await dispatch_make_transmittal_webhook({"data": "test"}, webhook_url=webhook_url)
        assert success is False
        assert "timed out" in msg


@pytest.mark.anyio
async def test_dispatch_http_500_handled_gracefully():
    mock_response = MagicMock(status_code=500, text="Internal Server Error")
    with patch.object(httpx.AsyncClient, "post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_response
        webhook_url = "https://hook.eu1.make.com/server_error"

        success, msg = await dispatch_make_transmittal_webhook({"data": "test"}, webhook_url=webhook_url)
        assert success is False
        assert "HTTP 500" in msg


# ==============================================================================
# 3. ENDPOINT INTEGRATION VIA POST /api/send-brief
# ==============================================================================

def test_endpoint_send_brief_with_make_webhook_success():
    client = TestClient(app)
    org_id = f"org_make_{uuid.uuid4().hex[:6]}"
    token = _create_director_session(org_id)
    headers = {"Authorization": f"Bearer {token}"}

    mock_response = MagicMock(status_code=200, text="OK")
    with patch.object(httpx.AsyncClient, "post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_response
        with patch.dict(os.environ, {
            MAKE_TRANSMITTAL_WEBHOOK_URL_ENV: "https://hook.eu1.make.com/endpoint_success"
        }):
            payload = {
                "recipient_email": "commercial@client.com",
                "project_name": "Commercial Logistics Centre",
                "subject": "Commercial Qualifications & Amendments",
                "body": "Full body text of qualifications",
                "contract_standard": "JCT",
                "contract_risk_score": 15,
                "commercial_grade": "A",
                "critical_red_flags_count": 0,
                "high_priority_gaps_count": 0,
                "executive_summary": "Clean subcontract audit",
                "red_flags": []
            }
            res = client.post("/api/send-brief", json=payload, headers=headers)
            assert res.status_code == 200
            data = res.json()
            assert data["webhook_dispatched"] is True
            assert data["delivery_status"] == "Dispatched via Email Webhook"
            assert mock_post.call_count == 1
            dispatched_json = mock_post.call_args[1]["json"]
            assert dispatched_json["recipient_email"] == "commercial@client.com"
            assert dispatched_json["subject"] == "Commercial Qualifications & Amendments"
            assert dispatched_json["body"] == "Full body text of qualifications"
            assert dispatched_json["contract_standard"] == "JCT"
            assert dispatched_json["dispatched_by_role"] == "commercial_director"


def test_endpoint_send_brief_without_make_webhook_configured():
    client = TestClient(app)
    org_id = f"org_make_none_{uuid.uuid4().hex[:6]}"
    token = _create_director_session(org_id)
    headers = {"Authorization": f"Bearer {token}"}

    with patch.dict(os.environ, {MAKE_TRANSMITTAL_WEBHOOK_URL_ENV: ""}):
        payload = {
            "recipient_email": "procurement@maincontractor.com",
            "project_name": "Solar Substation",
            "contract_risk_score": 10,
            "commercial_grade": "A",
            "critical_red_flags_count": 0,
            "high_priority_gaps_count": 0,
            "executive_summary": "Approved audit",
            "red_flags": []
        }
        res = client.post("/api/send-brief", json=payload, headers=headers)
        assert res.status_code == 200
        data = res.json()
        assert data["webhook_dispatched"] is False
        assert "Email Webhook Not Configured" in data["delivery_status"]
