"""
ClauseGuard Relational Persistence Layer (Stage 3).
Supports SQLite (local development / testing) and PostgreSQL (production).
Enforces foreign-key constraints, parameterized transactions, and indexing.
"""

import os
import sys
import json
import uuid
import shutil
import logging
import tempfile
from datetime import datetime
from contextlib import contextmanager
from typing import Generator, Optional

from sqlalchemy import (
    create_engine,
    Column,
    String,
    Integer,
    Boolean,
    DateTime,
    Text,
    ForeignKey,
    Index,
    event,
)
from sqlalchemy.orm import declarative_base, sessionmaker, Session, relationship, synonym
from sqlalchemy.engine import Engine

logger = logging.getLogger("clauseguard.database")

Base = declarative_base()

# ==============================================================================
# SECURE STORAGE PATH CONFIGURATION (WITH VERCEL /TMP FALLBACK)
# ==============================================================================

def get_data_dir() -> str:
    """Returns local data directory, defaulting to /tmp on Vercel serverless."""
    if os.environ.get("CLAUSEGUARD_DATA_DIR"):
        return os.environ["CLAUSEGUARD_DATA_DIR"]
    if os.environ.get("VERCEL"):
        return "/tmp"
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    return os.path.join(project_root, "data")

def get_secure_vault_dir() -> str:
    """Returns the secure vault storage directory, honoring VERCEL environment overrides."""
    if os.environ.get("CLAUSEGUARD_VAULT_DIR"):
        return os.environ["CLAUSEGUARD_VAULT_DIR"]
    if os.environ.get("VERCEL"):
        return "/tmp/secure_vault"
    return os.path.join(get_data_dir(), "secure_vault")

def get_default_sqlite_path() -> str:
    """Returns the default SQLite persistent database path."""
    if os.environ.get("CLAUSEGUARD_DB_PATH"):
        return os.environ["CLAUSEGUARD_DB_PATH"]
    if os.environ.get("VERCEL"):
        return "/tmp/clauseguard_persistent.db"
    return os.path.join(get_data_dir(), "clauseguard_persistent.db")

def get_database_url() -> str:
    return os.environ.get("DATABASE_URL") or f"sqlite:///{get_default_sqlite_path()}"

DATA_DIR = get_data_dir()
SECURE_VAULT_DIR = get_secure_vault_dir()
DEFAULT_SQLITE_PATH = get_default_sqlite_path()

try:
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(SECURE_VAULT_DIR, exist_ok=True)
except Exception as _dir_err:
    logger.warning("Could not create local data directories (%s), falling back to tempdir", _dir_err)
    DATA_DIR = tempfile.gettempdir() if sys.platform == "win32" else "/tmp"
    SECURE_VAULT_DIR = os.path.join(DATA_DIR, "secure_vault")
    DEFAULT_SQLITE_PATH = os.path.join(DATA_DIR, "clauseguard_persistent.db")
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(SECURE_VAULT_DIR, exist_ok=True)

DATABASE_URL = get_database_url()


def backup_database_if_exists(db_path: Optional[str] = None) -> Optional[str]:
    """
    Backs up existing SQLite database before schema migrations to ensure preservation.
    Never drops or destroys customer data.
    """
    target_path = db_path or (
        DATABASE_URL.replace("sqlite:///", "") if DATABASE_URL.startswith("sqlite") else DEFAULT_SQLITE_PATH
    )
    if os.path.exists(target_path) and os.path.isfile(target_path) and os.path.getsize(target_path) > 0:
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        backup_path = f"{target_path}.bak_{timestamp}"
        try:
            shutil.copy2(target_path, backup_path)
            logger.info("Backed up persistent database to %s", backup_path)
            return backup_path
        except Exception as e:
            logger.warning("Database backup could not be completed: %s", e)
    return None


# ==============================================================================
# RELATIONAL MODELS WITH TENANT ISOLATION (ORG_ID)
# ==============================================================================

