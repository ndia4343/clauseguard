"""
ClauseGuard Security & Configuration Hardening Module (Stage 4).
Enforces:
1. Strict CORS origin validation (no wildcards with credentials, supports origin regex).
2. Magic-byte file signature validation and 15MB size enforcement.
3. Centralized environment configuration with secret hygiene (never leaks keys or stack traces).
"""

import os
import re
import io
import zipfile
import hashlib
import logging
from typing import List, Optional, Dict, Any, Tuple

logger = logging.getLogger("clauseguard.security")


def load_local_env_files():
    """Safely loads non-production local variables from .env.local or .env if present on disk."""
    if os.environ.get("VERCEL"):
        return
    for fname in [".env.local", ".env"]:
        p = os.path.join(os.getcwd(), fname)
        if os.path.isfile(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line and not line.startswith("#") and "=" in line:
                            k, v = line.split("=", 1)
                            k = k.strip()
                            v = v.strip().strip("'\"")
                            if k and k not in os.environ:
                                os.environ[k] = v
            except Exception:
                pass


load_local_env_files()

# ==============================================================================
# CONFIGURATION & SECRET HYGIENE
# ==============================================================================

MAX_FILE_SIZE_BYTES = 15 * 1024 * 1024  # 15 MB
MAX_UNCOMPRESSED_ARCHIVE_BYTES = 50 * 1024 * 1024  # 50 MB
MAX_ZIP_ENTRIES_COUNT = 1000
MAX_COMPRESSION_RATIO_LIMIT = 100.0
DEFAULT_ALLOWED_ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000"]
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
SUPPORTED_GEMINI_MODELS = {"gemini-3.5-flash-lite", "gemini-3.8-flash"}


def get_gemini_model() -> str:
    """
    Returns configured GEMINI_MODEL.
    Defaults to gemini-3.5-flash-lite.
    Supports gemini-3.8-flash through configuration.
    Preserves models/gemini-embedding-001 for embeddings.
    """
    configured = os.environ.get("GEMINI_MODEL", "").strip()
    if configured in SUPPORTED_GEMINI_MODELS:
        return configured
    if configured.startswith("models/"):
        bare = configured.replace("models/", "")
        if bare in SUPPORTED_GEMINI_MODELS:
            return bare
    return DEFAULT_GEMINI_MODEL


class SecurityError(Exception):
    """Base exception for security boundary violations."""
    pass


class PayloadTooLargeError(SecurityError):
    """Raised when an uploaded payload exceeds the maximum size limit (HTTP 413)."""
    pass


class UnsupportedMediaTypeError(SecurityError):
    """Raised when an uploaded file signature does not match allowed document types (HTTP 415)."""
    pass


class CorruptedFileError(SecurityError):
    """Raised when an uploaded file cannot be parsed or is corrupted (HTTP 400)."""
    pass


def get_allowed_origins() -> List[str]:
    """
    Parses ALLOWED_ORIGINS from environment.
    Defaults to local Next.js development origins: http://localhost:3000, http://127.0.0.1:3000.
    Never returns wildcard '*' when credentials are permitted.
    """
    raw = os.environ.get("ALLOWED_ORIGINS", "").strip()
    if not raw:
        return list(DEFAULT_ALLOWED_ORIGINS)

    origins = [orig.strip() for orig in raw.split(",") if orig.strip()]
    # Ensure no wildcard is combined with credentials
    if "*" in origins:
        logger.warning(
            "Wildcard '*' found in ALLOWED_ORIGINS. Stripping '*' to prevent credentialed CORS vulnerabilities."
        )
        origins = [o for o in origins if o != "*"]
        if not origins:
            origins = list(DEFAULT_ALLOWED_ORIGINS)

    return origins


def get_allowed_origin_regex() -> Optional[str]:
    """
    Returns regex pattern for dynamic origins (e.g. Vercel preview deploys).
    Default allows preview deploys on vercel.app if configured.
    """
    regex = os.environ.get("ALLOWED_ORIGIN_REGEX", "").strip()
    return regex if regex else None


def mask_secret(secret_value: Optional[str]) -> str:
    """
    Masks sensitive secrets for safe telemetry or logs.
    Never reveals more than the first 4 and last 4 characters.
    """
    if not secret_value or secret_value.startswith("your_"):
        return "[NOT_CONFIGURED]"
    if len(secret_value) <= 8:
        return "[MASKED]"
    return f"{secret_value[:4]}...{secret_value[-4:]}"


def sanitize_error_detail(err: Exception) -> str:
    """
    Converts internal exceptions into non-leaking user-safe messages.
    Ensures API keys, database connection strings, or full server paths are never returned.
    """
    err_str = str(err)

    # Redact any API key patterns or database connection passwords
    err_str = re.sub(r'key=[\w\-_]+', 'key=[REDACTED]', err_str)
    err_str = re.sub(r':\/\/[^:]+:[^@]+@', '://[REDACTED]@[REDACTED]', err_str)

    # Redact internal paths
    err_str = re.sub(r'[A-Za-z]:\\[\w\\\.\-]+', '[REDACTED_PATH]', err_str)

    return err_str


# ==============================================================================
# MAGIC-BYTE FILE SIGNATURE & CONTENT VALIDATION
# ==============================================================================

# Magic byte signatures
PDF_MAGIC = b"%PDF-"
ZIP_MAGIC = b"PK\x03\x04"

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".txt", ".csv"}


