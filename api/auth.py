"""
ClauseGuard Server-Side Authentication & Role-Based Access Control (RBAC) Module (Stage 5).

Guarantees:
1. Never trusts client-supplied actor_id, org_id, or role headers.
2. Cryptographically signs and verifies sessions using HMAC-SHA256 with AUTH_SECRET_KEY.
3. Fails closed if AUTH_SECRET_KEY is unset in production.
4. Gated demo auth: ENABLE_DEMO_AUTH strictly rejected in production / Vercel.
5. Resolves user roles strictly from trusted server-side database records.
6. Enforces Director-only permissions on Playbook modifications, rollbacks, and risk approvals.
7. Supports session expiry, server-side revocation, and rotation.
"""

import os
import time
import json
import hmac
import hashlib
import base64
import uuid
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, Tuple, List

from fastapi import HTTPException, Header, Cookie, Depends
from pydantic import BaseModel

from api.database import (
    session_scope,
    User,
    Organization,
    UserSession,
    GovernanceAuditTrailRecord,
    CompanyPlaybookRecord
)

logger = logging.getLogger("clauseguard.auth")

DEFAULT_SESSION_TTL_SECONDS = 24 * 3600  # 24 Hours
DEV_AUTH_SECRET_KEY = "clauseguard_dev_secret_key_change_in_production"

# Seeded Demo Accounts (Only these 3 accounts can be issued via demo sign-in)
SEEDED_DEMO_USERS: Dict[str, Dict[str, str]] = {
    "demo_director": {
        "user_id": "user_demo_director",
        "org_id": "org_demo_builder",
        "org_name": "Demo Commercial Builders Ltd",
        "email": "director@clauseguard.internal",
        "role": "commercial_director",
        "name": "Marcus Vance"
    },
    "demo_qs": {
        "user_id": "user_demo_qs",
        "org_id": "org_demo_builder",
        "org_name": "Demo Commercial Builders Ltd",
        "email": "qs@clauseguard.internal",
        "role": "quantity_surveyor",
        "name": "Sarah Chen"
    },
    "demo_pm": {
        "user_id": "user_demo_pm",
        "org_id": "org_demo_builder",
        "org_name": "Demo Commercial Builders Ltd",
        "email": "pm@clauseguard.internal",
        "role": "site_project_manager",
        "name": "Dave Miller"
    }
}


class AuthSecurityError(Exception):
    """Raised when authentication integrity or signature verification fails."""
    pass


class ProductionAuthConfigurationError(AuthSecurityError):
    """Raised when AUTH_SECRET_KEY is missing or invalid in production environments."""
    pass


class AuthenticatedUser(BaseModel):
    """Immutable, server-verified identity extracted strictly from signed session."""
    user_id: str
    org_id: str
    email: str
    role: str
    session_id: str
    is_authenticated: bool = True


# ==============================================================================
# ENVIRONMENT & SECRET HYGIENE HELPERS
# ==============================================================================

def is_production_mode() -> bool:
    """Detects whether ClauseGuard is running in production (Vercel or explicit ENV)."""
    if os.environ.get("VERCEL"):
        return True
    for var in ("NODE_ENV", "ENV", "ENVIRONMENT", "APP_ENV", "CLAUSEGUARD_ENV"):
        val = os.environ.get(var, "").strip().lower()
        if val in ("production", "prod"):
            return True
    return False


def get_auth_secret_key() -> str:
    """
    Returns configured AUTH_SECRET_KEY.
    Fails closed in production if secret key is unset, placeholder, or insufficient entropy.
    """
    secret = os.environ.get("AUTH_SECRET_KEY", "").strip()
    if is_production_mode():
        if not secret or secret.startswith("your_") or secret == DEV_AUTH_SECRET_KEY or len(secret) < 32:
            raise ProductionAuthConfigurationError(
                "Production configuration error: AUTH_SECRET_KEY must be set to a secure, high-entropy key (at least 32 characters)."
            )
        return secret

    # Local development / test fallback
    return secret if (secret and not secret.startswith("your_")) else DEV_AUTH_SECRET_KEY


def is_demo_auth_allowed() -> bool:
    """
    Evaluates whether demo authentication is permitted.
    Strictly rejected in production or Vercel mode. Defaults to False.
    """
    if is_production_mode():
        return False
    val = os.environ.get("ENABLE_DEMO_AUTH", "false").strip().lower()
    return val in ("true", "1", "yes")


# ==============================================================================
# CRYPTOGRAPHIC SIGNED SESSION ENGINE (HMAC-SHA256)
# ==============================================================================

def _base64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _base64url_decode(data: str) -> bytes:
    padding = 4 - (len(data) % 4)
    if padding != 4:
        data += "=" * padding
    return base64.urlsafe_b64decode(data.encode("ascii"))