class Organization(Base):
    """Multi-tenant organization boundary."""
    __tablename__ = "organizations"

    org_id = Column(String(64), primary_key=True)
    name = Column(String(255), nullable=False)
    slug = Column(String(64), unique=True, nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    status = Column(String(32), default="ACTIVE", nullable=False)

    users = relationship("User", back_populates="organization", cascade="all, delete-orphan")
    documents = relationship("Document", back_populates="organization", cascade="all, delete-orphan")
    audits = relationship("AuditRecord", back_populates="organization", cascade="all, delete-orphan")


class User(Base):
    """Workspace seat belonging strictly to an Organization."""
    __tablename__ = "users"

    user_id = Column(String(64), primary_key=True)
    org_id = Column(String(64), ForeignKey("organizations.org_id", ondelete="CASCADE"), nullable=False, index=True)
    email = Column(String(255), nullable=False)
    role = Column(String(64), nullable=False)  # commercial_director, quantity_surveyor, site_project_manager
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    organization = relationship("Organization", back_populates="users")
    signoffs = relationship("GovernanceSignoffRecord", back_populates="user")
    sessions = relationship("UserSession", back_populates="user", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_users_org_email", "org_id", "email", unique=True),
    )


class Document(Base):
    """Encrypted or private customer contract file stored in non-public vault."""
    __tablename__ = "documents"

    doc_id = Column(String(64), primary_key=True)
    org_id = Column(String(64), ForeignKey("organizations.org_id", ondelete="CASCADE"), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    doc_type = Column(String(64), nullable=False)
    sha256_hash = Column(String(64), nullable=False)
    storage_path = Column(String(512), nullable=False)  # Path in secure_vault (never public/)
    file_size_bytes = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    created_by_user_id = Column(String(64), ForeignKey("users.user_id"), nullable=True)

    organization = relationship("Organization", back_populates="documents")
    audits = relationship("AuditRecord", back_populates="document")

    __table_args__ = (
        Index("ix_documents_org_created", "org_id", "created_at"),
        Index("ix_documents_org_hash", "org_id", "sha256_hash"),
    )


class AuditRecord(Base):
    """Persistent audit entity for commercial contracts, change orders, COIs, or pay apps."""
    __tablename__ = "audit_records"

    audit_id = Column(String(64), primary_key=True)
    org_id = Column(String(64), ForeignKey("organizations.org_id", ondelete="CASCADE"), nullable=False, index=True)
    doc_id = Column(String(64), ForeignKey("documents.doc_id", ondelete="SET NULL"), nullable=True, index=True)
    doc_type = Column(String(64), nullable=False)
    currency = Column(String(16), default="USD", nullable=False)
    contract_standard = Column(String(32), default="Bespoke", nullable=False)
    project_reference = Column(String(255), nullable=False)
    audit_timestamp = Column(String(64), nullable=False)
    overall_risk_score = Column(Integer, nullable=False)
    risk_grade = Column(String(32), nullable=False)
    compliance_status = Column(String(64), nullable=False)
    site_clearance_verdict = Column(String(64), nullable=True)
    executive_summary = Column(Text, nullable=False)
    workflow_metrics_json = Column(Text, default="{}", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    created_by_user_id = Column(String(64), nullable=True)

    organization = relationship("Organization", back_populates="audits")
    document = relationship("Document", back_populates="audits")
    findings = relationship("AuditFindingRecord", back_populates="audit", cascade="all, delete-orphan")
    signoffs = relationship("GovernanceSignoffRecord", back_populates="audit", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_audits_org_created", "org_id", "created_at"),
        Index("ix_audits_org_proj", "org_id", "project_reference"),
    )


class AuditFindingRecord(Base):
    """Verbatim or omission finding anchored to an AuditRecord."""
    __tablename__ = "audit_findings"

    id = Column(String(128), primary_key=True, default=lambda: str(uuid.uuid4()))
    finding_id = Column(String(64), nullable=False)
    audit_id = Column(String(64), ForeignKey("audit_records.audit_id", ondelete="CASCADE"), nullable=False, index=True)
    org_id = Column(String(64), ForeignKey("organizations.org_id", ondelete="CASCADE"), nullable=False, index=True)
    category = Column(String(64), nullable=False)
    severity = Column(String(32), nullable=False)
    issue_title = Column(String(255), nullable=False)
    verbatim_excerpt = Column(Text, nullable=True)
    page_number = Column(Integer, nullable=True)
    clause_reference = Column(String(128), nullable=True)
    char_offset = Column(Integer, nullable=True)
    is_omission = Column(Boolean, default=False, nullable=False)
    evidence_status = Column(String(64), default="VERIFIED_EXCERPT", nullable=False)
    commercial_impact = Column(Text, nullable=False)
    policy_or_threshold_breached = Column(Text, nullable=False)
    recommended_action = Column(Text, nullable=False)
    suggested_redline = Column(Text, nullable=True)

    audit = relationship("AuditRecord", back_populates="findings")

    __table_args__ = (
        Index("ix_findings_org_audit", "org_id", "audit_id"),
        Index("ix_findings_org_category", "org_id", "category"),
    )


class GovernanceSignoffRecord(Base):
    """Maker-Checker sign-off gate by authorized organizational seats."""
    __tablename__ = "governance_signoffs"

    signoff_id = Column(String(64), primary_key=True)
    id = synonym("signoff_id")
    audit_id = Column(String(64), ForeignKey("audit_records.audit_id", ondelete="CASCADE"), nullable=False, index=True)
    org_id = Column(String(64), ForeignKey("organizations.org_id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(64), ForeignKey("users.user_id"), nullable=False)
    role = Column(String(64), nullable=False)
    verdict = Column(String(32), nullable=False)  # APPROVED, REJECTED, CHANGES_REQUESTED
    notes = Column(Text, nullable=True)
    signed_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    audit = relationship("AuditRecord", back_populates="signoffs")
    user = relationship("User", back_populates="signoffs")

    __table_args__ = (
        Index("ix_signoffs_org_audit", "org_id", "audit_id"),
    )


class UserSession(Base):
    """Cryptographically verified user session records for server-side auth, revocation, and rotation."""
    __tablename__ = "user_sessions"

    session_id = Column(String(64), primary_key=True)
    user_id = Column(String(64), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    org_id = Column(String(64), ForeignKey("organizations.org_id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(64), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=False, index=True)
    revoked_at = Column(DateTime, nullable=True)
    is_revoked = Column(Boolean, default=False, nullable=False)
    rotated_to_session_id = Column(String(64), nullable=True)

    user = relationship("User", back_populates="sessions")

    __table_args__ = (
        Index("ix_sessions_user_org", "user_id", "org_id"),
        Index("ix_sessions_active", "session_id", "is_revoked", "expires_at"),
    )


class CompanyPlaybookRecord(Base):
    """Versioned commercial company playbook thresholds locked by Commercial Director."""
    __tablename__ = "company_playbooks"

    playbook_id = Column(String(64), primary_key=True)
    org_id = Column(String(64), ForeignKey("organizations.org_id", ondelete="CASCADE"), nullable=False, index=True)
    contract_standard = Column(String(32), nullable=False)  # FIDIC, JCT, NEC, AIA, Bespoke
    version = Column(Integer, nullable=False)
    thresholds_json = Column(Text, nullable=False)
    change_summary = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    created_by_user_id = Column(String(64), ForeignKey("users.user_id"), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

    __table_args__ = (
        Index("ix_playbooks_org_standard_ver", "org_id", "contract_standard", "version", unique=True),
    )


class GovernanceAuditTrailRecord(Base):
    """Immutable audit trail of security, sign-off, playbook, and dispatch events."""
    __tablename__ = "governance_audit_trail"

    event_id = Column(String(64), primary_key=True)
    org_id = Column(String(64), ForeignKey("organizations.org_id", ondelete="CASCADE"), nullable=False, index=True)
    audit_id = Column(String(64), ForeignKey("audit_records.audit_id", ondelete="SET NULL"), nullable=True, index=True)
    finding_id = Column(String(64), nullable=True)
    actor_id = Column(String(64), ForeignKey("users.user_id"), nullable=False)
    actor_role = Column(String(64), nullable=False)
    action = Column(String(64), nullable=False)  # PLAYBOOK_EDIT, PLAYBOOK_ROLLBACK, DIRECTOR_SIGN_OFF, BRIEF_DISPATCHED
    details_json = Column(Text, nullable=False, default="{}")
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    __table_args__ = (
        Index("ix_audit_trail_org_action", "org_id", "action", "timestamp"),
    )


# ==============================================================================
# DATABASE ENGINE & CONNECTION FACTORY
# ==============================================================================

def create_clauseguard_engine(database_url: Optional[str] = None) -> Engine:
    """Creates a configured SQLAlchemy Engine supporting SQLite and PostgreSQL."""
    db_url = database_url or get_database_url()
    is_sqlite = db_url.startswith("sqlite")
    connect_args = {"check_same_thread": False, "timeout": 30} if is_sqlite else {}

    engine = create_engine(
        db_url,
        connect_args=connect_args,
        pool_pre_ping=True,
    )

    if is_sqlite:
        @event.listens_for(engine, "connect")
        def set_sqlite_pragma(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()

    return engine


_engine: Optional[Engine] = None
_SessionFactory: Optional[sessionmaker] = None

def get_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = create_clauseguard_engine()
    return _engine


def reset_database_engine(new_engine: Optional[Engine] = None) -> None:
    """Resets the singleton database engine and session factory for clean test isolation and restarts."""
    global _engine, _SessionFactory
    if _engine is not None and new_engine is None:
        try:
            _engine.dispose()
        except Exception:
            pass
    _engine = new_engine
    _SessionFactory = None


def get_session_factory() -> sessionmaker:
    global _SessionFactory
    if _SessionFactory is None:
        _SessionFactory = sessionmaker(bind=get_engine(), expire_on_commit=False)
    return _SessionFactory

def init_db(engine: Optional[Engine] = None, backup: bool = True) -> None:
    """Initializes the relational schema and verifies table creation safely without destroying data."""
    if backup:
        backup_database_if_exists()
    target_engine = engine or get_engine()
    Base.metadata.create_all(bind=target_engine)
    logger.info("ClauseGuard relational database initialized successfully.")

@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """Provide a transactional scope around a series of operations."""
    factory = get_session_factory()
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