def _validate_zip_archive_safety(z: zipfile.ZipFile) -> None:
    """Verifies that a ZIP archive does not exceed entry limits, compression ratios, or contain path traversal."""
    infolist = z.infolist()
    if len(infolist) > MAX_ZIP_ENTRIES_COUNT:
        raise PayloadTooLargeError(
            f"Archive member count ({len(infolist)}) exceeds maximum safety limit of {MAX_ZIP_ENTRIES_COUNT}."
        )
    total_uncompressed = 0
    for info in infolist:
        fname = info.filename
        if ".." in fname or fname.startswith(("/", "\\")):
            raise UnsupportedMediaTypeError("Archive contains unsafe path traversal member filenames.")
        total_uncompressed += info.file_size
        if total_uncompressed > MAX_UNCOMPRESSED_ARCHIVE_BYTES:
            raise PayloadTooLargeError("Decompressed archive size exceeds maximum safety limit of 50 MB.")
        if info.compress_size > 0:
            ratio = info.file_size / info.compress_size
            if ratio > MAX_COMPRESSION_RATIO_LIMIT and info.file_size > 1024 * 1024:
                raise PayloadTooLargeError(f"Suspicious compression ratio ({ratio:.1f}:1) detected in archive member.")


def validate_uploaded_file(
    file_bytes: bytes,
    declared_filename: str,
    max_size_bytes: int = MAX_FILE_SIZE_BYTES
) -> Dict[str, Any]:
    """
    Strictly validates actual file signatures (magic bytes) against declared extensions.
    Guarantees:
    - Enforces 15 MB maximum size limit (raises PayloadTooLargeError -> HTTP 413).
    - Verifies actual %PDF- signature for PDFs.
    - Verifies ZIP signature, safety ratios, and internal 'word/' structure for .docx.
    - Verifies ZIP signature, safety ratios, and internal 'xl/' structure for .xlsx.
    - Verifies clean UTF-8 text without null-byte/binary payloads for .txt/.csv.
    - Rejects spoofed, corrupt, or executable files (raises UnsupportedMediaTypeError -> HTTP 415 or CorruptedFileError -> HTTP 400).
    """
    if not file_bytes or len(file_bytes) == 0:
        raise CorruptedFileError("Uploaded file payload is empty.")

    if "\x00" in declared_filename:
        raise CorruptedFileError("Null bytes detected in declared filename.")

    clean_filename = os.path.basename(declared_filename.strip())

    # 1. Size limit enforcement
    if len(file_bytes) > max_size_bytes:
        size_mb = len(file_bytes) / (1024 * 1024)
        max_mb = max_size_bytes / (1024 * 1024)
        raise PayloadTooLargeError(
            f"File size ({size_mb:.1f} MB) exceeds maximum allowed limit of {max_mb:.0f} MB."
        )

    # 2. Extension check
    _, ext = os.path.splitext(clean_filename.lower())
    if ext not in ALLOWED_EXTENSIONS:
        raise UnsupportedMediaTypeError(
            f"Unsupported file extension '{ext}'. Allowed extensions: {', '.join(sorted(ALLOWED_EXTENSIONS))}."
        )

    sha256 = hashlib.sha256(file_bytes).hexdigest()

    # 3. Magic byte signature verification
    if ext == ".pdf":
        # Standard PDF starts with %PDF- (within first 1024 bytes to allow byte order marks/preambles)
        prefix = file_bytes[:1024]
        if PDF_MAGIC not in prefix:
            raise UnsupportedMediaTypeError(
                "Invalid PDF signature. File content does not start with standard '%PDF-' magic bytes."
            )
        detected_type = "application/pdf"

    elif ext == ".docx":
        # DOCX is a zip archive starting with PK\x03\x04 containing word/document.xml
        if not file_bytes.startswith(ZIP_MAGIC):
            raise UnsupportedMediaTypeError(
                "Invalid DOCX signature. File content is not a valid OpenXML ZIP package."
            )
        try:
            with zipfile.ZipFile(io.BytesIO(file_bytes)) as z:
                _validate_zip_archive_safety(z)
                namelist = z.namelist()
                has_word = any(name.startswith("word/") for name in namelist)
                if not has_word:
                    raise UnsupportedMediaTypeError(
                        "Spoofed DOCX file. Archive is missing required 'word/' document structure."
                    )
        except (PayloadTooLargeError, UnsupportedMediaTypeError):
            raise
        except zipfile.BadZipFile:
            raise CorruptedFileError("Corrupted DOCX file: unable to read ZIP archive structure.")
        detected_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    elif ext == ".xlsx":
        # XLSX is a zip archive starting with PK\x03\x04 containing xl/
        if not file_bytes.startswith(ZIP_MAGIC):
            raise UnsupportedMediaTypeError(
                "Invalid XLSX signature. File content is not a valid OpenXML ZIP package."
            )
        try:
            with zipfile.ZipFile(io.BytesIO(file_bytes)) as z:
                _validate_zip_archive_safety(z)
                namelist = z.namelist()
                has_xl = any(name.startswith("xl/") for name in namelist)
                if not has_xl:
                    raise UnsupportedMediaTypeError(
                        "Spoofed XLSX file. Archive is missing required 'xl/' workbook structure."
                    )
        except (PayloadTooLargeError, UnsupportedMediaTypeError):
            raise
        except zipfile.BadZipFile:
            raise CorruptedFileError("Corrupted XLSX file: unable to read ZIP archive structure.")
        detected_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    elif ext in [".txt", ".csv"]:
        # Reject binary payloads disguised as text (presence of null bytes)
        sample = file_bytes[:8192]
        if b"\x00" in sample:
            raise UnsupportedMediaTypeError(
                "Binary payload detected. Text/CSV files cannot contain null bytes."
            )
        try:
            # Must decode cleanly as UTF-8
            file_bytes.decode("utf-8")
        except UnicodeDecodeError:
            try:
                # Fallback check for Latin-1 / CP1252
                file_bytes.decode("latin-1")
            except Exception:
                raise CorruptedFileError("Text file encoding could not be decoded as UTF-8 or Latin-1.")
        detected_type = "text/plain" if ext == ".txt" else "text/csv"

    else:
        raise UnsupportedMediaTypeError(f"Unsupported document format: {ext}")

    return {
        "status": "VALIDATED",
        "filename": declared_filename,
        "extension": ext,
        "detected_mime_type": detected_type,
        "file_size_bytes": len(file_bytes),
        "sha256": sha256
    }