def create_signed_token_string(payload: Dict[str, Any], secret_key: str) -> str:
    """Creates a URL-safe signed session token string: <payload_b64>.<sig_b64>."""
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    payload_b64 = _base64url_encode(payload_bytes)
    signature = hmac.new(secret_key.encode("utf-8"), payload_b64.encode("utf-8"), hashlib.sha256).digest()
    sig_b64 = _base64url_encode(signature)
    return f"{payload_b64}.{sig_b64}"


def parse_and_verify_token_string(token: str, secret_key: str) -> Dict[str, Any]:
    """Validates HMAC signature and expiry. Raises AuthSecurityError on failure."""
    if not token or "." not in token:
        raise AuthSecurityError("Malformed session token.")

    parts = token.split(".")
    if len(parts) != 2:
        raise AuthSecurityError("Invalid session token format.")

    payload_b64, given_sig_b64 = parts[0], parts[1]
    expected_sig = hmac.new(secret_key.encode("utf-8"), payload_b64.encode("utf-8"), hashlib.sha256).digest()
    expected_sig_b64 = _base64url_encode(expected_sig)

    if not hmac.compare_digest(given_sig_b64, expected_sig_b64):
        raise AuthSecurityError("Session token signature verification failed.")

    try:
        payload_bytes = _base64url_decode(payload_b64)
        payload = json.loads(payload_bytes.decode("utf-8"))
    except Exception as e:
        raise AuthSecurityError(f"Corrupted session token payload: {e}")

    # Expiry verification
    exp = payload.get("exp")
    if not exp or time.time() > float(exp):
        raise AuthSecurityError("Session token has expired.")

    return payload


# ==============================================================================
# SEEDING & DATABASE RECORD PROVISIONING
# ==============================================================================

def ensure_seeded_demo_accounts() -> None:
    """Pre-seeds the 3 demo organization seats in the database for gated testing/demo."""
    with session_scope() as session:
        for key, info in SEEDED_DEMO_USERS.items():
            org = session.query(Organization).filter(Organization.org_id == info["org_id"]).first()
            if not org:
                org = Organization(
                    org_id=info["org_id"],
                    name=info["org_name"],
                    slug=info["org_id"],
                    status="ACTIVE",
                    created_at=datetime.utcnow()
                )
                session.add(org)
                session.flush()

            usr = session.query(User).filter(User.user_id == info["user_id"]).first()
            if not usr:
                usr = User(
                    user_id=info["user_id"],
                    org_id=info["org_id"],
                    email=info["email"],
                    role=info["role"],
                    created_at=datetime.utcnow()
                )
                session.add(usr)
                session.flush()
            else:
                usr.role = info["role"]
                usr.email = info["email"]


def create_user_session(
    user_id: str,
    org_id: str,
    role: str,
    ttl_seconds: int = DEFAULT_SESSION_TTL_SECONDS
) -> Tuple[str, Dict[str, Any]]:
    """
    Persists a verified session in `user_sessions` and returns a signed token string.
    """
    secret_key = get_auth_secret_key()
    session_id = f"sess_{uuid.uuid4().hex}"
    now_ts = int(time.time())
    exp_ts = now_ts + ttl_seconds
    expires_at = datetime.utcfromtimestamp(exp_ts)

    with session_scope() as session:
        # Verify user & org exist in database
        user = session.query(User).filter(User.user_id == user_id, User.org_id == org_id).first()
        if not user:
            raise AuthSecurityError(f"User {user_id} not found in organization {org_id}.")

        # Enforce server-side role resolution: trust database role over client parameter
        trusted_role = user.role

        sess_rec = UserSession(
            session_id=session_id,
            user_id=user_id,
            org_id=org_id,
            role=trusted_role,
            created_at=datetime.utcnow(),
            expires_at=expires_at,
            is_revoked=False
        )
        session.add(sess_rec)

    payload = {
        "session_id": session_id,
        "user_id": user_id,
        "org_id": org_id,
        "role": trusted_role,
        "iat": now_ts,
        "exp": exp_ts
    }
    token = create_signed_token_string(payload, secret_key)
    return token, payload


