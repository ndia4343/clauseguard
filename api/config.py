"""
ContractOps Configuration & External Integrations Module.
Provides centralized configuration helpers and SSRF-hardened webhook validation:
- Make.com outbound transmittal webhook dispatch with strict SSRF validation.
"""

import os
import re
import urllib.parse
import logging
from typing import Optional, Dict, Any, Tuple
import httpx

from api.security import sanitize_error_detail

logger = logging.getLogger("contractops.config")

MAKE_TRANSMITTAL_WEBHOOK_URL_ENV = "MAKE_TRANSMITTAL_WEBHOOK_URL"
VALID_MAKE_HOST_SUFFIXES = (".make.com", ".integromat.com")
VALID_MAKE_EXACT_HOSTS = ("make.com", "integromat.com")


def get_make_transmittal_webhook_url() -> Optional[str]:
    """
    Returns the configured MAKE_TRANSMITTAL_WEBHOOK_URL environment variable,
    or None if unset or blank.
    """
    raw = os.environ.get(MAKE_TRANSMITTAL_WEBHOOK_URL_ENV, "").strip()
    return raw if raw else None


def validate_make_webhook_url(url: str) -> bool:
    """
    Strictly validates that a Make.com webhook URL adheres to security & SSRF guardrails:
    1. Must use HTTPS scheme (rejects HTTP, file://, ftp://, etc.).
    2. Hostname must be an official Make / Integromat domain (*.make.com or *.integromat.com).
    3. No credentials (userinfo) in the authority component.
    4. Rejects localhost, private IP ranges, and internal network addresses.
    """
    if not url or not isinstance(url, str):
        raise ValueError("Make.com webhook URL cannot be empty.")

    clean_url = url.strip()
    parsed = urllib.parse.urlparse(clean_url)

    if parsed.scheme.lower() != "https":
        raise ValueError(
            f"Invalid webhook URL scheme '{parsed.scheme}'. Make.com webhook URL must strictly use HTTPS."
        )

    if not parsed.netloc:
        raise ValueError("Invalid webhook URL: missing authority/hostname.")

    if parsed.username or parsed.password:
        raise ValueError("Invalid webhook URL: embedded credentials are not permitted.")

    hostname = (parsed.hostname or "").lower().strip()
    if not hostname:
        raise ValueError("Invalid webhook URL: empty hostname.")

    is_valid_host = (
        hostname in VALID_MAKE_EXACT_HOSTS or
        any(hostname.endswith(suffix) for suffix in VALID_MAKE_HOST_SUFFIXES)
    )

    if not is_valid_host:
        raise ValueError(
            f"Invalid Make.com webhook host '{hostname}'. Host must end with '.make.com' or '.integromat.com'."
        )

    return True


async def dispatch_make_transmittal_webhook(
    payload: Dict[str, Any],
    webhook_url: Optional[str] = None,
    timeout_seconds: float = 5.0
) -> Tuple[bool, str]:
    """
    Asynchronously posts commercial transmittal brief payload to Make.com webhook.
    Returns (success: bool, delivery_message: str).
    Guarantees:
    - Never raises unhandled exceptions to avoid breaking the governance audit trail.
    - Validates target URL against SSRF rules before dispatch.
    - Gracefully handles timeouts (5s default) and HTTP error statuses.
    """
    target_url = webhook_url or get_make_transmittal_webhook_url()
    if not target_url:
        return False, "Logged to Governance Trail (Email Webhook Not Configured)"

    try:
        validate_make_webhook_url(target_url)
    except ValueError as e:
        logger.error("Make.com webhook URL validation failed: %s", e)
        return False, f"Invalid Make.com webhook configuration: {str(e)}"

    try:
        async with httpx.AsyncClient(timeout=timeout_seconds) as client:
            res = await client.post(target_url, json=payload)
            if 200 <= res.status_code < 300:
                return True, "Dispatched via Email Webhook"
            else:
                logger.warning("Make.com webhook returned HTTP %d: %s", res.status_code, res.text[:200])
                return False, f"Make.com webhook returned HTTP {res.status_code}"
    except httpx.TimeoutException:
        logger.warning("Make.com webhook timed out after %.1f seconds", timeout_seconds)
        return False, "Make.com webhook timed out"
    except Exception as e:
        logger.error("Make.com webhook dispatch error: %s", e)
        return False, f"Make.com webhook error: {sanitize_error_detail(e)}"