def verify_active_session(token: str) -> AuthenticatedUser:
    """
    Verifies cryptographic signature, expiry, and queries database to ensure session is not revoked.
    Returns trusted AuthenticatedUser with database-authoritative role.
    """
    secret_key = get_auth_secret_key()
    payload = parse_and_verify_token_string(token, secret_key)

    session_id = payload.get("session_id")
    user_id = payload.get("user_id")
    org_id = payload.get("org_id")

    with session_scope() as session:
        sess_record = session.query(UserSession).filter(UserSession.session_id == session_id).first()
        if not sess_record:
            raise AuthSecurityError("Session not found in server registry.")
        if sess_record.is_revoked:
            raise AuthSecurityError("Session has been revoked.")
        if sess_record.expires_at < datetime.utcnow():
            raise AuthSecurityError("Session record has expired.")
        if sess_record.user_id != user_id or sess_record.org_id != org_id:
            raise AuthSecurityError("Session identity mismatch.")

        # Resolve authoritative user record
        user = session.query(User).filter(User.user_id == user_id, User.org_id == org_id).first()
        if not user:
            raise AuthSecurityError("Associated user record not found or inaccessible.")

        # Verify tenant organization is active
        org = session.query(Organization).filter(Organization.org_id == org_id).first()
        if not org or org.status != "ACTIVE":
            raise AuthSecurityError("Associated organization is inactive or disabled.")

        return AuthenticatedUser(
            user_id=user.user_id,
            org_id=user.org_id,
            email=user.email,
            role=user.role,
            session_id=session_id,
            is_authenticated=True
        )


def revoke_user_session(session_id: str) -> bool:
    """Server-side session revocation."""
    with session_scope() as session:
        sess = session.query(UserSession).filter(UserSession.session_id == session_id).first()
        if sess:
            sess.is_revoked = True
            sess.revoked_at = datetime.utcnow()
            return True
        return False


def rotate_user_session(old_token: str) -> Tuple[str, AuthenticatedUser]:
    """Rotates an existing active session to a fresh session token."""
    auth_user = verify_active_session(old_token)
    new_token, payload = create_user_session(auth_user.user_id, auth_user.org_id, auth_user.role)

    # Link rotation and revoke previous session
    with session_scope() as session:
        old_sess = session.query(UserSession).filter(UserSession.session_id == auth_user.session_id).first()
        if old_sess:
            old_sess.is_revoked = True
            old_sess.revoked_at = datetime.utcnow()
            old_sess.rotated_to_session_id = payload["session_id"]

    new_auth_user = AuthenticatedUser(
        user_id=auth_user.user_id,
        org_id=auth_user.org_id,
        email=auth_user.email,
        role=auth_user.role,
        session_id=payload["session_id"],
        is_authenticated=True
    )
    return new_token, new_auth_user


# ==============================================================================
# AUDIT TRAIL LOGGING
# ==============================================================================

def log_governance_audit_event(
    org_id: str,
    actor_id: str,
    actor_role: str,
    action: str,
    audit_id: Optional[str] = None,
    finding_id: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None
) -> str:
    """Persists an immutable record to the governance audit trail."""
    event_id = f"evt_{uuid.uuid4().hex}"
    with session_scope() as session:
        record = GovernanceAuditTrailRecord(
            event_id=event_id,
            org_id=org_id,
            audit_id=audit_id,
            finding_id=finding_id,
            actor_id=actor_id,
            actor_role=actor_role,
            action=action,
            details_json=json.dumps(details or {}),
            timestamp=datetime.utcnow()
        )
        session.add(record)
    return event_id


# ==============================================================================
# FASTAPI DEPENDENCY INJECTION (AUTHENTICATION & RBAC)
# ==============================================================================

def get_current_user_optional(
    authorization: Optional[str] = Header(None),
    clauseguard_session: Optional[str] = Cookie(None)
) -> Optional[AuthenticatedUser]:
    """
    Extracts and verifies session token if present.
    Never trusts spoofed headers (X-Tenant-Org-ID / Role).
    Returns None if no token is provided.
    """
    raw_token = None
    if authorization and authorization.startswith("Bearer "):
        raw_token = authorization.replace("Bearer ", "").strip()
    elif clauseguard_session:
        raw_token = clauseguard_session.strip()

    if not raw_token:
        return None

    try:
        return verify_active_session(raw_token)
    except AuthSecurityError as e:
        logger.warning("Session verification failed: %s", e)
        raise HTTPException(status_code=401, detail=f"Authentication failed: {str(e)}")


def get_current_user(
    auth_user: Optional[AuthenticatedUser] = Depends(get_current_user_optional)
) -> AuthenticatedUser:
    """
    Enforces mandatory authentication. Rejects unauthenticated requests with HTTP 401.
    """
    if not auth_user:
        raise HTTPException(status_code=401, detail="Authentication required. Please sign in.")
    return auth_user


def require_role(*allowed_roles: str):
    """
    Dependency factory enforcing strict role-based access control (RBAC).
    Returns HTTP 403 if authenticated user's role is not in allowed_roles.
    """
    def _role_checker(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
        if user.role not in allowed_roles:
            logger.warning(
                "Access denied for user %s with role '%s'. Required roles: %s",
                user.user_id, user.role, allowed_roles
            )
            raise HTTPException(
                status_code=403,
                detail=f"Permission denied: Action restricted to {', '.join(allowed_roles)}. Your current role is '{user.role}'."
            )
        return user
    return _role_checker
