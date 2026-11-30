import os
import io
import re
import json
import copy
import uuid
import zipfile
import tempfile
import logging
import html
from datetime import datetime, date
from typing import List, Optional, Dict, Any, Literal
import numpy as np
from pydantic import BaseModel, Field, model_validator, field_validator
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Query, Header, Depends, Cookie, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

try:
    from api.security import (
        MAX_FILE_SIZE_BYTES,
        get_allowed_origins,
        get_allowed_origin_regex,
        get_gemini_model,
        validate_uploaded_file,
        _validate_zip_archive_safety,
        PayloadTooLargeError,
        UnsupportedMediaTypeError,
        CorruptedFileError,
        SecurityError,
        sanitize_error_detail,
        mask_secret,
    )
except ImportError:
    from security import (
        MAX_FILE_SIZE_BYTES,
        get_allowed_origins,
        get_allowed_origin_regex,
        get_gemini_model,
        validate_uploaded_file,
        _validate_zip_archive_safety,
        PayloadTooLargeError,
        UnsupportedMediaTypeError,
        CorruptedFileError,
        SecurityError,
        sanitize_error_detail,
        mask_secret,
    )

try:
    from api.config import (
        dispatch_make_transmittal_webhook,
        get_make_transmittal_webhook_url,
        validate_make_webhook_url,
    )
except ImportError:
    from config import (
        dispatch_make_transmittal_webhook,
        get_make_transmittal_webhook_url,
        validate_make_webhook_url,
    )

try:
    from api.evidence_integrity import (
        PageInfo,
        build_page_map_from_pages,
        build_page_map_from_text,
        get_page_number_for_offset,
        find_nearest_clause_reference,
        extract_source_excerpt,
        verify_and_anchor_evidence,
    )
except ImportError:
    from evidence_integrity import (
        PageInfo,
        build_page_map_from_pages,
        build_page_map_from_text,
        get_page_number_for_offset,
        find_nearest_clause_reference,
        extract_source_excerpt,
        verify_and_anchor_evidence,
    )

try:
    from api.retrieval import (
        GEMINI_EMBEDDING_MODEL,
        ClauseChunk,
        chunk_contract_document,
        generate_gemini_embedding,
        generate_embeddings_batch,
        FAISSRetrievalIndex,
        NumPyCosineIndex,
        create_retrieval_index,
        retrieve_top_contract_clauses,
        format_retrieved_clauses_for_prompt,
        normalize_vector
    )
except ImportError:
    from retrieval import (
        GEMINI_EMBEDDING_MODEL,
        ClauseChunk,
        chunk_contract_document,
        generate_gemini_embedding,
        generate_embeddings_batch,
        FAISSRetrievalIndex,
        NumPyCosineIndex,
        create_retrieval_index,
        retrieve_top_contract_clauses,
        format_retrieved_clauses_for_prompt,
        normalize_vector
    )

try:
    from api.database import (
        init_db,
        session_scope,
        AuditRecord,
        AuditFindingRecord,
        GovernanceSignoffRecord,
        CompanyPlaybookRecord,
        GovernanceAuditTrailRecord,
        UserSession,
        User,
        Organization,
        reset_database_engine,
    )
    from api.auth import (
        AuthenticatedUser,
        get_auth_secret_key,
        is_demo_auth_allowed,
        is_production_mode,
        SEEDED_DEMO_USERS,
        ensure_seeded_demo_accounts,
        create_user_session,
        verify_active_session,
        revoke_user_session,
        rotate_user_session,
        get_current_user,
        get_current_user_optional,
        require_role,
        log_governance_audit_event,
        DEFAULT_SESSION_TTL_SECONDS,
    )
    from api.repository import (
        TenantContext,
        TenantSecurityError,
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
        get_tenant_isolation_status,
    )
except ImportError:
    from database import (
        init_db,
        session_scope,
        AuditRecord,
        AuditFindingRecord,
        GovernanceSignoffRecord,
        CompanyPlaybookRecord,
        GovernanceAuditTrailRecord,
        UserSession,
        User,
        Organization,
        reset_database_engine,
    )
    from auth import (
        AuthenticatedUser,
        get_auth_secret_key,
        is_demo_auth_allowed,
        is_production_mode,
        SEEDED_DEMO_USERS,
        ensure_seeded_demo_accounts,
        create_user_session,
        verify_active_session,
        revoke_user_session,
        rotate_user_session,
        get_current_user,
        get_current_user_optional,
        require_role,
        log_governance_audit_event,
        DEFAULT_SESSION_TTL_SECONDS,
    )
    from repository import (
        TenantContext,
        TenantSecurityError,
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
        get_tenant_isolation_status,
    )

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("clauseguard")

# Initialize relational database tables
try:
    init_db()
except Exception as _db_err:
    logger.warning("Relational database schema init notice (%s)", _db_err)

# ==============================================================================
# FASTAPI APPLICATION INITIALIZATION
# ==============================================================================
app = FastAPI(
    title="ContractOps Commercial Risk & Contract Control Engine",
    description=(
        "Everyday commercial risk and contract control engine for global builders, "
        "main contractors, estimators, and quantity surveyors working across "
        "FIDIC, JCT, NEC, AIA, and bespoke commercial construction agreements."
    ),
    version="2.1.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_allowed_origins(),
    allow_origin_regex=get_allowed_origin_regex(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), camera=(), microphone=()"
    if is_production_mode():
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


@app.exception_handler(PayloadTooLargeError)
async def payload_too_large_handler(request, exc: PayloadTooLargeError):
    return JSONResponse(
        status_code=413,
        content={"detail": sanitize_error_detail(exc), "error": "PayloadTooLarge"}
    )


@app.exception_handler(UnsupportedMediaTypeError)
async def unsupported_media_type_handler(request, exc: UnsupportedMediaTypeError):
    return JSONResponse(
        status_code=415,
        content={"detail": sanitize_error_detail(exc), "error": "UnsupportedMediaType"}
    )


@app.exception_handler(CorruptedFileError)
async def corrupted_file_handler(request, exc: CorruptedFileError):
    return JSONResponse(
        status_code=400,
        content={"detail": sanitize_error_detail(exc), "error": "CorruptedFile"}
    )

# ==============================================================================
# MULTI-CURRENCY SUPPORT & FORMATTING UTILITIES
# ==============================================================================
CURRENCY_SYMBOLS: Dict[str, str] = {
    "USD": "$",
    "GBP": "£",
    "EUR": "€",
    "AED": "AED ",
    "AUD": "A$",
    "CAD": "C$",
    "SGD": "S$",
    "NZD": "NZ$",
    "CHF": "CHF ",
    "JPY": "¥",
    "SAR": "SAR ",
    "QAR": "QAR ",
    "ZAR": "R "
}

def get_currency_symbol(currency: str = "USD") -> str:
    c = (currency or "USD").upper().strip()
    return CURRENCY_SYMBOLS.get(c, f"{c} ")

def format_money(amount: float, currency: str = "USD") -> str:
    sym = get_currency_symbol(currency)
    return f"{sym}{amount:,.2f}"

# ==============================================================================
# GLOBAL CONTRACT STANDARDS & PLAYBOOK PRESETS
# ==============================================================================
PLAYBOOK_PRESETS: Dict[str, Dict[str, Any]] = {
    "FIDIC": {
        "standard_code": "FIDIC",
        "standard_name": "FIDIC (Red / Yellow / Silver Book)",
        "jurisdiction": "International & Middle East Commercial / Infrastructure (UAE, Qatar, UK, Global)",
        "default_currency": "AED",
        "max_liquidated_damages_cap_pct": 10.0,
        "allow_pay_if_paid": False,
        "allow_uncapped_indemnity": False,
        "require_material_escalation": True,
        "standard_overhead_markup_pct": 10.0,
        "standard_profit_markup_pct": 5.0,
        "min_general_liability_per_occurrence": 2000000.0,
        "min_general_liability_aggregate": 4000000.0,
        "min_umbrella_liability": 5000000.0,
        "require_workers_comp": True,
        "require_additional_insured": True,
        "require_waiver_of_subrogation": True,
        "standard_retention_pct": 10.0,
        "min_retention_pct": 5.0,
        "max_retention_pct": 10.0,
        "notice_window_days": 28,
        "key_contract_clauses": [
            "Sub-Clause 20.1: Strict 28-day notice time-bar for claims and Extension of Time (EOT)",
            "Sub-Clause 13: Variations, Bill of Quantities rate adjustments, and Value Engineering",
            "Sub-Clause 14: Advance Payment, Retention Money, and Interim Payment Certificates",
            "Delay damages capped strictly at 10% of Contract Price",
            "Principal's Indemnity endorsement required on contractor insurance"
        ]
    },
    "JCT": {
        "standard_code": "JCT",
        "standard_name": "JCT (Joint Contracts Tribunal - Design and Build / Standard Building Contract)",
        "jurisdiction": "United Kingdom Commercial Construction",
        "default_currency": "GBP",
        "max_liquidated_damages_cap_pct": 10.0,
        "allow_pay_if_paid": False,
        "allow_uncapped_indemnity": False,
        "require_material_escalation": True,
        "standard_overhead_markup_pct": 10.0,
        "standard_profit_markup_pct": 5.0,
        "min_general_liability_per_occurrence": 2000000.0,
        "min_general_liability_aggregate": 5000000.0,
        "min_umbrella_liability": 5000000.0,
        "require_workers_comp": True,
        "require_additional_insured": True,
        "require_waiver_of_subrogation": True,
        "standard_retention_pct": 5.0,
        "min_retention_pct": 3.0,
        "max_retention_pct": 5.0,
        "notice_window_days": 14,
        "key_contract_clauses": [
            "Relevant Events: Contractual grounds for Extension of Time (EOT)",
            "Relevant Matters: Direct loss and/or expense claims for site disruption",
            "Housing Grants Act 1996 compliance: Interim Valuation Dates and Pay Less Notices",
            "Statutory adjudication rights under Section 108",
            "Retention standard 3% to 5% with half released at Practical Completion"
        ]
    },
    "NEC": {
        "standard_code": "NEC",
        "standard_name": "NEC (NEC3 / NEC4 Engineering and Construction Contract - ECC)",
        "jurisdiction": "UK, Commonwealth, Hong Kong, International Infrastructure",
        "default_currency": "GBP",
        "max_liquidated_damages_cap_pct": 10.0,
        "allow_pay_if_paid": False,
        "allow_uncapped_indemnity": False,
        "require_material_escalation": True,
        "standard_overhead_markup_pct": 10.0,
        "standard_profit_markup_pct": 5.0,
        "min_general_liability_per_occurrence": 2000000.0,
        "min_general_liability_aggregate": 5000000.0,
        "min_umbrella_liability": 5000000.0,
        "require_workers_comp": True,
        "require_additional_insured": True,
        "require_waiver_of_subrogation": True,
        "standard_retention_pct": 5.0,
        "min_retention_pct": 3.0,
        "max_retention_pct": 5.0,
        "notice_window_days": 8,
        "key_contract_clauses": [
            "Clause 15: Early Warning Notices (EWN) for time, cost, or quality risks",
            "Clause 60-65: Compensation Events (CE) for variations, delay, and physical conditions",
            "Defined Cost plus Fee Percentage via Schedule of Cost Components (SCC)",
            "Secondary Option X7: Delay damages with mandatory financial ceiling",
            "Clause 61.3: 8-week strict time-bar for Contractor CE notification"
        ]
    },
    "AIA": {
        "standard_code": "AIA",
        "standard_name": "AIA (American Institute of Architects - A201 / G702 / G703)",
        "jurisdiction": "United States Commercial Construction",
        "default_currency": "USD",
        "max_liquidated_damages_cap_pct": 10.0,
        "allow_pay_if_paid": False,
        "allow_uncapped_indemnity": False,
        "require_material_escalation": True,
        "standard_overhead_markup_pct": 10.0,
        "standard_profit_markup_pct": 5.0,
        "min_general_liability_per_occurrence": 2000000.0,
        "min_general_liability_aggregate": 4000000.0,
        "min_umbrella_liability": 5000000.0,
        "require_workers_comp": True,
        "require_additional_insured": True,
        "require_waiver_of_subrogation": True,
        "standard_retention_pct": 10.0,
        "min_retention_pct": 5.0,
        "max_retention_pct": 10.0,
        "notice_window_days": 21,
        "key_contract_clauses": [
            "AIA G702/G703 Application and Certificate for Payment",
            "Change Orders (AIA G701) and Construction Change Directives (CCD G714)",
            "Article 15: Claims for additional cost or time within 21 days",
            "Statutory conditional progress and final mechanic's lien waivers",
            "Additional Insured endorsements (ISO CG 20 10 / CG 20 37)"
        ]
    },
    "Bespoke": {
        "standard_code": "Bespoke",
        "standard_name": "Bespoke Main Contractor Commercial Subcontract",
        "jurisdiction": "Global Commercial & EPC Contracting",
        "default_currency": "USD",
        "max_liquidated_damages_cap_pct": 10.0,
        "allow_pay_if_paid": False,
        "allow_uncapped_indemnity": False,
        "require_material_escalation": True,
        "standard_overhead_markup_pct": 10.0,
        "standard_profit_markup_pct": 5.0,
        "min_general_liability_per_occurrence": 2000000.0,
        "min_general_liability_aggregate": 4000000.0,
        "min_umbrella_liability": 5000000.0,
        "require_workers_comp": True,
        "require_additional_insured": True,
        "require_waiver_of_subrogation": True,
        "standard_retention_pct": 10.0,
        "min_retention_pct": 5.0,
        "max_retention_pct": 10.0,
        "notice_window_days": 14,
        "key_contract_clauses": [
            "Contingent pay-if-paid / pay-when-paid clauses",
            "Unilateral contra-charges and back-charges without 48-hour cure notice",
            "Liquidated damages daily assessments without aggregate cap",
            "Asymmetric termination for convenience without demobilization compensation"
        ]
    }
}

# ==============================================================================
# EPHEMERAL DUCKDB STORAGE SETUP (/tmp or :memory:)
# ==============================================================================
def get_duckdb_path() -> str:
    """Return ephemeral storage path in /tmp (standard on Vercel/Linux) or system temp."""
    target_dir = "/tmp" if os.path.exists("/tmp") and os.access("/tmp", os.W_OK) else tempfile.gettempdir()
    return os.path.join(target_dir, "clauseguard_rates.duckdb")

def init_duckdb_schema_and_seed(conn):
    """Creates baseline rate card schema and seeds commercial construction / solar benchmarks."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS subcontractor_rate_card (
            item_code VARCHAR PRIMARY KEY,
            trade_discipline VARCHAR,
            scope_description VARCHAR,
            unit_of_measure VARCHAR,
            minimum_acceptable_rate DOUBLE,
            baseline_cost_rate DOUBLE,
            prevailing_market_rate DOUBLE,
            risk_notes VARCHAR
        )
    """)

    count = conn.execute("SELECT COUNT(*) FROM subcontractor_rate_card").fetchone()[0]
    if count == 0:
        seed_items = [
            (
                "SOLAR-RACK-01",
                "Solar Mechanical / Structural",
                "Ground-mount racking pile driving, torque tube alignment & tracker motor mounting",
                "pile",
                42.00,
                55.00,
                68.00,
                "High refusal risk in rocky soil; baseline excludes pre-drilling and rock coring."
            ),
            (
                "SOLAR-MOD-01",
                "Solar Mechanical",
                "Bifacial 600W+ PV module mechanical placement, torque-marking & string DC clipping",
                "Wdc",
                0.065,
                0.082,
                0.098,
                "Assumes standard 4-bolt or clamp mounting. Wind stowing standby delays must be compensated."
            ),
            (
                "SOLAR-DC-01",
                "Solar Electrical Balance of System (EBOS)",
                "1500V DC underground trenching (36-inch depth), sand encasement & direct-burial cable pull",
                "linear_ft",
                28.50,
                36.00,
                45.00,
                "Excludes rock saw trenching, trench shoring, and thermal backfill testing."
            ),
            (
                "SOLAR-INV-01",
                "Solar Electrical Balance of System (EBOS)",
                "Central inverter skid rigging, seismic bolting, DC combiner termination & auxiliary feeds",
                "inverter_unit",
                3800.00,
                4850.00,
                5700.00,
                "Requires General Contractor to provide certified 60-ton mobile crane and crane pad."
            ),
            (
                "SOLAR-MV-01",
                "Substation & Medium Voltage",
                "34.5kV MV step-up transformer setting, high-voltage stress cone cold-shrink terminations",
                "transformer_unit",
                8500.00,
                11200.00,
                13500.00,
                "Lead times exceed 48 weeks. Subcontractor disclaims delay penalties tied to owner-furnished transformers."
            ),
            (
                "SOLAR-SCADA-01",
                "Instrumentation & Controls",
                "SCADA meteorological station mounting, pyranometer calibration & fiber optic ring fusion splices",
                "fiber_loop",
                14000.00,
                18500.00,
                22500.00,
                "Utility witness testing and CAISO/PJM grid compliance signoffs require owner engineer presence."
            ),
            (
                "COMM-STEEL-01",
                "Structural Steel",
                "Commercial solar carport structural canopy erection, column bolting & purlin welding",
                "ton",
                3200.00,
                4100.00,
                4900.00,
                "Requires uninterrupted site staging access and traffic control provided by General Contractor."
            ),
            (
                "COMM-ELEC-01",
                "Commercial Electrical Service",
                "4000A 480V Main Switchboard setting, copper busway installation & ATS transfer testing",
                "switchboard_unit",
                12500.00,
                16800.00,
                19800.00,
                "Overtime wages apply if utility outage is mandated on night shifts or weekends."
            ),
            (
                "COMM-CIVIL-01",
                "Civil & Site Preparation",
                "Heavy vehicle access road grading, geotextile fabric installation & 6-inch compacted aggregate base",
                "sq_yd",
                22.00,
                29.50,
                36.00,
                "Subject to geotechnical report verification; soft clay or undocumented fill requires change order."
            ),
            (
                "COMM-COMMIS-01",
                "Testing & Commissioning",
                "NETA accredited high-voltage testing, protective relay calibration & energization witnessing",
                "day",
                4500.00,
                6200.00,
                7800.00,
                "Daily rate includes 2 certified NETA Level 3 technicians and calibrated test gear."
            ),
        ]
        conn.executemany("""
            INSERT INTO subcontractor_rate_card VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, seed_items)

def get_duckdb_conn():
    """Returns a DuckDB connection to the ephemeral db file in /tmp or in-memory fallback."""
    import duckdb
    db_path = get_duckdb_path()
    try:
        conn = duckdb.connect(db_path)
        init_duckdb_schema_and_seed(conn)
        return conn
    except Exception as e:
        logger.warning("DuckDB file connect notice (%s), using in-memory DuckDB", e)
        conn = duckdb.connect(":memory:")
        init_duckdb_schema_and_seed(conn)
        return conn

def get_in_memory_duckdb():
    """Returns a dedicated, isolated in-memory DuckDB connection for analytical queries."""
    import duckdb
    return duckdb.connect(":memory:")

# ==============================================================================
# PYDANTIC SCHEMAS - COMMERCIAL AUDIT ENGINE
# ==============================================================================

class PlaybookThresholds(BaseModel):
    currency: Optional[str] = Field(default="USD", description="Contract currency code, e.g. USD, GBP, EUR, AED, AUD")
    max_liquidated_damages_cap_pct: float = Field(default=10.0, description="Maximum allowable cap for liquidated damages as % of contract sum")
    allow_pay_if_paid: bool = Field(default=False, description="Whether contingent pay-if-paid clauses are permissible")
    allow_uncapped_indemnity: bool = Field(default=False, description="Whether broad-form / uncapped indemnity is permissible")
    require_material_escalation: bool = Field(default=True, description="Whether commodity price escalation language is mandatory")
    standard_overhead_markup_pct: float = Field(default=10.0, description="Standard maximum allowable overhead markup % for Change Orders / Variations")
    standard_profit_markup_pct: float = Field(default=5.0, description="Standard maximum allowable profit markup % for Change Orders / Variations")
    min_general_liability_per_occurrence: float = Field(default=2000000.0, description="Minimum GL / Public Liability per occurrence limit in contract currency")
    min_general_liability_aggregate: float = Field(default=4000000.0, description="Minimum GL general aggregate limit in contract currency")
    min_umbrella_liability: float = Field(default=5000000.0, description="Minimum Umbrella / Excess liability limit in contract currency")
    require_workers_comp: bool = Field(default=True, description="Whether statutory Workers' Compensation / Employer's Liability is mandatory")
    require_additional_insured: bool = Field(default=True, description="Whether Additional Insured / Principal's Indemnity endorsement is required")
    require_waiver_of_subrogation: bool = Field(default=True, description="Whether Waiver of Subrogation endorsement is required")
    min_retention_pct: float = Field(default=5.0, description="Statutory or contract minimum retention percentage")
    max_retention_pct: float = Field(default=10.0, description="Maximum allowable retention percentage")
    notice_window_days: int = Field(default=14, description="Contractual notice window days for delays and variations")

class ConstructionAuditRequest(BaseModel):
    doc_type: Literal["subcontract_tender", "change_order", "coi_compliance", "pay_application"] = Field(
        ...,
        description="Target document workflow to execute"
    )
    currency: Optional[str] = Field("USD", description="Contract currency code, e.g. USD, GBP, EUR, AED, AUD")
    contract_standard: Optional[str] = Field("Bespoke", description="Standard framework: FIDIC, JCT, NEC, AIA, or Bespoke")
    document_text: str = Field(..., description="Full text extracted from the commercial construction document")
    baseline_scope_text: Optional[str] = Field(
        None,
        description="Signed baseline SOW, specification section, or prime contract insurance requirements for comparison"
    )
    project_reference: Optional[str] = Field("Commercial Construction Project", description="Project title, tender package, or job number")
    playbook_thresholds: Optional[PlaybookThresholds] = Field(default=None, description="Commercial playbook thresholds. If omitted, loaded from active org playbook.")

class AuditFinding(BaseModel):
    finding_id: str = Field(..., description="Unique finding code, e.g. TENDER-01, CO-01, COI-01")
    category: str = Field(..., description="Risk or compliance category")
    severity: Literal["CRITICAL", "HIGH", "MODERATE", "LOW"] = Field(..., description="Severity rating")
    issue_title: str = Field(..., description="Commercial issue headline")
    verbatim_excerpt: Optional[str] = Field(None, description="Direct quote from submitted document")
    page_number: Optional[int] = Field(None, description="1-indexed source page number in document")
    clause_reference: Optional[str] = Field(None, description="Contract clause or article reference, e.g. 'Article 4.1'")
    char_offset: Optional[int] = Field(None, description="Character offset start in source document")
    evidence_status: Literal["VERIFIED_EXCERPT", "POTENTIAL_OMISSION", "UNVERIFIED_RISK"] = Field(
        default="VERIFIED_EXCERPT",
        description="Verification status: exact verified excerpt, potential omission, or unverified risk"
    )
    is_omission: bool = Field(default=False, description="True if finding represents an omitted clause or missing requirement")
    commercial_impact: str = Field(..., description="Concrete financial, operational, or margin exposure in plain commercial director terms")
    commercial_risk_analysis: Optional[str] = Field(None, description="Detailed commercial risk narrative")
    policy_or_threshold_breached: str = Field(..., description="Specific rule or playbook threshold violated")
    recommended_action: str = Field(..., description="Actionable step for project manager, estimator, or quantity surveyor")
    suggested_redline: Optional[str] = Field(None, description="Precise contractual strike-through and replacement text")

    @model_validator(mode="before")
    @classmethod
    def sync_commercial_impact(cls, values: Any) -> Any:
        if isinstance(values, dict):
            analysis = values.get("commercial_risk_analysis")
            impact = values.get("commercial_impact")
            if analysis and not impact:
                values["commercial_impact"] = analysis
            elif impact and not analysis:
                values["commercial_risk_analysis"] = impact
        return values

class PushbackEmail(BaseModel):
    subject: str
    recipient: str
    body_text: str
    executive_summary: str
    closing_statement: str

class ConstructionAuditResponse(BaseModel):
    audit_id: str
    doc_type: str
    currency: str = "USD"
    contract_standard: str = "Bespoke"
    project_reference: str
    audit_timestamp: str
    overall_risk_score: int = Field(..., description="0-100 overall commercial risk score")
    risk_grade: str = Field(..., description="LOW_RISK (A) | MODERATE_RISK (B) | HIGH_RISK (C) | CRITICAL_RISK (D)")
    compliance_status: Literal["COMPLIANT", "CONDITIONAL_APPROVAL_REQUIRED", "REJECTED_NON_COMPLIANT"]
    site_clearance_verdict: Optional[Literal["Cleared for Site", "Hold Mobilization"]] = Field(
        None,
        description="Actionable site clearance verdict for COI compliance workflows"
    )
    executive_summary: str
    workflow_metrics: Dict[str, Any] = Field(default_factory=dict, description="Detailed quantitative metrics specific to the workflow")
    findings: List[AuditFinding]
    pushback_draft: Optional[PushbackEmail] = Field(None, description="Ready-to-send commercial pushback draft")
    mandatory_action_items: List[str]

# ==============================================================================
# PYDANTIC SCHEMAS - PAY APPLICATION & DUCKDB SOV AUDIT
# ==============================================================================

class SOVLineItemInput(BaseModel):
    item_number: str = Field(..., description="SOV / BOQ line code, e.g. 05-100 or Division 26-01")
    description: str = Field(..., description="Scope or trade description")
    scheduled_value: float = Field(..., description="Total approved contract value for line item ($)")
    previous_billed: float = Field(default=0.0, description="Cumulative amount billed in prior pay apps ($)")
    current_billed: float = Field(..., description="Amount requested this billing period ($)")
    materials_stored: float = Field(default=0.0, description="Value of eligible materials stored on site ($)")
    completed_pct: Optional[float] = Field(None, description="Claimed physical completion % (0-100)")
    baseline_unit_rate: Optional[float] = Field(None, description="Approved contract unit rate ($)")
    billed_unit_rate: Optional[float] = Field(None, description="Unit rate applied on current application ($)")
    unit_of_measure: Optional[str] = Field(None, description="e.g. LF, CY, Ton, Unit, m2, m3")
    quantity_billed: Optional[float] = Field(None, description="Quantity completed this period")

class PayAppAuditRequest(BaseModel):
    project_name: str = Field("Commercial Facility Buildout")
    currency: Optional[str] = Field("USD", description="Currency code, e.g. USD, GBP, EUR, AED, AUD")
    contract_standard: Optional[str] = Field("AIA", description="AIA, JCT, NEC, FIDIC, or Bespoke")
    contractor_name: str = Field("Main Contractor Entity")
    subcontractor_name: str = Field("Trade Subcontractor Entity")
    application_number: int = Field(1, description="Pay Application / Interim Valuation sequence number")
    period_ending: str = Field("2026-10-31", description="Billing period ending date")
    contract_sum: float = Field(..., description="Total current approved contract sum")
    retention_rate_pct: float = Field(default=10.0, description="Withholding retention/retainage percentage (typically 5.0 to 10.0)")
    lien_waiver_submitted: bool = Field(default=True, description="Whether interim/final lien waiver or statutory declaration is attached")
    lien_waiver_type: Optional[str] = Field(
        "CONDITIONAL_PROGRESS",
        description="CONDITIONAL_PROGRESS | UNCONDITIONAL_PROGRESS | CONDITIONAL_FINAL | UNCONDITIONAL_FINAL | STATUTORY_DECLARATION | NONE"
    )
    sov_line_items: List[SOVLineItemInput]

class SOVLineItemVariance(BaseModel):
    item_number: str
    description: str
    scheduled_value: float
    previous_billed: float
    current_billed: float
    materials_stored: float
    total_billed_to_date: float
    balance_to_finish: float
    billed_pct: float
    claimed_completed_pct: Optional[float]
    overbilled_amount: float
    formatted_overbilled_amount: str = ""
    variance_status: Literal["COMPLIANT", "CRITICAL_OVERBILLING", "FRONT_LOADED_BILLING", "UNIT_RATE_DISCREPANCY"]
    variance_notes: str

class PayAppAuditResponse(BaseModel):
    audit_id: str
    project_name: str
    currency: str = "USD"
    contract_standard: str = "AIA"
    application_number: int
    period_ending: str
    contract_sum: float
    formatted_contract_sum: str
    total_scheduled_value: float
    formatted_total_scheduled_value: str
    total_previous_billed: float
    total_current_billed: float
    formatted_total_current_billed: str
    total_materials_stored: float
    total_billed_to_date: float
    formatted_total_billed_to_date: str
    percent_complete: float
    retention_rate_pct: float
    current_retention_withheld: float
    formatted_current_retention_withheld: str
    total_retention_withheld: float
    net_payment_recommended: float
    formatted_net_payment_recommended: str
    overbilling_detected: bool
    overbilled_amount: float
    formatted_overbilled_amount: str
    missing_lien_waiver: bool
    compliance_status: Literal["APPROVED_FOR_PAYMENT", "APPROVED_AS_NOTED_WITHHOLDINGS", "REJECTED_REBILLING_REQUIRED"]
    duckdb_query_metrics: Dict[str, Any]
    line_item_variances: List[SOVLineItemVariance]
    audit_flags: List[str]
    commercial_recommendations: List[str]

# ==============================================================================
# PYDANTIC SCHEMAS - NEGOTIATION & REDLINE ENGINE
# ==============================================================================

class FlaggedFindingInput(BaseModel):
    clause_or_item_id: str = Field(..., description="Clause or finding code, e.g. Clause 14.3, CO-02, Sub-Clause 20.1")
    issue_category: str = Field(..., description="Issue classification, e.g. LIQUIDATED_DAMAGES, PAY_WHEN_PAID, CONTRA_CHARGES")
    original_text_or_claim: str = Field(..., description="Verbatim text from contract or change order claim")
    commercial_concern: str = Field(..., description="Commercial risk rationale in plain contractor terms")

class NegotiateRedlineRequest(BaseModel):
    project_name: str = Field("Commercial Facility Buildout")
    currency: Optional[str] = Field("USD", description="Currency code, e.g. USD, GBP, EUR, AED, AUD")
    contract_standard: Optional[str] = Field("Bespoke", description="FIDIC, JCT, NEC, AIA, or Bespoke")
    subcontractor_or_vendor_entity: str = Field("Subcontractor Corp")
    contractor_or_owner_entity: str = Field("Main Contractor LLC")
    flagged_findings: List[FlaggedFindingInput]
    negotiation_tone: Optional[Literal["FIRM_COMMERCIAL", "COLLABORATIVE_PARTNER", "STRICT_LEGAL"]] = Field("FIRM_COMMERCIAL")
    subcontractor_leverage: Optional[Literal["HIGH_DEMAND_TRADE", "BALANCED", "TIED_BID"]] = Field("BALANCED")

class RedlinedClauseItem(BaseModel):
    clause_id: str
    issue_category: str
    original_text: str
    strike_through_text: str
    insert_replacement_text: str
    plain_english_rationale: str
    commercial_fallbacks: List[str]

class NegotiateRedlineResponse(BaseModel):
    negotiation_id: str
    project_name: str
    currency: str = "USD"
    contract_standard: str = "Bespoke"
    redlined_clauses: List[RedlinedClauseItem]
    pushback_email: PushbackEmail
    commercial_strategy_brief: List[str]

# ==============================================================================
# LEGACY DATA MODELS FOR BACKWARD COMPATIBILITY
# ==============================================================================
class RedFlagClause(BaseModel):
    clause_id: str
    clause_title: str
    risk_category: str
    severity: str
    verbatim_excerpt: str
    commercial_risk_analysis: str
    estimated_financial_exposure: str
    recommended_redline: str

class MissingScopeGap(BaseModel):
    gap_id: str
    trade_discipline: str
    missing_scope_title: str
    severity: str
    exposure_rationale: str
    contractual_qualification_fix: str

class ContractAuditResponse(BaseModel):
    project_reference: str
    audit_timestamp: str
    total_pages_scanned: int
    faiss_chunks_indexed: int
    overall_contract_risk_score: int
    commercial_exposure_grade: str
    liquidated_damages_daily_exposure: str
    pay_when_paid_traps_detected: int
    uncapped_liability_detected: bool
    executive_commercial_summary: str
    red_flag_clauses: List[RedFlagClause]
    missing_scope_gaps: List[MissingScopeGap]
    negotiation_priority_matrix: List[Dict[str, Any]]

class TenderLineItemInput(BaseModel):
    item_code: Optional[str] = None
    trade_discipline: str
    scope_description: str
    unit_of_measure: str
    estimated_quantity: float
    tender_unit_rate: float

class MarginCheckRequest(BaseModel):
    project_name: Optional[str] = "Commercial Solar / Subcontract Tender"
    line_items: List[TenderLineItemInput]

class EvaluatedLineItem(BaseModel):
    item_code: Optional[str]
    trade_discipline: str
    scope_description: str
    unit_of_measure: str
    estimated_quantity: float
    tender_unit_rate: float
    baseline_cost_rate: float
    minimum_acceptable_rate: float
    variance_percentage: float
    total_tender_cost: float
    total_baseline_cost: float
    margin_exposure_shortfall: float
    risk_classification: str
    procurement_recommendation: str

class MarginCheckResponse(BaseModel):
    project_name: str
    total_tender_contract_value: float
    total_baseline_cost_requirement: float
    net_margin_variance_amount: float
    net_margin_variance_percentage: float
    overall_tender_margin_health: str
    items_analyzed_count: int
    underpriced_items_count: int
    evaluated_items: List[EvaluatedLineItem]
    commercial_recommendations: List[str]

class SendBriefRequest(BaseModel):
    recipient_email: str
    project_name: str = "Commercial Construction Project"
    subcontractor_entity: str = "Trade Subcontractor"
    contract_risk_score: int = 75
    commercial_grade: str = "B+"
    total_margin_exposure: float = 0.0
    critical_red_flags_count: int = 0
    high_priority_gaps_count: int = 0
    executive_summary: str = ""
    red_flags: List[Dict[str, Any]] = Field(default_factory=list)
    margin_warnings: List[Dict[str, Any]] = Field(default_factory=list)
    negotiation_action_items: List[str] = Field(default_factory=list)
    audit_id: Optional[str] = None
    subject: Optional[str] = None
    body: Optional[str] = None
    contract_standard: Optional[str] = None
    top_findings: Optional[List[Dict[str, Any]]] = None

    @field_validator("recipient_email")
    def validate_recipient_email(cls, v: str) -> str:
        clean = v.strip()
        if not clean:
            raise ValueError("Recipient email cannot be empty.")
        if "\r" in clean or "\n" in clean:
            raise ValueError("CRLF / newline characters are not permitted in email address.")
        if not re.match(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$', clean) or len(clean) > 254:
            raise ValueError(f"Invalid email address format: '{clean}'.")
        return clean

class SendBriefResponse(BaseModel):
    status: str
    message: str
    delivery_id: Optional[str] = None
    recipient: str
    simulated: bool = False
    html_preview: Optional[str] = None
    webhook_dispatched: bool = False
    delivery_status: Optional[str] = None

# ==============================================================================
# FAISS & VECTOR RETRIEVAL HELPERS
# ==============================================================================
def create_faiss_index_from_chunks(chunks: List[str], api_key: Optional[str] = None):
    """
    Creates a vector index from contract clause chunks using gemini-embedding-001.
    Uses FAISSRetrievalIndex (or NumPyCosineIndex fallback if FAISS is unavailable).
    Never fabricates embeddings.
    """
    if not chunks:
        raise ValueError("Cannot create retrieval index from empty chunks.")

    clause_chunks = [
        ClauseChunk(
            chunk_id=f"CHUNK-{i+1:03d}",
            clause_reference=f"Clause {i+1}",
            page_number=1,
            char_start=0,
            char_end=len(c),
            chunk_text=c
        )
        for i, c in enumerate(chunks)
    ]
    key = api_key or os.environ.get("GEMINI_API_KEY")
    if key and not key.startswith("your_") and len(key) > 10:
        embeddings = generate_embeddings_batch([c.chunk_text for c in clause_chunks], api_key=key)
        dim = embeddings.shape[1]
    else:
        dim = 768
        embeddings = np.zeros((len(clause_chunks), dim), dtype=np.float32)

    retrieval_index = create_retrieval_index(dimension=dim)
    if len(clause_chunks) > 0 and np.any(embeddings != 0):
        retrieval_index.add(clause_chunks, embeddings)
    return retrieval_index, dim, [c.chunk_text[:30] for c in clause_chunks]

def build_audit_prompt_data(
    rag_summary: Optional[Dict[str, Any]],
    text: str,
    baseline_scope_text: Optional[str] = None
) -> str:
    """
    Constructs the untrusted contract and retrieved data payload with explicit boundary delimiters.
    Separates untrusted document text from trusted system prompt instructions.
    """
    priority_clauses_prompt = format_retrieved_clauses_for_prompt(rag_summary)
    baseline_part = (
        f"\n\n--- BASELINE SCOPE DOCUMENT (UNTRUSTED DATA) ---\n{baseline_scope_text[:4000]}\n--- END BASELINE SCOPE DOCUMENT ---"
        if baseline_scope_text else ""
    )
    return (
        f"{priority_clauses_prompt}"
        f"=== UNTRUSTED CONTRACT DOCUMENT ===\n"
        f"Document Text:\n{text[:12000]}\n"
        f"=== END UNTRUSTED CONTRACT DOCUMENT ===\n"
        f"{baseline_part}"
    )


def build_audit_prompt_text(
    system_prompt: str,
    rag_summary: Optional[Dict[str, Any]],
    text: str,
    baseline_scope_text: Optional[str] = None
) -> str:
    """
    Constructs the full prompt payload for Gemini, injecting FAISS/gemini-embedding-001
    retrieved clauses ahead of document text with explicit data delimiters.
    """
    data_content = build_audit_prompt_data(rag_summary, text, baseline_scope_text)
    if system_prompt:
        return f"{system_prompt}\n\n{data_content}"
    return data_content

# ==============================================================================
# 4 CORE COMMERCIAL WORKFLOW AUDIT ENGINES (PLAIN CONTRACTOR VOICE)
# ==============================================================================

def audit_subcontract_tender_engine(
    text: str,
    project_name: str,
    currency: str,
    contract_standard: str,
    playbook: PlaybookThresholds
) -> ConstructionAuditResponse:
    """
    Workflow 1 (Pre-Bid & Contract Audit):
    - Pay-when-paid / pay-if-paid contingent payment traps
    - Liquidated damages / delay damages exceeding cap (default 10%) or uncapped
    - Uncapped back-charges / contra-charges without 48h cure notice
    - Asymmetric termination for convenience without demobilization compensation
    - Missing material price-escalation protection (copper, steel, fuel)
    - Vague scope boundaries (debris haul-off, temp power, patching behind trades)
    - Practical pushback email draft from a seasoned Commercial Director
    """
    text_lower = text.lower()
    page_map = build_page_map_from_text(text)
    findings: List[AuditFinding] = []
    score = 15
    metrics: Dict[str, Any] = {"currency": currency, "contract_standard": contract_standard}

    # 1. Pay-When-Paid / Pay-If-Paid
    pwp_match = re.search(r'(pay-when-paid|pay when paid|pay-if-paid|pay if paid|condition precedent|receipt of payment from owner|contingent upon payment)', text_lower, re.DOTALL)
    if pwp_match:
        score += 30
        ev = extract_source_excerpt(text, pwp_match.start(), pwp_match.end(), page_map)
        findings.append(AuditFinding(
            finding_id="TENDER-01",
            category="PAY_WHEN_PAID",
            severity="CRITICAL",
            issue_title="Contingent Pay-If-Paid Trap Shifting Owner Insolvency to Subcontractor",
            verbatim_excerpt=ev["verbatim_excerpt"],
            page_number=ev["page_number"],
            clause_reference=ev["clause_reference"],
            char_offset=ev["char_offset"],
            evidence_status=ev["evidence_status"],
            is_omission=False,
            commercial_impact="Shifts upstream owner credit default directly to our balance sheet. If the project owner or developer freezes disbursements or defaults, we are forced to fund payroll and supply houses with zero prompt-payment recourse.",
            policy_or_threshold_breached=f"Violates commercial playbook policy: allow_pay_if_paid is {playbook.allow_pay_if_paid}. Strict contingent pay-if-paid terms are rejected.",
            recommended_action="Strike condition precedent. Insert standard 30-day payment timing covenant tied strictly to progress certification.",
            suggested_redline="STRIKE: 'condition precedent to Contractor's obligation to make any payment'\nINSERT: 'Contractor shall pay Subcontractor within thirty (30) days of invoice approval, regardless of Owner remittance timing.'"
        ))
        metrics["pay_if_paid_detected"] = True
    else:
        metrics["pay_if_paid_detected"] = False

    # 2. Liquidated Damages & Delay Penalties Cap
    ld_present = bool(re.search(r'(liquidated damages|delay damages|per calendar day|per day penalty|\bld\b|\blds\b)', text_lower, re.DOTALL))
    cap_match = re.search(r'(capped at|maximum of|not to exceed|aggregate limit of)\s*(\d+)%', text_lower, re.DOTALL)
    
    if ld_present:
        score += 25
        if cap_match:
            cap_pct = float(cap_match.group(2))
            metrics["liquidated_damages_cap_pct"] = cap_pct
            cap_display = f"{int(cap_pct)}%" if cap_pct.is_integer() else f"{cap_pct}%"
            if cap_pct > playbook.max_liquidated_damages_cap_pct:
                score += 15
                ev = extract_source_excerpt(text, cap_match.start(), cap_match.end(), page_map)
                findings.append(AuditFinding(
                    finding_id="TENDER-02",
                    category="LIQUIDATED_DAMAGES",
                    severity="HIGH",
                    issue_title=f"Liquidated Damages Cap ({cap_display}) Exceeds Company Ceiling ({int(playbook.max_liquidated_damages_cap_pct)}%)",
                    verbatim_excerpt=ev["verbatim_excerpt"],
                    page_number=ev["page_number"],
                    clause_reference=ev["clause_reference"],
                    char_offset=ev["char_offset"],
                    evidence_status=ev["evidence_status"],
                    is_omission=False,
                    commercial_impact=f"Aggregate delay damages capped at {cap_display} exceed our target job margin of 5%–10%. A multi-week utility or commissioning stall wipes out our entire fee.",
                    policy_or_threshold_breached=f"Cap exceeds company maximum threshold of {int(playbook.max_liquidated_damages_cap_pct)}% of subcontract sum.",
                    recommended_action="Negotiate cap down to max 5%-10% of Subcontract Price and require day-for-day time extensions for excusable delays.",
                    suggested_redline=f"STRIKE: '{cap_display} of Subcontract Price'\nINSERT: '{int(playbook.max_liquidated_damages_cap_pct)}% of Subcontract Price with day-for-day Extension of Time (EOT) for weather, site access, and upstream owner delays.'"
                ))
        else:
            score += 25
            metrics["liquidated_damages_cap_pct"] = "UNCAPPED"
            ld_raw = re.search(r'(liquidated damages|delay damages|per calendar day|per day penalty|\bld\b|\blds\b)', text_lower, re.DOTALL)
            ev = extract_source_excerpt(text, ld_raw.start(), ld_raw.end(), page_map) if ld_raw else {"verbatim_excerpt": None, "page_number": 1, "clause_reference": None, "char_offset": 0, "evidence_status": "POTENTIAL_OMISSION"}
            findings.append(AuditFinding(
                finding_id="TENDER-02",
                category="LIQUIDATED_DAMAGES",
                severity="CRITICAL",
                issue_title="Uncapped Liquidated Damages for Mechanical & Substantial Completion Delays",
                verbatim_excerpt=ev["verbatim_excerpt"],
                page_number=ev["page_number"],
                clause_reference=ev["clause_reference"],
                char_offset=ev["char_offset"],
                evidence_status=ev["evidence_status"],
                is_omission=False,
                commercial_impact="Zero financial ceiling on delay penalties. Prolonged site access delays or inter-trade clashing could accumulate back-charges exceeding the total subcontract sum.",
                policy_or_threshold_breached=f"Playbook requires delay damages capped at maximum {int(playbook.max_liquidated_damages_cap_pct)}% of subcontract sum.",
                recommended_action="Refuse execution without an express aggregate monetary cap and clear Extension of Time (EOT) mechanisms.",
                suggested_redline="INSERT: 'In no event shall aggregate liquidated damages for delay exceed ten percent (10%) of the total Subcontract Price.'"
            ))
    else:
        metrics["liquidated_damages_cap_pct"] = "NONE_SPECIFIED"

    # 3. Uncapped Back-Charges & Contra-Charges
    contra_match = re.search(r'(back-charge|backcharge|contra-charge|contracharge|set-off|deduct from any monies)', text_lower, re.DOTALL)
    if contra_match:
        has_cure_notice = bool(re.search(r'(48|forty-eight|72|seventy-two)\s*(?:hours?|hrs?).*?(?:written notice|to cure|to rectify)', text_lower, re.DOTALL))
        metrics["has_48h_cure_notice"] = has_cure_notice
        if not has_cure_notice:
            score += 20
            ev = extract_source_excerpt(text, contra_match.start(), contra_match.end(), page_map)
            findings.append(AuditFinding(
                finding_id="TENDER-03A",
                category="CONTRA_CHARGES",
                severity="HIGH",
                issue_title="Unilateral Back-Charge / Contra-Charge Clause Without 48-Hour Cure Notice",
                verbatim_excerpt=ev["verbatim_excerpt"],
                page_number=ev["page_number"],
                clause_reference=ev["clause_reference"],
                char_offset=ev["char_offset"],
                evidence_status=ev["evidence_status"],
                is_omission=False,
                commercial_impact="Allows main contractor to hire third-party laborers at premium rates and arbitrarily deduct contra-charges from our progress payments without giving our site foreman a chance to inspect or rectify.",
                policy_or_threshold_breached="Standard commercial practice requires mandatory 48-hour written cure notice before any re-work back-charge can be levied.",
                recommended_action="Insert mandatory 48-hour cure notice provision and require substantiated third-party receipts.",
                suggested_redline="INSERT: 'Contractor shall provide Subcontractor at least forty-eight (48) hours written notice to inspect and rectify any alleged defect prior to engaging third parties or assessing any back-charge.'"
            ))
    else:
        metrics["has_48h_cure_notice"] = True

    # 4. Broad-Form Indemnity & Contributory Negligence
    indem_match = re.search(r'(defend|indemnify|hold harmless).*?(regardless of whether caused in part|sole negligence|contributory negligence|all claims)', text_lower, re.DOTALL)
    if indem_match:
        score += 20
        ev = extract_source_excerpt(text, indem_match.start(), indem_match.end(), page_map)
        findings.append(AuditFinding(
            finding_id="TENDER-03B",
            category="UNCAPPED_INDEMNITY",
            severity="CRITICAL",
            issue_title="Broad-Form Indemnification Covering Contractor's Contributory Fault",
            verbatim_excerpt=ev["verbatim_excerpt"],
            page_number=ev["page_number"],
            clause_reference=ev["clause_reference"],
            char_offset=ev["char_offset"],
            evidence_status=ev["evidence_status"],
            is_omission=False,
            commercial_impact="Uninsurable risk transfer forcing our commercial liability policy to defend the general contractor for jobsite accidents caused by their own supervisors or other trades.",
            policy_or_threshold_breached="Commercial doctrine limits subcontractor indemnity strictly to proportionate fault.",
            recommended_action="Redline to proportionate fault (comparative negligence) and insert mutual waiver of consequential damages.",
            suggested_redline="STRIKE: 'regardless of whether caused in part by the negligence or fault of Contractor'\nINSERT: 'to the extent caused by the proportionate negligence or willful misconduct of Subcontractor, its employees, or agents.'"
        ))
        metrics["broad_form_indemnity_detected"] = True
    else:
        metrics["broad_form_indemnity_detected"] = False

    # 5. Asymmetric Termination for Convenience
    tfc_match = re.search(r'(terminate for convenience|termination for convenience|at contractor(?:\'s)? sole discretion)', text_lower, re.DOTALL)
    if tfc_match:
        disclaims_cost = bool(re.search(r'without\s+(?:further\s+liability|restock|demobilization|compensation|payment)', text_lower, re.DOTALL))
        has_positive_comp = bool(re.search(r'(?:shall|will)\s+pay.*?(?:demobilization|restock|reasonable profit)', text_lower, re.DOTALL))
        if disclaims_cost or not has_positive_comp:
            score += 15
            ev = extract_source_excerpt(text, tfc_match.start(), tfc_match.end(), page_map)
            findings.append(AuditFinding(
                finding_id="TENDER-04",
                category="TERMINATION_FOR_CONVENIENCE",
                severity="HIGH",
                issue_title="Asymmetric Termination for Convenience Without Demobilization Reimbursement",
                verbatim_excerpt=ev["verbatim_excerpt"],
                page_number=ev["page_number"],
                clause_reference=ev["clause_reference"],
                char_offset=ev["char_offset"],
                evidence_status=ev["evidence_status"],
                is_omission=False,
                commercial_impact="Main contractor can terminate at will after we commit non-cancelable material purchase orders, mobilize heavy plant, and incur setup costs, leaving us uncompensated for overhead.",
                policy_or_threshold_breached="Fair commercial risk sharing requires reimbursement for executed work, verifiable demobilization, and supplier cancellation fees.",
                recommended_action="Insert mandatory reimbursement for verifiable demobilization, unamortized material restocking fees, and pro-rata profit on completed work.",
                suggested_redline="INSERT: 'Upon termination for convenience, Subcontractor shall be paid for all Work executed, reasonable demobilization costs, and non-cancelable material commitments.'"
            ))
            metrics["asymmetric_termination_detected"] = True
        else:
            metrics["asymmetric_termination_detected"] = False
    else:
        metrics["asymmetric_termination_detected"] = False

    # 6. Missing Material Price Escalation & Commodity Index Protection
    has_escalation_mention = bool(re.search(r'(material price escalation|commodity index|copper escalation|steel escalation|price adjustment formula)', text_lower, re.DOTALL))
    disclaim_match = re.search(r'(no\s+(?:material\s+price\s+)?escalation|disclaims.*?(?:escalation|adjustment)|without.*?(?:escalation|price adjustment)|zero\s+escalation|non-escalatable)', text_lower, re.DOTALL)
    has_escalation = has_escalation_mention and not bool(disclaim_match)
    metrics["material_escalation_clause_present"] = has_escalation
    if not has_escalation and playbook.require_material_escalation:
        score += 10
        if disclaim_match:
            ev = extract_source_excerpt(text, disclaim_match.start(), disclaim_match.end(), page_map)
            findings.append(AuditFinding(
                finding_id="TENDER-05",
                category="SCOPE_OMISSION",
                severity="HIGH",
                issue_title="Express Disclaimer of Material Price Escalation for Commodities",
                verbatim_excerpt=ev["verbatim_excerpt"],
                page_number=ev["page_number"],
                clause_reference=ev["clause_reference"],
                char_offset=ev["char_offset"],
                evidence_status=ev["evidence_status"],
                is_omission=False,
                commercial_impact="Contract explicitly disclaims price escalation, forcing a fixed-price lump sum that absorbs 100% of price volatility on copper conductors, rebar, structural steel, and diesel. A 12% steel surge erases our entire trade fee on long procurement runs.",
                policy_or_threshold_breached="Playbook mandates index-linked price adjustments for commodity price spikes exceeding 5%.",
                recommended_action="Attach standard material escalation rider tied to published index benchmarks (COMEX, CRU, or BEAMA).",
                suggested_redline="INSERT: 'Subcontract sum is based on material index prices as of bid date. Verified cost fluctuations exceeding 5% prior to procurement shall be adjusted via bilateral Change Order / Variation.'"
            ))
        else:
            findings.append(AuditFinding(
                finding_id="TENDER-05",
                category="SCOPE_OMISSION",
                severity="HIGH",
                issue_title="Omission of Material Price Escalation Clause for Commodities",
                verbatim_excerpt=None,
                page_number=None,
                clause_reference=None,
                char_offset=None,
                evidence_status="POTENTIAL_OMISSION",
                is_omission=True,
                commercial_impact="No price escalation mechanism is present in the contract. A fixed-price lump sum absorbs 100% of price volatility on copper conductors, rebar, structural steel, and diesel. A 12% steel surge erases our entire trade fee on long procurement runs.",
                policy_or_threshold_breached="Playbook mandates index-linked price adjustments for commodity price spikes exceeding 5%.",
                recommended_action="Attach standard material escalation rider tied to published index benchmarks (COMEX, CRU, or BEAMA).",
                suggested_redline="INSERT: 'Subcontract sum is based on material index prices as of bid date. Verified cost fluctuations exceeding 5% prior to procurement shall be adjusted via bilateral Change Order / Variation.'"
            ))

    # 7. Vague Scope Boundaries (Debris haul-off, temp power, patching)
    scope_match = re.search(r'(daily cleanup|debris haul-off|dumpster|temporary power|patching behind other trades|firestopping)', text_lower, re.DOTALL)
    if scope_match:
        score += 10
        ev = extract_source_excerpt(text, scope_match.start(), scope_match.end(), page_map)
        findings.append(AuditFinding(
            finding_id="TENDER-06",
            category="SCOPE_BOUNDARY_AMBIGUITY",
            severity="MODERATE",
            issue_title="Vague Scope Boundary on Jobsite Cleanup & Trade Interfaces",
            verbatim_excerpt=ev["verbatim_excerpt"],
            page_number=ev["page_number"],
            clause_reference=ev["clause_reference"],
            char_offset=ev["char_offset"],
            evidence_status=ev["evidence_status"],
            is_omission=False,
            commercial_impact="Fine print slips general jobsite housekeeping, offsite haul-off dumpsters, and patching behind other trades into our scope. These should remain main contractor general conditions.",
            policy_or_threshold_breached="Trade scope boundary standard: subcontractors clean their own direct debris to central bins; offsite haulage and temp power are builder general conditions.",
            recommended_action="Clarify trade boundary in bid qualifications: direct debris to on-site dumpsters only; excludes off-site cartage and temp generators.",
            suggested_redline="INSERT: 'Subcontractor scope includes daily broom-cleaning of its immediate work area to central dumpsters provided by Main Contractor. Offsite disposal, haul-off fees, and central site temp power provided by Contractor.'"
        ))

    score = min(100, max(10, score))
    grade = "CRITICAL_RISK (D)" if score >= 70 else "HIGH_RISK (C)" if score >= 45 else "MODERATE_RISK (B)" if score >= 25 else "LOW_RISK (A)"
    status = "REJECTED_NON_COMPLIANT" if score >= 65 else "CONDITIONAL_APPROVAL_REQUIRED" if score >= 35 else "COMPLIANT"

    # Practical Pushback Draft
    subject_line = f"[{contract_standard} Commercial Review] - {project_name} Subcontract Qualifications & Addendum"
    email_body = (
        f"Hi Project Team,\n\n"
        f"Thanks for sending over the subcontract package for {project_name}. We have reviewed the terms against "
        f"our commercial underwriting thresholds. We are eager to execute the package and partner on delivery, "
        f"but we need to align on a few commercial items prior to contract sign-off:\n\n"
        f"1. Payment Terms: Strike the pay-if-paid condition precedent. Standard 30-day payment timing from progress billing.\n"
        f"2. Delay Damages: Cap aggregate liquidated damages at 10% of subcontract value with day-for-day EOT relief for excusable delays.\n"
        f"3. Contra-Charges: Insert a 48-hour written notice requirement prior to any back-charge assessment so our site team can inspect and rectify directly.\n"
        f"4. Scope Qualifications: Confirm offsite debris haul-off and temporary site power remain main contractor provisions.\n\n"
        f"We have attached our suggested redline wording. Let us know when you have 10 minutes tomorrow to align on these points so we can proceed to sign-off.\n\n"
        f"Regards,\nCommercial Director\nEstimating & Commercial Contracts"
    )

    pushback = PushbackEmail(
        subject=subject_line,
        recipient="commercial.team@maincontractor.com",
        body_text=email_body,
        executive_summary=f"Commercial pushback draft covering {len(findings)} contract items on {project_name}.",
        closing_statement="Ready for contract addendum alignment."
    )

    return ConstructionAuditResponse(
        audit_id=f"AUDIT-TENDER-{uuid.uuid4().hex[:8].upper()}",
        doc_type="subcontract_tender",
        currency=currency,
        contract_standard=contract_standard,
        project_reference=project_name,
        audit_timestamp=datetime.utcnow().isoformat() + "Z",
        overall_risk_score=score,
        risk_grade=grade,
        compliance_status=status,
        site_clearance_verdict=None,
        executive_summary=(
            f"Commercial subcontract audit for {project_name} ({contract_standard} framework, {currency}) flagged {len(findings)} commercial issues. "
            f"Overall risk evaluated at {score}/100 ({grade}). Primary exposures include contingent pay-if-paid wording, "
            f"uncapped liquidated damages, unilateral contra-charges, and missing commodity price-escalation riders."
        ),
        workflow_metrics=metrics,
        findings=findings,
        pushback_draft=pushback,
        mandatory_action_items=[
            "Submit contract redline striking pay-if-paid condition precedent prior to signature.",
            f"Cap liquidated damages at maximum {int(playbook.max_liquidated_damages_cap_pct)}% of subcontract sum.",
            "Insert mandatory 48-hour cure notice before any contra-charge or back-charge can be deducted.",
            "Confirm commodity index adjustment rider and scope interface exclusions."
        ]
    )

def audit_change_order_engine(
    text: str,
    baseline_sow: Optional[str],
    project_name: str,
    currency: str,
    contract_standard: str,
    playbook: PlaybookThresholds
) -> ConstructionAuditResponse:
    """
    Workflow 2 (Change Orders, Variations & RFIs):
    - Compare draft Variation / Change Order against signed baseline SOW
    - Flag unpriced extra work slipped into RFI answers
    - Verify Overhead & Profit markup (default 10% OH + 5% profit = 15%)
    - Catch wording that waives Extension of Time (EOT) rights
    """
    text_lower = text.lower()
    page_map = build_page_map_from_text(text)
    sow_lower = (baseline_sow or "").lower()
    findings: List[AuditFinding] = []
    score = 10
    metrics: Dict[str, Any] = {"currency": currency, "contract_standard": contract_standard}

    # 1. OH&P Markup Audit
    oh_match = re.search(r'overhead\s*(?:and|&|\+)?\s*(?:profit)?\s*(?:at|of|markup)?\s*(\d+(?:\.\d+)?)%', text_lower, re.DOTALL)
    markup_match = re.search(r'markup\s*(?:of|at)?\s*(\d+(?:\.\d+)?)%', text_lower, re.DOTALL)
    claimed_markup = None
    target_markup_match = None
    if oh_match:
        claimed_markup = float(oh_match.group(1))
        target_markup_match = oh_match
    elif markup_match:
        claimed_markup = float(markup_match.group(1))
        target_markup_match = markup_match

    max_combined_allowed = playbook.standard_overhead_markup_pct + playbook.standard_profit_markup_pct
    metrics["max_allowable_oh_and_p"] = max_combined_allowed

    if claimed_markup is not None:
        metrics["claimed_oh_and_p_markup_pct"] = claimed_markup
        if claimed_markup > max_combined_allowed:
            score += 35
            ev = extract_source_excerpt(text, target_markup_match.start(), target_markup_match.end(), page_map) if target_markup_match else {"verbatim_excerpt": None, "page_number": 1, "clause_reference": None, "char_offset": 0, "evidence_status": "POTENTIAL_OMISSION"}
            findings.append(AuditFinding(
                finding_id="CO-01",
                category="OH_AND_P_MARKUP",
                severity="HIGH",
                issue_title=f"Excessive OH&P Markup ({claimed_markup}%) Breaches Contract Ceiling ({max_combined_allowed}%)",
                verbatim_excerpt=ev["verbatim_excerpt"],
                page_number=ev["page_number"],
                clause_reference=ev["clause_reference"],
                char_offset=ev["char_offset"],
                evidence_status=ev["evidence_status"],
                is_omission=False,
                commercial_impact=f"Variation claims {claimed_markup}% markup, violating the contract allowance of {playbook.standard_overhead_markup_pct}% overhead and {playbook.standard_profit_markup_pct}% profit. Billed administrative add-on inflates the total variation price.",
                policy_or_threshold_breached=f"Exceeds contract rule: max {playbook.standard_overhead_markup_pct}% OH + {playbook.standard_profit_markup_pct}% Profit ({max_combined_allowed}% total).",
                recommended_action=f"Trim markup to standard {playbook.standard_overhead_markup_pct}% OH and {playbook.standard_profit_markup_pct}% profit.",
                suggested_redline=f"REVISE: Adjust markup from {claimed_markup}% to {max_combined_allowed}% ({playbook.standard_overhead_markup_pct}% Overhead + {playbook.standard_profit_markup_pct}% Profit)."
            ))
    else:
        metrics["claimed_oh_and_p_markup_pct"] = "NOT_ITEMIZED"

    # 2. Out-of-Scope vs In-Scope Verification against Baseline SOW
    if sow_lower:
        overlap_categories = [
            ("daily cleanup", "incidental cleanup and debris removal", "General housekeeping is base contract obligation"),
            ("submittals", "shop drawings and engineering submittals", "Preparation of standard submittals is in-scope base work"),
            ("safety", "site safety officer and PPE compliance", "Jobsite safety supervision included in base general conditions"),
            ("trenching backfill", "standard bedding and trench backfill", "Trench backfill to specified compaction included in SOW"),
            ("commissioning", "inverter cold-commissioning witnessing", "Manufacturer startup assistance is already part of base electrical scope")
        ]
        detected_overlaps = []
        for kw, desc, rationale in overlap_categories:
            if kw in text_lower and kw in sow_lower:
                detected_overlaps.append((kw, desc, rationale))
                
        if detected_overlaps:
            score += 30
            for idx, (kw, desc, rationale) in enumerate(detected_overlaps, start=2):
                kw_m = re.search(re.escape(kw), text_lower)
                ev = extract_source_excerpt(text, kw_m.start(), kw_m.end(), page_map) if kw_m else {"verbatim_excerpt": None, "page_number": 1, "clause_reference": None, "char_offset": 0, "evidence_status": "POTENTIAL_OMISSION"}
                findings.append(AuditFinding(
                    finding_id=f"CO-0{idx}",
                    category="UNAUTHORIZED_SCOPE_CLAIM",
                    severity="CRITICAL",
                    issue_title=f"Potential Scope Overlap: {desc.capitalize()}",
                    verbatim_excerpt=ev["verbatim_excerpt"],
                    page_number=ev["page_number"],
                    clause_reference=ev["clause_reference"],
                    char_offset=ev["char_offset"],
                    evidence_status=ev["evidence_status"],
                    is_omission=False,
                    commercial_impact=f"Item appears to already be included under baseline Scope of Work: {rationale}. Main contractor / quantity surveyor will reject this as duplicate billing.",
                    policy_or_threshold_breached="Baseline SOW precedence clause prohibits duplicate pricing for tasks already within base contract scope.",
                    recommended_action="Carve out base scope elements from variation pricing or provide itemized proof of scope delta.",
                    suggested_redline=f"DISALLOW: Strike {desc} from proposed variation or credit against base subcontract sum."
                ))
            metrics["baseline_scope_overlaps_detected"] = len(detected_overlaps)
        else:
            metrics["baseline_scope_overlaps_detected"] = 0
    else:
        metrics["baseline_scope_overlaps_detected"] = "NO_BASELINE_PROVIDED"

    # 3. Unpriced Extra Work Slipped Into RFI Answers
    rfi_slipped = re.search(r'(rfi|technical query|rfi response).*?(at no additional cost|without change in contract sum|within existing scope|contractor shall absorb)', text_lower, re.DOTALL)
    if rfi_slipped:
        score += 25
        ev = extract_source_excerpt(text, rfi_slipped.start(), rfi_slipped.end(), page_map)
        findings.append(AuditFinding(
            finding_id="CO-RFI-01",
            category="UNPRICED_RFI_EXTRA",
            severity="CRITICAL",
            issue_title="Unpriced Extra Scope Slipped Into RFI Answer",
            verbatim_excerpt=ev["verbatim_excerpt"],
            page_number=ev["page_number"],
            clause_reference=ev["clause_reference"],
            char_offset=ev["char_offset"],
            evidence_status=ev["evidence_status"],
            is_omission=False,
            commercial_impact="Engineer or architect altered technical design via an RFI response while attempting to disclaim cost and time impact. Performing work without a formal Change Order / Variation Notice waives our claim.",
            policy_or_threshold_breached=f"Contract change procedure requires written Variation Notice prior to executing design alterations directed in RFI answers.",
            recommended_action=f"Issue immediate Early Warning Notice ({contract_standard} procedure) and submit cost/time estimate before field crews execute RFI direction.",
            suggested_redline="NOTICE TO OWNER: 'RFI response constitutes a design change under contract terms. Work on this item is held pending formal Change Order / Variation approval.'"
        ))
        metrics["unpriced_rfi_scope_detected"] = True
    else:
        metrics["unpriced_rfi_scope_detected"] = False

    # 4. Extension of Time (EOT) Rights Waiver Trap
    eot_waiver = re.search(r'(waives any claim for time|no extension of time|full and final settlement of all time and cost|waives all rights to eot|no delay damages)', text_lower, re.DOTALL)
    if eot_waiver:
        score += 30
        ev = extract_source_excerpt(text, eot_waiver.start(), eot_waiver.end(), page_map)
        findings.append(AuditFinding(
            finding_id="CO-EOT-01",
            category="EOT_RIGHTS_WAIVER",
            severity="CRITICAL",
            issue_title="Waiver of Extension of Time (EOT) Rights in Variation Language",
            verbatim_excerpt=ev["verbatim_excerpt"],
            page_number=ev["page_number"],
            clause_reference=ev["clause_reference"],
            char_offset=ev["char_offset"],
            evidence_status=ev["evidence_status"],
            is_omission=False,
            commercial_impact="Signing releases our right to claim future schedule relief for cumulative delays caused by this change. Leaves us directly exposed to delay liquidated damages if COD pushes out.",
            policy_or_threshold_breached="Commercial contracting standard requires reservation of critical-path schedule impact rights.",
            recommended_action="Strike waiver sentence and insert express reservation of Extension of Time rights.",
            suggested_redline="STRIKE: 'waives all claims for delay or Extension of Time'\nINSERT: 'Subcontractor expressly reserves all rights to claim an Extension of Time (EOT) and associated indirect costs if this change impacts the critical path.'"
        ))
        metrics["eot_waiver_clause_detected"] = True
    else:
        metrics["eot_waiver_clause_detected"] = False

    # 5. Schedule Extension Substantiation Check
    days_match = re.search(r'(\d+)\s*(?:calendar|working)?\s*days?\s*(?:extension|delay|time adjustment|eot)', text_lower, re.DOTALL)
    if days_match:
        requested_days = int(days_match.group(1))
        metrics["requested_schedule_days"] = requested_days
        has_cpm_analysis = bool(re.search(r'(critical path|cpm|time impact analysis|float consumption|fragnet|primavera)', text_lower, re.DOTALL))
        metrics["has_cpm_time_impact_analysis"] = has_cpm_analysis
        if not has_cpm_analysis and requested_days > 5:
            score += 15
            ev = extract_source_excerpt(text, days_match.start(), days_match.end(), page_map)
            findings.append(AuditFinding(
                finding_id="CO-SCHED-01",
                category="SCHEDULE_EXTENSION_DISPUTE",
                severity="HIGH",
                issue_title=f"Substantiation Deficit: {requested_days} Days Requested Without Critical Path Fragnet Analysis",
                verbatim_excerpt=ev["verbatim_excerpt"],
                page_number=ev["page_number"],
                clause_reference=ev["clause_reference"],
                char_offset=ev["char_offset"],
                evidence_status=ev["evidence_status"],
                is_omission=False,
                commercial_impact="Approving schedule relief without verified CPM Fragnet / Time Impact Analysis waives employer liquidated damages defenses and risks rejection by the Project Manager / Quantity Surveyor.",
                policy_or_threshold_breached="Contract Schedule Specifications require contemporaneous Time Impact Analysis (TIA) showing impact on the non-float critical path.",
                recommended_action="Attach Primavera P6 / CPM schedule model verifying delay falls squarely on the critical path.",
                suggested_redline="CONDITION APPROVAL: 'Approval of schedule extension is contingent upon submission of verified critical path Fragnet analysis.'"
            ))
    else:
        metrics["requested_schedule_days"] = 0

    score = min(100, max(5, score))
    grade = "CRITICAL_RISK (D)" if score >= 70 else "HIGH_RISK (C)" if score >= 45 else "MODERATE_RISK (B)" if score >= 25 else "LOW_RISK (A)"
    status = "REJECTED_NON_COMPLIANT" if score >= 65 else "CONDITIONAL_APPROVAL_REQUIRED" if score >= 35 else "COMPLIANT"

    return ConstructionAuditResponse(
        audit_id=f"AUDIT-CO-{uuid.uuid4().hex[:8].upper()}",
        doc_type="change_order",
        currency=currency,
        contract_standard=contract_standard,
        project_reference=project_name,
        audit_timestamp=datetime.utcnow().isoformat() + "Z",
        overall_risk_score=score,
        risk_grade=grade,
        compliance_status=status,
        site_clearance_verdict=None,
        executive_summary=(
            f"Variation and Change Order commercial audit for {project_name} ({contract_standard}, {currency}) evaluated {len(findings)} issues. "
            f"Overall risk evaluated at {score}/100 ({grade}). Review verified OH&P markup ceiling, baseline SOW boundary overlap, "
            f"unpriced extra scope in RFI responses, and Extension of Time (EOT) reservation wording."
        ),
        workflow_metrics=metrics,
        findings=findings,
        pushback_draft=None,
        mandatory_action_items=[
            f"Enforce standard markup ceiling ({playbook.standard_overhead_markup_pct}% Overhead, {playbook.standard_profit_markup_pct}% Profit).",
            "Verify claimed scope against baseline contract specifications to eliminate duplicate billing.",
            "Strike any EOT waiver language and reserve critical path schedule extension rights."
        ]
    )

def audit_coi_compliance_engine(
    text: str,
    project_name: str,
    currency: str,
    contract_standard: str,
    playbook: PlaybookThresholds
) -> ConstructionAuditResponse:
    """
    Workflow 3 (Subcontractor Insurance & Site Clearance):
    - General / Public Liability limit (default 2,000,000 in currency)
    - Active Workers' Comp / Employer's Liability
    - Additional Insured / Principal's Indemnity endorsement
    - Waiver of Subrogation
    - Mid-project policy expiry dates
    - Returns a clear 'Cleared for Site' or 'Hold Mobilization' verdict
    """
    text_lower = text.lower()
    page_map = build_page_map_from_text(text)
    findings: List[AuditFinding] = []
    score = 10
    metrics: Dict[str, Any] = {"currency": currency, "contract_standard": contract_standard}
    missing_items: List[str] = []

    # 1. General / Public Liability Limits
    gl_present = bool(re.search(r'(commercial general liability|general liability|public liability|cgl)', text_lower, re.DOTALL))
    metrics["general_liability_listed"] = gl_present
    
    occ_match = re.search(r'(?:each occurrence|per occurrence|occurrence limit|public liability limit|any one occurrence).*?([\d,]{6,9})', text_lower, re.DOTALL)
    agg_match = re.search(r'(?:general aggregate|aggregate limit|in the aggregate).*?([\d,]{6,9})', text_lower, re.DOTALL)
    
    gl_occ_val = float(occ_match.group(1).replace(",", "")) if occ_match else None
    gl_agg_val = float(agg_match.group(1).replace(",", "")) if agg_match else None
    
    metrics["gl_occurrence_limit"] = gl_occ_val
    metrics["gl_aggregate_limit"] = gl_agg_val

    min_gl = playbook.min_general_liability_per_occurrence
    min_gl_formatted = format_money(min_gl, currency)

    if not gl_present or (gl_occ_val and gl_occ_val < min_gl):
        score += 35
        listed_str = format_money(gl_occ_val, currency) if gl_occ_val else "Not provided"
        missing_items.append(f"Public / General Liability occurrence limit deficit (Listed: {listed_str} vs Required: {min_gl_formatted})")
        if occ_match:
            ev = extract_source_excerpt(text, occ_match.start(), occ_match.end(), page_map)
        else:
            ev = {"verbatim_excerpt": None, "page_number": None, "clause_reference": None, "char_offset": None, "evidence_status": "POTENTIAL_OMISSION", "is_omission": True}
        findings.append(AuditFinding(
            finding_id="COI-GL-01",
            category="INSURANCE_DEFICIENCY",
            severity="CRITICAL",
            issue_title="Public / General Liability Occurrence Limit Below Contract Minimum",
            verbatim_excerpt=ev["verbatim_excerpt"],
            page_number=ev["page_number"],
            clause_reference=ev["clause_reference"],
            char_offset=ev["char_offset"],
            evidence_status=ev["evidence_status"],
            is_omission=ev.get("is_omission", False),
            commercial_impact=f"Policy occurrence limit of {listed_str} falls short of the required {min_gl_formatted}. In the event of a major third-party accident or structural collapse, excess claims drop directly onto the main contractor's insurance.",
            policy_or_threshold_breached=f"Contract specifies minimum {min_gl_formatted} per occurrence.",
            recommended_action=f"Require updated broker endorsement reflecting minimum {min_gl_formatted} primary liability.",
            suggested_redline=None
        ))

    # 2. Umbrella / Excess Liability
    umb_present = bool(re.search(r'(umbrella|excess liability)', text_lower, re.DOTALL))
    umb_match = re.search(r'(?:umbrella|excess liability|excess).*?(?:each occurrence|occurrence limit|any one occurrence|occurrence|limits?).*?([\d,]{6,9})', text_lower, re.DOTALL)
    umb_val = float(umb_match.group(1).replace(",", "")) if umb_match else None
    metrics["umbrella_liability_listed"] = umb_present
    metrics["umbrella_limit"] = umb_val

    min_umb = playbook.min_umbrella_liability
    min_umb_formatted = format_money(min_umb, currency)

    if not umb_present or (umb_val and umb_val < min_umb):
        score += 30
        listed_umb_str = format_money(umb_val, currency) if umb_val else "Not provided"
        missing_items.append(f"Umbrella / Excess Liability limit deficit (Listed: {listed_umb_str} vs Required: {min_umb_formatted})")
        if umb_match:
            ev = extract_source_excerpt(text, umb_match.start(), umb_match.end(), page_map)
        else:
            ev = {"verbatim_excerpt": None, "page_number": None, "clause_reference": None, "char_offset": None, "evidence_status": "POTENTIAL_OMISSION", "is_omission": True}
        findings.append(AuditFinding(
            finding_id="COI-UMB-01",
            category="INSURANCE_DEFICIENCY",
            severity="CRITICAL",
            issue_title="Umbrella / Excess Liability Coverage Deficit",
            verbatim_excerpt=ev["verbatim_excerpt"],
            page_number=ev["page_number"],
            clause_reference=ev["clause_reference"],
            char_offset=ev["char_offset"],
            evidence_status=ev["evidence_status"],
            is_omission=ev.get("is_omission", False),
            commercial_impact=f"Commercial projects require minimum {min_umb_formatted} excess liability to protect against high-voltage, crane, or deep excavation catastrophes.",
            policy_or_threshold_breached=f"Subcontract insurance schedule mandates minimum {min_umb_formatted} Umbrella coverage.",
            recommended_action=f"Mandate excess policy meeting the {min_umb_formatted} threshold prior to equipment mobilization.",
            suggested_redline=None
        ))

    # 3. Additional Insured / Principal's Indemnity Endorsement
    has_ai = bool(re.search(r'(additional insured|addl insd|principal(?:\'s)? indemnity|primary and non-contributory)', text_lower, re.DOTALL))
    metrics["additional_insured_endorsed"] = has_ai
    if not has_ai and playbook.require_additional_insured:
        score += 25
        missing_items.append("Additional Insured / Principal's Indemnity endorsement")
        findings.append(AuditFinding(
            finding_id="COI-AI-01",
            category="INSURANCE_DEFICIENCY",
            severity="CRITICAL",
            issue_title="Missing Additional Insured / Principal's Indemnity Endorsement",
            verbatim_excerpt=None,
            page_number=None,
            clause_reference=None,
            char_offset=None,
            evidence_status="POTENTIAL_OMISSION",
            is_omission=True,
            commercial_impact="Main Contractor and Project Owner are not named as Additional Insured on a primary/non-contributory basis. If a site incident occurs, subcontractor's carrier will refuse defense costs.",
            policy_or_threshold_breached="Mandatory contract requirement: Contractor and Owner must be endorsed as Additional Insured (ISO CG 20 10 / CG 20 37 or Principal's Indemnity).",
            recommended_action="Reject insurance clearance until broker attaches executed Additional Insured endorsement.",
            suggested_redline=None
        ))

    # 4. Waiver of Subrogation
    has_wos = bool(re.search(r'(waiver of subrogation|subrogation is waived)', text_lower, re.DOTALL))
    metrics["waiver_of_subrogation_endorsed"] = has_wos
    if not has_wos and playbook.require_waiver_of_subrogation:
        score += 15
        missing_items.append("Waiver of Subrogation endorsement")
        findings.append(AuditFinding(
            finding_id="COI-WOS-01",
            category="INSURANCE_DEFICIENCY",
            severity="HIGH",
            issue_title="Missing Waiver of Subrogation Endorsement",
            verbatim_excerpt=None,
            page_number=None,
            clause_reference=None,
            char_offset=None,
            evidence_status="POTENTIAL_OMISSION",
            is_omission=True,
            commercial_impact="Allows subcontractor's workers' comp carrier to sue the Main Contractor for subrogation after paying injury benefits to trade workers on our site.",
            policy_or_threshold_breached="Subcontract requires full Waiver of Subrogation across all policies.",
            recommended_action="Require endorsement confirming Waiver of Subrogation on General Liability and Workers' Comp.",
            suggested_redline=None
        ))

    # 5. Policy Expiration Dates
    date_matches = re.findall(r'(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})', text)
    expired_dates = []
    first_expired_raw = None
    for d_str in date_matches:
        try:
            sep = "/" if "/" in d_str else "-"
            parts = [int(p) for p in d_str.split(sep)]
            if len(parts) == 3:
                yr = parts[2] if parts[2] > 100 else parts[2] + 2000
                p_date = date(yr, parts[0], parts[1])
                if p_date < date.today():
                    expired_dates.append(p_date.isoformat())
                    if not first_expired_raw:
                        first_expired_raw = d_str
        except Exception:
            pass

    metrics["expired_policy_dates_found"] = expired_dates
    if expired_dates:
        score += 35
        missing_items.append(f"Renewed policy certificate for expired policy date(s): {', '.join(expired_dates[:2])}")
        date_m = re.search(re.escape(first_expired_raw), text) if first_expired_raw else None
        ev = extract_source_excerpt(text, date_m.start(), date_m.end(), page_map) if date_m else {"verbatim_excerpt": None, "page_number": 1, "clause_reference": None, "char_offset": 0, "evidence_status": "POTENTIAL_OMISSION", "is_omission": True}
        findings.append(AuditFinding(
            finding_id="COI-EXP-01",
            category="EXPIRED_POLICY",
            severity="CRITICAL",
            issue_title=f"Expired Policy Dates Detected ({', '.join(expired_dates[:2])})",
            verbatim_excerpt=ev["verbatim_excerpt"],
            page_number=ev["page_number"],
            clause_reference=ev["clause_reference"],
            char_offset=ev["char_offset"],
            evidence_status=ev["evidence_status"],
            is_omission=False,
            commercial_impact="Subcontractor is operating on active site with lapsed insurance coverage. In the event of a loss, zero coverage is in place.",
            policy_or_threshold_breached="Continuous active coverage through project completion is mandatory.",
            recommended_action="Issue immediate stop-work notification or bar gate entry until renewed policy certificate is verified.",
            suggested_redline=None
        ))

    score = min(100, max(5, score))
    grade = "CRITICAL_RISK (D)" if score >= 70 else "HIGH_RISK (C)" if score >= 45 else "MODERATE_RISK (B)" if score >= 25 else "LOW_RISK (A)"
    status = "REJECTED_NON_COMPLIANT" if score >= 60 else "CONDITIONAL_APPROVAL_REQUIRED" if score >= 30 else "COMPLIANT"
    
    # Actionable Site Clearance Verdict
    site_verdict = "Cleared for Site" if status == "COMPLIANT" else "Hold Mobilization"

    return ConstructionAuditResponse(
        audit_id=f"AUDIT-COI-{uuid.uuid4().hex[:8].upper()}",
        doc_type="coi_compliance",
        currency=currency,
        contract_standard=contract_standard,
        project_reference=project_name,
        audit_timestamp=datetime.utcnow().isoformat() + "Z",
        overall_risk_score=score,
        risk_grade=grade,
        compliance_status=status,
        site_clearance_verdict=site_verdict,
        executive_summary=(
            f"Insurance & Site Clearance audit for {project_name} ({currency}). Verdict: **{site_verdict}** (Score: {score}/100, {grade}). "
            f"{'Trade is cleared for gate access.' if site_verdict == 'Cleared for Site' else f'Hold site mobilization pending resolution of {len(missing_items)} compliance items.'}"
        ),
        workflow_metrics=metrics,
        findings=findings,
        pushback_draft=None,
        mandatory_action_items=[f"Require broker submission: {item}" for item in missing_items] or ["All required insurance endorsements verified. Gate access approved."]
    )

def audit_pay_app_text_engine(
    text: str,
    project_name: str,
    currency: str,
    contract_standard: str,
    playbook: PlaybookThresholds
) -> ConstructionAuditResponse:
    """
    Workflow 4 (Text mode): Audits pay application text for retention traps, overbilling, and missing lien waivers.
    """
    text_lower = text.lower()
    page_map = build_page_map_from_text(text)
    findings: List[AuditFinding] = []
    score = 15
    metrics: Dict[str, Any] = {"currency": currency, "contract_standard": contract_standard}

    has_waiver = bool(re.search(r'(lien waiver|mechanic(?:\'s)? lien|statutory declaration|release of liens|discharge of claims)', text_lower, re.DOTALL))
    metrics["lien_waiver_mentioned"] = has_waiver
    if not has_waiver:
        score += 35
        findings.append(AuditFinding(
            finding_id="PAY-01",
            category="LIEN_WAIVER_DEFICIENCY",
            severity="CRITICAL",
            issue_title="Missing Statutory Conditional Progress Lien Waiver / Statutory Declaration",
            verbatim_excerpt=None,
            page_number=None,
            clause_reference=None,
            char_offset=None,
            evidence_status="POTENTIAL_OMISSION",
            is_omission=True,
            commercial_impact="Releasing funds without an executed conditional progress lien waiver leaves the project real estate exposed to mechanic's liens and lower-tier supply house claims.",
            policy_or_threshold_breached="Prompt payment procedure mandates executed statutory waiver prior to fund disbursement.",
            recommended_action="Hold payment voucher until signed conditional progress lien waiver is uploaded.",
            suggested_redline=None
        ))

    ret_match = re.search(r'retention\s*(?:of|at)?\s*(\d+(?:\.\d+)?)%', text_lower, re.DOTALL)
    if ret_match:
        ret_val = float(ret_match.group(1))
        metrics["applied_retention_pct"] = ret_val
        if ret_val < playbook.min_retention_pct or ret_val > playbook.max_retention_pct:
            score += 25
            ev = extract_source_excerpt(text, ret_match.start(), ret_match.end(), page_map)
            findings.append(AuditFinding(
                finding_id="PAY-02",
                category="RETENTION_VIOLATION",
                severity="HIGH",
                issue_title=f"Non-Compliant Retention Withholding Rate ({ret_val}%)",
                verbatim_excerpt=ev["verbatim_excerpt"],
                page_number=ev["page_number"],
                clause_reference=ev["clause_reference"],
                char_offset=ev["char_offset"],
                evidence_status=ev["evidence_status"],
                is_omission=False,
                commercial_impact=f"Applied retention rate of {ret_val}% violates the contract standard of {playbook.min_retention_pct}% to {playbook.max_retention_pct}%.",
                policy_or_threshold_breached=f"Statutory and contract retention must be within {playbook.min_retention_pct}% to {playbook.max_retention_pct}%.",
                recommended_action=f"Recalculate payment certificate applying contract standard {playbook.max_retention_pct}% retention.",
                suggested_redline=None
            ))
    else:
        metrics["applied_retention_pct"] = "NOT_EXPLICIT"

    score = min(100, max(10, score))
    grade = "CRITICAL_RISK (D)" if score >= 70 else "HIGH_RISK (C)" if score >= 45 else "MODERATE_RISK (B)" if score >= 25 else "LOW_RISK (A)"
    status = "REJECTED_NON_COMPLIANT" if score >= 60 else "CONDITIONAL_APPROVAL_REQUIRED" if score >= 30 else "COMPLIANT"

    return ConstructionAuditResponse(
        audit_id=f"AUDIT-PAY-{uuid.uuid4().hex[:8].upper()}",
        doc_type="pay_application",
        currency=currency,
        contract_standard=contract_standard,
        project_reference=project_name,
        audit_timestamp=datetime.utcnow().isoformat() + "Z",
        overall_risk_score=score,
        risk_grade=grade,
        compliance_status=status,
        site_clearance_verdict=None,
        executive_summary=(
            f"Pay Application and SOV commercial audit for {project_name} ({currency}). Score: {score}/100 ({grade}). "
            f"Verified statutory retention withholding and mandatory lien waiver execution."
        ),
        workflow_metrics=metrics,
        findings=findings,
        pushback_draft=None,
        mandatory_action_items=[
            "Ensure statutory conditional progress lien waiver is executed concurrently with payment.",
            f"Verify retention conforms to contract standard ({playbook.min_retention_pct}% to {playbook.max_retention_pct}%)."
        ]
    )

# ==============================================================================
# DUCKDB IN-MEMORY SQL SOV AUDIT ENGINE (MULTI-CURRENCY)
# ==============================================================================
def execute_duckdb_sov_audit(request: PayAppAuditRequest) -> PayAppAuditResponse:
    """
    Executes in-memory DuckDB SQL queries to audit Schedule of Values (SOV) / BOQ:
    - Line-item overbilling (billed to date > scheduled value) in contract currency
    - Front-loaded billing (% billed > physical % complete + 10%)
    - Retention / Retainage withholding math
    - Conditional progress lien waiver / statutory declaration verification
    """
    currency = request.currency or "USD"
    conn = get_in_memory_duckdb()

    conn.execute("""
        CREATE TABLE sov_items (
            item_number VARCHAR,
            description VARCHAR,
            scheduled_value DOUBLE,
            previous_billed DOUBLE,
            current_billed DOUBLE,
            materials_stored DOUBLE,
            completed_pct DOUBLE,
            baseline_unit_rate DOUBLE,
            billed_unit_rate DOUBLE,
            unit_of_measure VARCHAR,
            quantity_billed DOUBLE
        )
    """)

    for item in request.sov_line_items:
        conn.execute("""
            INSERT INTO sov_items VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            item.item_number,
            item.description,
            float(item.scheduled_value),
            float(item.previous_billed),
            float(item.current_billed),
            float(item.materials_stored),
            float(item.completed_pct) if item.completed_pct is not None else None,
            float(item.baseline_unit_rate) if item.baseline_unit_rate is not None else None,
            float(item.billed_unit_rate) if item.billed_unit_rate is not None else None,
            item.unit_of_measure or "",
            float(item.quantity_billed) if item.quantity_billed is not None else None
        ))

    # Analytical SQL querying item-level metrics
    query_item_variances = """
        SELECT 
            item_number,
            description,
            scheduled_value,
            previous_billed,
            current_billed,
            materials_stored,
            (previous_billed + current_billed + materials_stored) AS total_billed_to_date,
            (scheduled_value - (previous_billed + current_billed + materials_stored)) AS balance_to_finish,
            CASE 
                WHEN scheduled_value > 0 THEN ((previous_billed + current_billed + materials_stored) / scheduled_value) * 100.0 
                ELSE 0.0 
            END AS billed_pct,
            completed_pct,
            CASE 
                WHEN (previous_billed + current_billed + materials_stored) > (scheduled_value + 0.01)
                    THEN (previous_billed + current_billed + materials_stored) - scheduled_value
                ELSE 0.0
            END AS overbilled_amount,
            CASE
                WHEN (previous_billed + current_billed + materials_stored) > (scheduled_value + 0.01) THEN 'CRITICAL_OVERBILLING'
                WHEN completed_pct IS NOT NULL AND (((previous_billed + current_billed + materials_stored) / scheduled_value) * 100.0) > (completed_pct + 10.0) THEN 'FRONT_LOADED_BILLING'
                WHEN baseline_unit_rate > 0 AND billed_unit_rate > (baseline_unit_rate * 1.05) THEN 'UNIT_RATE_DISCREPANCY'
                ELSE 'COMPLIANT'
            END AS variance_status
        FROM sov_items
        ORDER BY item_number
    """

    rows = conn.execute(query_item_variances).fetchall()

    # Aggregate contract metrics via SQL
    query_totals = """
        SELECT 
            COUNT(*) AS total_items,
            SUM(scheduled_value) AS total_scheduled,
            SUM(previous_billed) AS total_prev,
            SUM(current_billed) AS total_curr,
            SUM(materials_stored) AS total_stored,
            SUM(previous_billed + current_billed + materials_stored) AS total_billed,
            SUM(CASE WHEN (previous_billed + current_billed + materials_stored) > scheduled_value THEN (previous_billed + current_billed + materials_stored) - scheduled_value ELSE 0.0 END) AS total_overbilled,
            COUNT(CASE WHEN (previous_billed + current_billed + materials_stored) > (scheduled_value + 0.01) THEN 1 END) AS overbilled_item_count,
            COUNT(CASE WHEN (previous_billed + current_billed + materials_stored) <= (scheduled_value + 0.01) AND completed_pct IS NOT NULL AND (((previous_billed + current_billed + materials_stored) / scheduled_value) * 100.0) > (completed_pct + 10.0) THEN 1 END) AS frontloaded_item_count
        FROM sov_items
    """
    tot_row = conn.execute(query_totals).fetchone()
    conn.close()

    total_items = tot_row[0] or 0
    total_scheduled = tot_row[1] or 0.0
    total_prev = tot_row[2] or 0.0
    total_curr = tot_row[3] or 0.0
    total_stored = tot_row[4] or 0.0
    total_billed = tot_row[5] or 0.0
    total_overbilled = tot_row[6] or 0.0
    overbilled_count = tot_row[7] or 0
    frontloaded_count = tot_row[8] or 0

    overall_pct = (total_billed / total_scheduled) * 100.0 if total_scheduled > 0 else 0.0

    retention_rate = float(request.retention_rate_pct)
    current_retention = total_curr * (retention_rate / 100.0)
    total_retention = total_billed * (retention_rate / 100.0)

    # Net payment recommended deducting overbilling and retention
    net_payment = max(0.0, total_curr - current_retention - total_overbilled)

    variances: List[SOVLineItemVariance] = []
    audit_flags: List[str] = []
    recs: List[str] = []

    for r in rows:
        v_item_no, v_desc, v_sched, v_prev, v_curr, v_stored, v_tot, v_bal, v_pct, v_comp_pct, v_over, v_status = r
        v_notes = "Line item billing matches approved scheduled value."
        formatted_over = format_money(v_over, currency)
        if v_status == "CRITICAL_OVERBILLING":
            v_notes = f"Item is overbilled by {formatted_over} ({v_pct:.1f}% of scheduled value). Requires change order or credit."
            audit_flags.append(f"Line {v_item_no} ({v_desc}): Overbilled by {formatted_over}.")
        elif v_status == "FRONT_LOADED_BILLING":
            v_notes = f"Front-loaded billing: Billed {v_pct:.1f}% vs actual field completion {v_comp_pct:.1f}%."
            audit_flags.append(f"Line {v_item_no} ({v_desc}): Billed {v_pct:.1f}% exceeds field completion ({v_comp_pct:.1f}%).")
        elif v_status == "UNIT_RATE_DISCREPANCY":
            v_notes = "Billed unit rate exceeds contract baseline rate by >5%."
            audit_flags.append(f"Line {v_item_no} ({v_desc}): Unit rate exceeds baseline rate card.")

        variances.append(SOVLineItemVariance(
            item_number=v_item_no,
            description=v_desc,
            scheduled_value=round(v_sched, 2),
            previous_billed=round(v_prev, 2),
            current_billed=round(v_curr, 2),
            materials_stored=round(v_stored, 2),
            total_billed_to_date=round(v_tot, 2),
            balance_to_finish=round(v_bal, 2),
            billed_pct=round(v_pct, 2),
            claimed_completed_pct=round(v_comp_pct, 2) if v_comp_pct is not None else None,
            overbilled_amount=round(v_over, 2),
            formatted_overbilled_amount=formatted_over,
            variance_status=v_status,
            variance_notes=v_notes
        ))

    # Lien waiver check
    missing_waiver = not request.lien_waiver_submitted or request.lien_waiver_type in ["NONE", None]
    if missing_waiver:
        audit_flags.append("CRITICAL: No statutory progress lien waiver / statutory declaration submitted. Mechanic's lien exposure exists.")
        recs.append("Withhold payment disbursement until executed Conditional Progress Lien Waiver is submitted.")

    # Retention range check (5% - 10%)
    if retention_rate < 3.0 or retention_rate > 10.0:
        audit_flags.append(f"Retention rate ({retention_rate}%) deviates from contract statutory window (3.0% - 10.0%).")
        recs.append(f"Adjust withholding rate to conform with contract standard (standard 5% or 10%).")

    if total_overbilled > 0:
        recs.append(f"Deduct {format_money(total_overbilled, currency)} in overbillings across {overbilled_count} line items from current certification.")
    if frontloaded_count > 0:
        recs.append(f"Require field inspection verification for {frontloaded_count} front-loaded line items.")
    if not recs:
        recs.append("All SOV line items reconcile with approved contract schedule of values. Approved for payment.")

    # Final compliance status determination
    if missing_waiver or total_overbilled > (total_curr * 0.25):
        status = "REJECTED_REBILLING_REQUIRED"
    elif total_overbilled > 0 or frontloaded_count > 0:
        status = "APPROVED_AS_NOTED_WITHHOLDINGS"
    else:
        status = "APPROVED_FOR_PAYMENT"

    return PayAppAuditResponse(
        audit_id=f"AUDIT-PAYAPP-{uuid.uuid4().hex[:8].upper()}",
        project_name=request.project_name,
        currency=currency,
        contract_standard=request.contract_standard or "AIA",
        application_number=request.application_number,
        period_ending=request.period_ending,
        contract_sum=round(request.contract_sum, 2),
        formatted_contract_sum=format_money(request.contract_sum, currency),
        total_scheduled_value=round(total_scheduled, 2),
        formatted_total_scheduled_value=format_money(total_scheduled, currency),
        total_previous_billed=round(total_prev, 2),
        total_current_billed=round(total_curr, 2),
        formatted_total_current_billed=format_money(total_curr, currency),
        total_materials_stored=round(total_stored, 2),
        total_billed_to_date=round(total_billed, 2),
        formatted_total_billed_to_date=format_money(total_billed, currency),
        percent_complete=round(overall_pct, 2),
        retention_rate_pct=round(retention_rate, 2),
        current_retention_withheld=round(current_retention, 2),
        formatted_current_retention_withheld=format_money(current_retention, currency),
        total_retention_withheld=round(total_retention, 2),
        net_payment_recommended=round(net_payment, 2),
        formatted_net_payment_recommended=format_money(net_payment, currency),
        overbilling_detected=(total_overbilled > 0),
        overbilled_amount=round(total_overbilled, 2),
        formatted_overbilled_amount=format_money(total_overbilled, currency),
        missing_lien_waiver=missing_waiver,
        compliance_status=status,
        duckdb_query_metrics={
            "total_sov_lines_queried": total_items,
            "overbilled_lines_count": overbilled_count,
            "frontloaded_lines_count": frontloaded_count,
            "currency": currency,
            "duckdb_sql_execution": "IN_MEMORY_ISOLATED"
        },
        line_item_variances=variances,
        audit_flags=audit_flags,
        commercial_recommendations=recs
    )

# ==============================================================================
# NEGOTIATION REDLINE & PUSHBACK GENERATION ENGINE
# ==============================================================================
def generate_negotiation_redlines(request: NegotiateRedlineRequest) -> NegotiateRedlineResponse:
    """
    Generates contract-ready strike-through / insertion redlines and a formal commercial pushback email
    written in the direct, authoritative voice of a seasoned Commercial Director or Chief Estimator.
    """
    currency = request.currency or "USD"
    standard = request.contract_standard or "Bespoke"
    redlined_clauses: List[RedlinedClauseItem] = []
    bullet_summaries: List[str] = []

    for item in request.flagged_findings:
        cat = item.issue_category.upper()
        
        if "PAY" in cat:
            strike = "Receipt of payment from Owner shall be an express condition precedent to Contractor's obligation to make any payment to Subcontractor."
            insert = (
                "Contractor shall pay Subcontractor within thirty (30) days following receipt of Subcontractor's invoice. "
                "Receipt of payment from Owner shall define the reasonable timing of payment, not to exceed forty-five (45) days, "
                "and shall not constitute a condition precedent to Contractor's payment obligation."
            )
            rationale = "We cannot act as a secondary financing institution absorbing owner insolvency risk on our trade payroll."
            fallbacks = [
                "Insert 45-day absolute payment backstop if owner dispute relates to co-trades.",
                "Mandate direct assignment of payment bond rights if payment is delayed > 60 days."
            ]
        elif "LIQUIDATED" in cat:
            strike = "Subcontractor shall pay Contractor liquidated damages without financial limitation or cap for each day of delay."
            insert = (
                "Subcontractor shall pay Contractor liquidated damages, provided that aggregate liquidated damages shall not exceed "
                "five percent (5%) of the Subcontract Price. Subcontractor shall be entitled to day-for-day Extension of Time (EOT) "
                "for weather, site access, and upstream owner delays."
            )
            rationale = "Uncapped delay damages wipe out our entire 5%–10% trade margin and jeopardize company solvency."
            fallbacks = [
                "Cap at 10% maximum of subcontract value if non-critical path delays are excluded.",
                "Insert 14-day cure window before daily LD accrual commences."
            ]
        elif "CONTRA" in cat or "BACK" in cat:
            strike = "Contractor reserves the right to back-charge Subcontractor without notice."
            insert = (
                "Contractor shall provide Subcontractor at least forty-eight (48) hours written notice to inspect and rectify "
                "any alleged defect or cleanup issue prior to engaging third parties or assessing any contra-charge."
            )
            rationale = "Unilateral back-charges without inspection notice invite arbitrary deductions from earned progress payments."
            fallbacks = [
                "72-hour notice window for non-emergency site tasks.",
                "Mandatory third-party invoice disclosure before contra-charge deduction."
            ]
        elif "INDEMNITY" in cat:
            strike = "regardless of whether caused in part by the negligence or fault of Contractor or Owner."
            insert = "to the extent caused by the proportionate negligence or willful misconduct of Subcontractor, its employees, or lower-tier agents."
            rationale = "Broad-form indemnity forcing our insurer to cover general contractor jobsite negligence is uninsurable under standard commercial liability."
            fallbacks = [
                "Mutual indemnification limited strictly to gross negligence.",
                "Carve out sole and contributory negligence of Contractor and other trade contractors."
            ]
        elif "MARKUP" in cat or "OVERHEAD" in cat:
            strike = "Overhead and profit markup on change orders shall be twenty percent (20%)."
            insert = "Change order / variation markup shall be strictly ten percent (10%) for overhead and five percent (5%) for profit on verified direct costs."
            rationale = "Aligns variation pricing with contract terms and eliminates inflated contractor administrative fees."
            fallbacks = [
                "Allow 15% combined mark-up for self-performed work, reducing to 5% on sub-tier packages."
            ]
        elif "EOT" in cat or "TIME" in cat:
            strike = "Subcontractor waives all claims for delay, disruption, or Extension of Time (EOT)."
            insert = "Subcontractor expressly reserves all rights to claim an Extension of Time (EOT) and direct delay costs if this variation impacts the critical path."
            rationale = "Waiving EOT rights on variations leaves us exposed to liquidated damages for schedule delays caused by owner scope changes."
            fallbacks = [
                "Agree that schedule impact will be evaluated within 14 days via CPM Fragnet analysis."
            ]
        else:
            strike = item.original_text_or_claim
            insert = f"Clarified and modified to conform with standard industry commercial risk standards for {item.issue_category}."
            rationale = item.commercial_concern
            fallbacks = ["Require senior commercial executive escalation before formal dispute resolution."]

        redlined_clauses.append(RedlinedClauseItem(
            clause_id=item.clause_or_item_id,
            issue_category=item.issue_category,
            original_text=item.original_text_or_claim,
            strike_through_text=strike,
            insert_replacement_text=insert,
            plain_english_rationale=rationale,
            commercial_fallbacks=fallbacks
        ))

        bullet_summaries.append(f"• {item.clause_or_item_id} ({item.issue_category}): {rationale}")

    # Format professional commercial pushback email
    subject = f"[{standard} Commercial Addendum] - {request.project_name} Commercial Terms Review"
    
    greeting = f"Dear Project Management & Commercial Team ({request.contractor_or_owner_entity}),\n\n"
    opening = (
        f"Thank you for submitting the contract documentation for {request.project_name}. "
        f"{request.subcontractor_or_vendor_entity} is fully prepared to execute this package and work closely with your team. "
        "In accordance with our standard risk underwriting standards, our commercial team has completed a contract review "
        "and identified a limited number of clauses that require alignment prior to execution:\n\n"
        "Key commercial alignment items:\n"
    )
    
    bullets = "\n".join(bullet_summaries) + "\n\n"
    
    body_core = (
        "We have prepared targeted redlines (attached below) designed to maintain balanced risk allocation while ensuring full compliance "
        "with our underwriting guidelines. These adjustments preserve the project delivery schedule while establishing reasonable industry caps "
        "and mutual protections.\n\n"
        "We welcome a brief conference call tomorrow to finalize these terms and proceed to final signature.\n\n"
    )
    
    closing = f"Sincerely,\nCommercial Director & Chief Estimator\n{request.subcontractor_or_vendor_entity}"
    
    full_email_text = greeting + opening + bullets + body_core + closing

    return NegotiateRedlineResponse(
        negotiation_id=f"NEG-{uuid.uuid4().hex[:8].upper()}",
        project_name=request.project_name,
        currency=currency,
        contract_standard=standard,
        redlined_clauses=redlined_clauses,
        pushback_email=PushbackEmail(
            subject=subject,
            recipient=f"contracts@{request.contractor_or_owner_entity.lower().replace(' ', '')}.com",
            body_text=full_email_text,
            executive_summary=f"Commercial pushback package for {len(redlined_clauses)} critical clauses on {request.project_name}.",
            closing_statement="Ready for commercial addendum execution."
        ),
        commercial_strategy_brief=[
            "Maintain firm commercial posture striking pay-if-paid conditions precedent.",
            "Offer 10% liquidated damages cap as standard compromise position.",
            "Insist on 48-hour written notice before any contra-charge or back-charge deduction."
        ]
    )

# ==============================================================================
# ENDPOINT 1: GET /api/construction/playbooks
# ==============================================================================
@app.get("/api/construction/playbooks")
async def get_construction_playbooks(
    auth_user: Optional[AuthenticatedUser] = Depends(get_current_user_optional)
):
    """
    Returns standard commercial playbook configurations for global contract standards:
    FIDIC, JCT, NEC, AIA, and Bespoke, including default caps, retention percentages,
    OH&P limits, and standard currencies.
    If authenticated, overlays active saved CompanyPlaybookRecord thresholds for caller's organization.
    """
    playbooks = copy.deepcopy(PLAYBOOK_PRESETS)
    if auth_user:
        with session_scope() as session:
            records = session.query(CompanyPlaybookRecord).filter(
                CompanyPlaybookRecord.org_id == auth_user.org_id,
                CompanyPlaybookRecord.is_active == True
            ).all()
            for rec in records:
                std_key = rec.contract_standard.upper()
                match_key = None
                for k in playbooks.keys():
                    if k.upper() == std_key:
                        match_key = k
                        break
                target_key = match_key or std_key
                try:
                    loaded_thresholds = json.loads(rec.thresholds_json) if isinstance(rec.thresholds_json, str) else rec.thresholds_json
                    if target_key not in playbooks:
                        playbooks[target_key] = {
                            "standard_code": target_key,
                            "standard_name": f"{target_key} (Company Custom)",
                            "jurisdiction": "Company Custom",
                            "default_currency": "USD"
                        }
                    playbooks[target_key].update(loaded_thresholds)
                    playbooks[target_key]["version"] = rec.version
                    playbooks[target_key]["active_version"] = rec.version
                    playbooks[target_key]["is_custom"] = True
                except Exception as e:
                    logger.warning("Failed to deserialize playbook thresholds for %s: %s", rec.org_id, e)

    return {
        "status": "OPERATIONAL",
        "supported_standards": list(playbooks.keys()),
        "supported_currencies": list(CURRENCY_SYMBOLS.keys()),
        "playbooks": playbooks
    }


class PlaybookUpdateRequest(BaseModel):
    contract_standard: str = Field(..., description="Target contract standard: FIDIC, JCT, NEC, AIA, Bespoke")
    thresholds: PlaybookThresholds = Field(..., description="Commercial thresholds to update")
    change_summary: Optional[str] = "Commercial playbook policy threshold update"


@app.post("/api/construction/playbooks")
async def update_construction_playbook(
    req: PlaybookUpdateRequest,
    auth_user: AuthenticatedUser = Depends(require_role("commercial_director"))
):
    """
    Updates Company Playbook for a contract standard.
    RBAC ENFORCEMENT: Strictly restricted to Commercial Directors.
    Quantity Surveyors and Site PMs receive HTTP 403.
    Creates a new immutable version and records the change in the governance audit trail.
    """
    standard = req.contract_standard.upper()
    with session_scope() as session:
        latest = session.query(CompanyPlaybookRecord).filter(
            CompanyPlaybookRecord.org_id == auth_user.org_id,
            CompanyPlaybookRecord.contract_standard == standard
        ).order_by(CompanyPlaybookRecord.version.desc()).first()

        next_ver = (latest.version + 1) if latest else 1

        session.query(CompanyPlaybookRecord).filter(
            CompanyPlaybookRecord.org_id == auth_user.org_id,
            CompanyPlaybookRecord.contract_standard == standard
        ).update({"is_active": False})

        rec = CompanyPlaybookRecord(
            playbook_id=f"pb_{uuid.uuid4().hex[:12]}",
            org_id=auth_user.org_id,
            contract_standard=standard,
            version=next_ver,
            thresholds_json=json.dumps(req.thresholds.model_dump() if hasattr(req.thresholds, "model_dump") else req.thresholds.dict()),
            change_summary=req.change_summary or f"Version {next_ver} update by {auth_user.email}",
            created_at=datetime.utcnow(),
            created_by_user_id=auth_user.user_id,
            is_active=True
        )
        session.add(rec)

    log_governance_audit_event(
        org_id=auth_user.org_id,
        actor_id=auth_user.user_id,
        actor_role=auth_user.role,
        action="PLAYBOOK_EDIT",
        details={"standard": standard, "version": next_ver, "summary": req.change_summary}
    )

    return {
        "status": "PLAYBOOK_UPDATED",
        "contract_standard": standard,
        "version": next_ver,
        "updated_by": auth_user.user_id,
        "change_summary": req.change_summary
    }


@app.post("/api/construction/playbooks/{standard}/rollback/{version}")
async def rollback_construction_playbook(
    standard: str,
    version: int,
    auth_user: AuthenticatedUser = Depends(require_role("commercial_director"))
):
    """
    Rolls back Company Playbook to a prior version.
    RBAC ENFORCEMENT: Strictly restricted to Commercial Directors.
    Quantity Surveyors and Site PMs receive HTTP 403.
    """
    std = standard.upper()
    with session_scope() as session:
        target = session.query(CompanyPlaybookRecord).filter(
            CompanyPlaybookRecord.org_id == auth_user.org_id,
            CompanyPlaybookRecord.contract_standard == std,
            CompanyPlaybookRecord.version == version
        ).first()

        if not target:
            raise HTTPException(
                status_code=404,
                detail=f"Playbook version {version} not found for standard {std} in your organization."
            )

        session.query(CompanyPlaybookRecord).filter(
            CompanyPlaybookRecord.org_id == auth_user.org_id,
            CompanyPlaybookRecord.contract_standard == std
        ).update({"is_active": False})

        target.is_active = True
        thresholds_dict = json.loads(target.thresholds_json) if isinstance(target.thresholds_json, str) else target.thresholds_json
        target_version = target.version

    log_governance_audit_event(
        org_id=auth_user.org_id,
        actor_id=auth_user.user_id,
        actor_role=auth_user.role,
        action="PLAYBOOK_ROLLBACK",
        details={"standard": std, "rolled_back_to_version": target_version}
    )

    return {
        "status": "PLAYBOOK_ROLLED_BACK",
        "contract_standard": std,
        "version": target_version,
        "active_version": target_version,
        "thresholds": thresholds_dict,
        "restored_by": auth_user.user_id
    }


# ==============================================================================
# SERVER-SIDE AUTHENTICATION & DEMO LOGIN ENDPOINTS
# ==============================================================================

class DemoLoginRequest(BaseModel):
    demo_account_id: str = Field(..., description="Must be one of: demo_director, demo_qs, demo_pm")


@app.post("/api/auth/demo-login")
async def demo_login_endpoint(req: DemoLoginRequest):
    """
    Local dev/demo role switcher.
    CRITICAL SECURITY SAFEGUARDS:
    1. Gated strictly behind ENABLE_DEMO_AUTH=true.
    2. Strictly rejected in production or Vercel mode (HTTP 403).
    3. Only issues real signed session tokens for explicitly seeded demo accounts.
    """
    if not is_demo_auth_allowed():
        raise HTTPException(
            status_code=403,
            detail="Demo authentication is disabled. ENABLE_DEMO_AUTH is false or running in production mode."
        )

    if req.demo_account_id not in SEEDED_DEMO_USERS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid demo account '{req.demo_account_id}'. Allowed seeded accounts: {', '.join(SEEDED_DEMO_USERS.keys())}."
        )

    ensure_seeded_demo_accounts()
    demo_info = SEEDED_DEMO_USERS[req.demo_account_id]

    token, payload = create_user_session(
        user_id=demo_info["user_id"],
        org_id=demo_info["org_id"],
        role=demo_info["role"]
    )

    log_governance_audit_event(
        org_id=demo_info["org_id"],
        actor_id=demo_info["user_id"],
        actor_role=demo_info["role"],
        action="DEMO_SIGN_IN",
        details={"demo_account_id": req.demo_account_id, "email": demo_info["email"]}
    )

    resp = JSONResponse(content={
        "status": "AUTHENTICATED",
        "token": token,
        "token_type": "Bearer",
        "user_id": demo_info["user_id"],
        "org_id": demo_info["org_id"],
        "email": demo_info["email"],
        "role": demo_info["role"],
        "name": demo_info["name"],
        "expires_at": datetime.utcfromtimestamp(payload["exp"]).isoformat() + "Z"
    })
    resp.set_cookie(
        key="clauseguard_session",
        value=token,
        httponly=True,
        samesite="lax",
        secure=is_production_mode(),
        max_age=DEFAULT_SESSION_TTL_SECONDS
    )
    return resp


@app.post("/api/auth/logout")
async def logout_endpoint(auth_user: AuthenticatedUser = Depends(get_current_user)):
    """Revokes the current server-side session in the database."""
    revoked = revoke_user_session(auth_user.session_id)
    log_governance_audit_event(
        org_id=auth_user.org_id,
        actor_id=auth_user.user_id,
        actor_role=auth_user.role,
        action="SESSION_REVOKED",
        details={"session_id": auth_user.session_id}
    )
    resp = JSONResponse(content={"status": "REVOKED", "session_id": auth_user.session_id})
    resp.delete_cookie("clauseguard_session")
    return resp


@app.post("/api/auth/rotate")
async def rotate_endpoint(
    authorization: Optional[str] = Header(None),
    clauseguard_session: Optional[str] = Cookie(None)
):
    """Rotates an existing active session to a fresh session token."""
    raw_token = None
    if authorization and authorization.startswith("Bearer "):
        raw_token = authorization.replace("Bearer ", "").strip()
    elif clauseguard_session:
        raw_token = clauseguard_session.strip()

    if not raw_token:
        raise HTTPException(status_code=401, detail="Authentication token required for rotation.")

    try:
        new_token, new_user = rotate_user_session(raw_token)
        resp = JSONResponse(content={
            "status": "ROTATED",
            "token": new_token,
            "session_id": new_user.session_id,
            "role": new_user.role
        })
        resp.set_cookie(
            key="clauseguard_session",
            value=new_token,
            httponly=True,
            samesite="lax",
            secure=is_production_mode(),
            max_age=DEFAULT_SESSION_TTL_SECONDS
        )
        return resp
    except Exception as e:
        raise HTTPException(status_code=401, detail=f"Rotation failed: {str(e)}")


@app.get("/api/auth/me")
async def get_current_user_profile(auth_user: AuthenticatedUser = Depends(get_current_user)):
    """Returns profile and authoritative role of current authenticated session."""
    return {
        "user_id": auth_user.user_id,
        "org_id": auth_user.org_id,
        "email": auth_user.email,
        "role": auth_user.role,
        "session_id": auth_user.session_id,
        "is_authenticated": True
    }


def get_tenant_context_dependency(
    auth_user: AuthenticatedUser = Depends(get_current_user),
    x_tenant_org_id: Optional[str] = Header(None, alias="X-Tenant-Org-ID"),
    x_tenant_user_id: Optional[str] = Header(None, alias="X-Tenant-User-ID"),
    x_tenant_user_role: Optional[str] = Header(None, alias="X-Tenant-User-Role"),
    x_tenant_user_email: Optional[str] = Header(None, alias="X-Tenant-User-Email"),
) -> TenantContext:
    """
    Extracts and validates TenantContext strictly from a cryptographically verified server session.
    SECURITY REQUIREMENT:
    - Client-supplied X-Tenant-* headers NEVER establish an authenticated TenantContext
      in either development or production.
    - Requires a server-verified session (HTTP 401 if unauthenticated).
    - Unconditionally ignores all client X-Tenant-* headers in favor of server session records.
    """
    return TenantContext(
        org_id=auth_user.org_id,
        user_id=auth_user.user_id,
        user_role=auth_user.role,
        user_email=auth_user.email,
        is_authenticated=True
    )


def get_optional_tenant_context(
    auth_user: Optional[AuthenticatedUser] = Depends(get_current_user_optional),
    x_tenant_org_id: Optional[str] = Header(None, alias="X-Tenant-Org-ID"),
    x_tenant_user_id: Optional[str] = Header(None, alias="X-Tenant-User-ID"),
    x_tenant_user_role: Optional[str] = Header(None, alias="X-Tenant-User-Role"),
    x_tenant_user_email: Optional[str] = Header(None, alias="X-Tenant-User-Email"),
) -> Optional[TenantContext]:
    """
    Extracts authoritative TenantContext if an authenticated session is present, else None.
    Client-supplied X-Tenant-* headers are unconditionally ignored in both dev and prod.
    """
    if not auth_user:
        return None
    return TenantContext(
        org_id=auth_user.org_id,
        user_id=auth_user.user_id,
        user_role=auth_user.role,
        user_email=auth_user.email,
        is_authenticated=True
    )

# ==============================================================================
# ENDPOINT 2: POST /api/audit/construction
# ==============================================================================
@app.post("/api/audit/construction", response_model=ConstructionAuditResponse)
async def audit_construction(
    request: ConstructionAuditRequest,
    tenant_context: Optional[TenantContext] = Depends(get_optional_tenant_context)
):
    """
    Executes commercial construction risk & contract audit across 4 workflows:
    - subcontract_tender (Pre-bid audit, pay-if-paid, LD caps, contra-charges, escalation)
    - change_order (Variation claims, unpriced RFI extra scope, OH&P markup, EOT rights)
    - coi_compliance (ACORD / broker policies, limits, endorsements, site clearance verdict)
    - pay_application (Text-based SOV billing, retention compliance, lien waiver check)
    """
    standard = request.contract_standard or "Bespoke"
    if request.playbook_thresholds is not None:
        thresholds = request.playbook_thresholds
    elif isinstance(tenant_context, TenantContext) and tenant_context.org_id:
        with session_scope() as session:
            saved_pb = session.query(CompanyPlaybookRecord).filter(
                CompanyPlaybookRecord.org_id == tenant_context.org_id,
                CompanyPlaybookRecord.contract_standard == standard.upper(),
                CompanyPlaybookRecord.is_active == True
            ).order_by(CompanyPlaybookRecord.version.desc()).first()
            if saved_pb:
                try:
                    pb_dict = json.loads(saved_pb.thresholds_json) if isinstance(saved_pb.thresholds_json, str) else saved_pb.thresholds_json
                    thresholds = PlaybookThresholds(**pb_dict)
                except Exception as _pb_err:
                    logger.warning("Failed to parse saved playbook thresholds for org %s: %s", tenant_context.org_id, _pb_err)
                    thresholds = PlaybookThresholds()
            else:
                preset = PLAYBOOK_PRESETS.get(standard.upper())
                if preset:
                    preset_dict = {k: v for k, v in preset.items() if k in PlaybookThresholds.model_fields}
                    thresholds = PlaybookThresholds(**preset_dict)
                else:
                    thresholds = PlaybookThresholds()
    else:
        preset = PLAYBOOK_PRESETS.get(standard.upper())
        if preset:
            preset_dict = {k: v for k, v in preset.items() if k in PlaybookThresholds.model_fields}
            thresholds = PlaybookThresholds(**preset_dict)
        else:
            thresholds = PlaybookThresholds()

    currency = request.currency or thresholds.currency or "USD"
    text = request.document_text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="document_text cannot be empty.")
    if "\x00" in text:
        raise HTTPException(status_code=400, detail="Invalid text: binary null bytes detected.")

    # 1. Attempt Gemini 1.5/2.0 API call if GEMINI_API_KEY is configured
    gemini_key = os.environ.get("GEMINI_API_KEY")
    rag_summary = None
    gemini_fault_reason = None
    if gemini_key and not gemini_key.startswith("your_") and len(gemini_key) > 10:
        try:
            import requests

            # --- RAG SEMANTIC RETRIEVAL STEP ---
            # Segment contract into clauses, embed with gemini-embedding-001, search via FAISS / NumPy fallback
            rag_summary = retrieve_top_contract_clauses(text, api_key=gemini_key)

            system_prompt = f"""You are ContractOps, an elite commercial construction contracts director and chief estimator.
Analyze the provided document for the workflow: {request.doc_type} under {standard} contract rules in {currency}.

Evidence Integrity Rules (CRITICAL):
- Every finding's verbatim_excerpt MUST be an exact verbatim substring present in the uploaded document.
- Never invent, truncate with ellipsis, or paraphrase a quote.
- If a required rule is violated due to an omitted or missing provision (e.g. no price escalation clause, missing lien waiver, missing waiver of subrogation), you MUST set is_omission: true, evidence_status: 'POTENTIAL_OMISSION', and verbatim_excerpt: null.
- suggested_redline must strictly contain proposed replacement/strike-through wording, never represented as original text.
Voice rule: Write in plain, direct commercial construction language. Avoid AI buzzwords like 'delve', 'comprehensive', 'mitigate', or 'leverage'.
Return ONLY valid JSON adhering strictly to this schema:
{{
  "audit_id": "AUDIT-{request.doc_type.upper()}-001",
  "doc_type": "{request.doc_type}",
  "currency": "{currency}",
  "contract_standard": "{standard}",
  "project_reference": "{request.project_reference}",
  "audit_timestamp": "{datetime.utcnow().isoformat()}Z",
  "overall_risk_score": 75,
  "risk_grade": "CRITICAL_RISK (D)",
  "compliance_status": "REJECTED_NON_COMPLIANT",
  "site_clearance_verdict": "Hold Mobilization",
  "executive_summary": "Plain commercial director summary...",
  "workflow_metrics": {{}},
  "findings": [
    {{
      "finding_id": "FINDING-01",
      "category": "PAY_WHEN_PAID",
      "severity": "CRITICAL",
      "issue_title": "Issue title",
      "verbatim_excerpt": "Quote from text",
      "page_number": 1,
      "clause_reference": "Article 4.1",
      "is_omission": false,
      "evidence_status": "VERIFIED_EXCERPT",
      "commercial_impact": "Financial impact in direct trade terms...",
      "policy_or_threshold_breached": "Rule breached...",
      "recommended_action": "Action to take...",
      "suggested_redline": "STRIKE: ... INSERT: ..."
    }}
  ],
  "mandatory_action_items": ["Action 1", "Action 2"]
}}
"""
            gemini_model = get_gemini_model()
            endpoint_url = f"https://generativelanguage.googleapis.com/v1beta/models/{gemini_model}:generateContent"
            headers = {
                "x-goog-api-key": gemini_key,
                "Content-Type": "application/json"
            }
            untrusted_data_prompt = build_audit_prompt_data(rag_summary, text, request.baseline_scope_text)
            payload = {
                "system_instruction": {
                    "parts": [
                        {"text": system_prompt}
                    ]
                },
                "contents": [
                    {
                        "parts": [
                            {"text": untrusted_data_prompt}
                        ]
                    }
                ],
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "temperature": 0.2
                }
            }
            gemini_timeout = float(os.environ.get("GEMINI_TIMEOUT_SECONDS", 10.0))
            try:
                res = requests.post(endpoint_url, json=payload, headers=headers, timeout=gemini_timeout)
            except TypeError:
                res = requests.post(f"{endpoint_url}?key={gemini_key}", json=payload, timeout=gemini_timeout)
            if res.status_code == 200:
                raw_json = res.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                data = json.loads(raw_json)
                data["currency"] = currency
                data["contract_standard"] = standard

                # Add RAG telemetry into workflow_metrics
                data["workflow_metrics"] = data.get("workflow_metrics") or {}
                data["workflow_metrics"]["analysis_status"] = "FULL_AI_AND_RAG"
                if rag_summary:
                    data["workflow_metrics"]["rag_retrieval_active"] = rag_summary.get("retrieval_active", False)
                    data["workflow_metrics"]["rag_chunks_indexed"] = rag_summary.get("total_chunks_indexed", 0)
                    data["workflow_metrics"]["rag_embedding_model"] = GEMINI_EMBEDDING_MODEL

                # Validate evidence integrity for every finding returned by Gemini
                page_map = build_page_map_from_text(text)
                verified_findings = []
                for f in data.get("findings", []):
                    f_dict = f if isinstance(f, dict) else f.dict()
                    cleaned_f = verify_and_anchor_evidence(f_dict, text, page_map)
                    verified_findings.append(AuditFinding(**cleaned_f))
                data["findings"] = verified_findings

                res_obj = ConstructionAuditResponse(**data)
                if isinstance(tenant_context, TenantContext):
                    try:
                        save_audit_record(tenant_context, res_obj.model_dump() if hasattr(res_obj, "model_dump") else res_obj.dict())
                    except Exception as _persist_err:
                        logger.warning("Failed to persist Gemini audit for tenant %s: %s", tenant_context.org_id, _persist_err)
                return res_obj
            else:
                gemini_fault_reason = f"HTTP_{res.status_code}"
                logger.warning("Gemini returned non-200 status (%d). Falling back to deterministic engine.", res.status_code)
        except Exception as e:
            gemini_fault_reason = type(e).__name__
            safe_err = mask_secret(str(e))
            logger.warning("Gemini API call bypassed (%s). Using deterministic commercial engine.", safe_err)

    # 2. Deterministic commercial construction domain engines
    if request.doc_type == "subcontract_tender":
        audit_res = audit_subcontract_tender_engine(text, request.project_reference, currency, standard, thresholds)
    elif request.doc_type == "change_order":
        audit_res = audit_change_order_engine(text, request.baseline_scope_text, request.project_reference, currency, standard, thresholds)
    elif request.doc_type == "coi_compliance":
        audit_res = audit_coi_compliance_engine(text, request.project_reference, currency, standard, thresholds)
    elif request.doc_type == "pay_application":
        audit_res = audit_pay_app_text_engine(text, request.project_reference, currency, standard, thresholds)
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported document workflow: {request.doc_type}")

    # Flag limited-analysis status when AI call was attempted/bypassed
    if gemini_key and not gemini_key.startswith("your_"):
        audit_res.workflow_metrics["analysis_status"] = "LIMITED_ANALYSIS"
        audit_res.workflow_metrics["ai_fallback_active"] = True
        if gemini_fault_reason:
            audit_res.workflow_metrics["fault_reason"] = gemini_fault_reason

    if isinstance(tenant_context, TenantContext):
        try:
            save_audit_record(tenant_context, audit_res.model_dump() if hasattr(audit_res, "model_dump") else audit_res.dict())
        except Exception as _persist_err:
            logger.warning("Failed to persist deterministic audit for tenant %s: %s", tenant_context.org_id, _persist_err)

    return audit_res

# ==============================================================================
# ENDPOINT 3: POST /api/audit/pay-app
# ==============================================================================
@app.post("/api/audit/pay-app", response_model=PayAppAuditResponse)
async def audit_pay_application_endpoint(request: PayAppAuditRequest):
    """
    Executes in-memory DuckDB SQL queries to audit Schedule of Values (SOV) / BOQ line items:
    - Line-item overbilling detection in specified currency
    - Front-loaded billing detection
    - Retention / Retainage withholding math
    - Conditional progress lien waiver / statutory declaration verification
    """
    if not request.sov_line_items:
        raise HTTPException(status_code=400, detail="sov_line_items list cannot be empty.")
    try:
        return execute_duckdb_sov_audit(request)
    except Exception as e:
        logger.error("DuckDB SOV audit failure: %s", e)
        raise HTTPException(status_code=500, detail=f"DuckDB SQL audit error: {sanitize_error_detail(e)}")

# ==============================================================================
# ENDPOINT 4: POST /api/negotiate/redline
# ==============================================================================
@app.post("/api/negotiate/redline", response_model=NegotiateRedlineResponse)
async def negotiate_redline_endpoint(request: NegotiateRedlineRequest):
    """
    Generates contract-ready redlined replacement clauses, fallback positions,
    and a structured pushback email written in the authentic voice of a Commercial Director.
    """
    if not request.flagged_findings:
        raise HTTPException(status_code=400, detail="flagged_findings list cannot be empty.")
    try:
        return generate_negotiation_redlines(request)
    except Exception as e:
        logger.error("Negotiation redline generation error: %s", e)
        raise HTTPException(status_code=500, detail=f"Redline generation error: {sanitize_error_detail(e)}")

# ==============================================================================
# SECURE DOCUMENT TEXT EXTRACTION
# ==============================================================================
MAX_EXTRACTED_CHARS = 500_000

def extract_document_text(contents: bytes, ext: str, max_chars: int = MAX_EXTRACTED_CHARS) -> str:
    """
    Safely extracts plain text from validated document bytes (.pdf, .docx, .txt, .csv).
    Guarantees:
    - Encrypted PDF documents are rejected with HTTP 400.
    - Corrupted PDF/DOCX documents raise CorruptedFileError (HTTP 400).
    - Scanned/image-only PDFs (no extractable text) return HTTP 422 with honest error (no OCR claims).
    - DOCX files are checked for zip safety, word/document.xml presence, XML size limits (20MB),
      and XXE payloads (rejects <!DOCTYPE and <!ENTITY with CorruptedFileError).
    - Empty DOCX files return HTTP 422.
    - Text documents (.txt, .csv) are decoded with UTF-8 / Latin-1 fallback. Empty files return HTTP 422.
    - Non-text formats (.xlsx) return empty string without error.
    - Extracted character count is strictly enforced (PayloadTooLargeError / HTTP 413 if > max_chars).
    """
    clean_ext = ext.lower().strip()
    extracted_text = ""

    if clean_ext == ".pdf":
        try:
            import pypdf
            pdf_reader = pypdf.PdfReader(io.BytesIO(contents))
        except Exception as e:
            raise CorruptedFileError(f"Corrupted PDF file: unable to parse PDF structure: {sanitize_error_detail(e)}")

        if getattr(pdf_reader, "is_encrypted", False):
            raise HTTPException(
                status_code=400,
                detail="Encrypted PDF documents are not supported. Please remove password protection."
            )

        try:
            page_texts = []
            for page in pdf_reader.pages:
                text = page.extract_text() or ""
                page_texts.append(text)
            extracted_text = "\n\n".join(page_texts).strip()
        except HTTPException:
            raise
        except Exception as e:
            raise CorruptedFileError(f"PDF parsing error: {sanitize_error_detail(e)}")

        if not extracted_text:
            raise HTTPException(
                status_code=422,
                detail="Scanned or image-only PDF detected. OCR is not supported; please upload a text-based PDF, DOCX, or TXT file."
            )

    elif clean_ext == ".docx":
        try:
            import xml.etree.ElementTree as ET
            with zipfile.ZipFile(io.BytesIO(contents)) as z:
                _validate_zip_archive_safety(z)
                if "word/document.xml" not in z.namelist():
                    raise UnsupportedMediaTypeError("Invalid DOCX file: missing required 'word/document.xml'.")
                info = z.getinfo("word/document.xml")
                if info.file_size > 20 * 1024 * 1024:
                    raise PayloadTooLargeError("DOCX document XML exceeds maximum permissible size of 20 MB.")
                xml_content = z.read("word/document.xml")
                if b"<!DOCTYPE" in xml_content or b"<!ENTITY" in xml_content:
                    raise CorruptedFileError("DOCX XML contains disallowed external entities or DOCTYPE declarations.")
                tree = ET.fromstring(xml_content)
                paragraphs = []
                for elem in tree.iter():
                    if elem.tag.endswith('}p') or elem.tag == 'p':
                        p_text = "".join(elem.itertext()).strip()
                        if p_text:
                            paragraphs.append(p_text)
                extracted_text = "\n\n".join(paragraphs).strip()
        except (PayloadTooLargeError, UnsupportedMediaTypeError, CorruptedFileError, HTTPException):
            raise
        except zipfile.BadZipFile:
            raise CorruptedFileError("Corrupted DOCX file: unable to read ZIP archive structure.")
        except ET.ParseError as e:
            raise CorruptedFileError(f"Corrupted DOCX XML structure: {sanitize_error_detail(e)}")
        except Exception as e:
            raise CorruptedFileError(f"DOCX extraction error: {sanitize_error_detail(e)}")

        if not extracted_text:
            raise HTTPException(
                status_code=422,
                detail="DOCX file contains no readable text paragraphs."
            )

    elif clean_ext in [".txt", ".csv"]:
        try:
            extracted_text = contents.decode("utf-8").strip()
        except UnicodeDecodeError:
            extracted_text = contents.decode("latin-1", errors="replace").strip()

        if not extracted_text:
            raise HTTPException(
                status_code=422,
                detail="Text document contains no readable text content."
            )

    elif clean_ext == ".xlsx":
        extracted_text = ""

    else:
        raise UnsupportedMediaTypeError(f"Document type '{clean_ext}' cannot be parsed for contract text.")

    if len(extracted_text) > max_chars:
        raise PayloadTooLargeError(
            f"Extracted document text length ({len(extracted_text):,} characters) exceeds maximum safety limit of {max_chars:,} characters."
        )

    return extracted_text

# ==============================================================================
# LEGACY ENDPOINTS (FOR BACKWARD COMPATIBILITY)
# ==============================================================================
@app.post("/api/audit-contract", response_model=ContractAuditResponse)
async def audit_contract(
    file: Optional[UploadFile] = File(None),
    project_reference: Optional[str] = Form("Commercial Solar Subcontract Bid"),
    contract_text_override: Optional[str] = Form(None)
):
    """Legacy endpoint: audits commercial subcontract PDF or raw text."""
    extracted_text = ""
    total_pages = 1

    if file and file.filename:
        contents = await file.read()
        validation = validate_uploaded_file(contents, file.filename)
        ext = validation["extension"]
        extracted_text = extract_document_text(contents, ext)
        total_pages = max(1, len(extracted_text) // 2500)
    elif contract_text_override and len(contract_text_override.strip()) > 50:
        if "\x00" in contract_text_override:
            raise HTTPException(status_code=400, detail="Invalid contract text: binary null bytes detected.")
        extracted_text = contract_text_override.strip()
        total_pages = max(1, len(extracted_text) // 2500)
    else:
        extracted_text = """
        ARTICLE 8: PAYMENT AND RETAINAGE
        8.2 Retainage: Contractor shall withhold ten percent (10%) retainage.
        8.3 Pay-When-Paid: Receipt of payment from Owner is express condition precedent to payment.
        ARTICLE 14: LIQUIDATED DAMAGES
        14.3 Liquidated Damages: $5,000 per calendar day uncapped without limitation.
        ARTICLE 17: INDEMNIFICATION
        17.1 Broad Form: Subcontractor indemnifies Contractor regardless of Contractor's contributory negligence.
        """
        total_pages = 2

    if not extracted_text.strip():
        extracted_text = """
        ARTICLE 8: PAYMENT AND RETAINAGE
        8.2 Retainage: Contractor shall withhold ten percent (10%) retainage.
        8.3 Pay-When-Paid: Receipt of payment from Owner is express condition precedent to payment.
        ARTICLE 14: LIQUIDATED DAMAGES
        14.3 Liquidated Damages: $5,000 per calendar day uncapped without limitation.
        ARTICLE 17: INDEMNIFICATION
        17.1 Broad Form: Subcontractor indemnifies Contractor regardless of Contractor's contributory negligence.
        """
        total_pages = max(1, total_pages)

    chunks = [c.strip() for c in re.split(r'\n(?=[A-Z0-9\s]{4,30}:|\bARTICLE\b|\bCLAUSE\b)', extracted_text) if len(c.strip()) > 60]
    if not chunks:
        chunks = [extracted_text[i:i+1000].strip() for i in range(0, len(extracted_text), 800) if extracted_text[i:i+1000].strip()]
    if not chunks:
        chunks = [extracted_text.strip()] if extracted_text.strip() else ["General commercial contract terms and conditions."]

    faiss_index, dim, vocab = create_faiss_index_from_chunks(chunks)
    audit_res = audit_subcontract_tender_engine(extracted_text, project_reference or "Commercial Subcontract Bid", "USD", "Bespoke", PlaybookThresholds())
    
    red_flags: List[RedFlagClause] = []
    for f in audit_res.findings:
        red_flags.append(RedFlagClause(
            clause_id=f.finding_id,
            clause_title=f.issue_title,
            risk_category=f.category,
            severity=f.severity,
            verbatim_excerpt=f.verbatim_excerpt or "",
            commercial_risk_analysis=f.commercial_impact,
            estimated_financial_exposure="Significant direct financial exposure",
            recommended_redline=f.suggested_redline or "Standard commercial strike-through required"
        ))

    missing_gaps: List[MissingScopeGap] = [
        MissingScopeGap(
            gap_id="GAP-01",
            trade_discipline="Solar Electrical / Subcontract Scope",
            missing_scope_title="Utility Interconnection Boundary & Differing Site Conditions",
            severity="CRITICAL",
            exposure_rationale="Omission of subsurface rock disclaimer shifts excavation risks to subcontractor.",
            contractual_qualification_fix="Insert Exhibit B rock refusal qualification at $85/hole."
        ),
        MissingScopeGap(
            gap_id="GAP-02",
            trade_discipline="Commodity Procurement",
            missing_scope_title="Material Price Escalation Protection",
            severity="HIGH",
            exposure_rationale="Fixed price tender without index protection absorbs 100% of commodity spikes.",
            contractual_qualification_fix="Add COMEX index adjustment rider for copper and structural steel."
        )
    ]

    return ContractAuditResponse(
        project_reference=project_reference or "Commercial Solar Subcontract Bid",
        audit_timestamp=datetime.utcnow().isoformat() + "Z",
        total_pages_scanned=total_pages,
        faiss_chunks_indexed=len(chunks),
        overall_contract_risk_score=audit_res.overall_risk_score,
        commercial_exposure_grade=audit_res.risk_grade,
        liquidated_damages_daily_exposure="$5,000 / calendar day (Uncapped)",
        pay_when_paid_traps_detected=1 if audit_res.workflow_metrics.get("pay_if_paid_detected") else 0,
        uncapped_liability_detected=audit_res.workflow_metrics.get("broad_form_indemnity_detected", True),
        executive_commercial_summary=audit_res.executive_summary,
        red_flag_clauses=red_flags,
        missing_scope_gaps=missing_gaps,
        negotiation_priority_matrix=[
            {"priority": 1, "issue": "Strike Pay-If-Paid condition precedent", "negotiation_leverage": "HIGH", "action": "Mandatory redline"},
            {"priority": 2, "issue": "Cap Liquidated Damages at 10%", "negotiation_leverage": "VERY_HIGH", "action": "Standard industry concession"}
        ]
    )

@app.post("/api/margin-check", response_model=MarginCheckResponse)
async def check_margins(request: MarginCheckRequest):
    """Legacy endpoint: checks tender line items against DuckDB rate cards."""
    conn = get_duckdb_conn()
    evaluated_items: List[EvaluatedLineItem] = []
    total_tender_value = 0.0
    total_baseline_value = 0.0
    underpriced_count = 0
    recommendations: List[str] = []

    for item in request.line_items:
        row = None
        if item.item_code:
            row = conn.execute(
                "SELECT item_code, trade_discipline, minimum_acceptable_rate, baseline_cost_rate, prevailing_market_rate, risk_notes FROM subcontractor_rate_card WHERE item_code = ?",
                [item.item_code]
            ).fetchone()

        if not row:
            search_pattern = f"%{item.trade_discipline.split()[0]}%" if item.trade_discipline else "%"
            row = conn.execute(
                "SELECT item_code, trade_discipline, minimum_acceptable_rate, baseline_cost_rate, prevailing_market_rate, risk_notes FROM subcontractor_rate_card WHERE trade_discipline LIKE ? OR scope_description LIKE ? LIMIT 1",
                [search_pattern, f"%{item.scope_description.split()[0]}%"]
            ).fetchone()

        if row:
            code, disc, min_rate, baseline_rate, prev_rate, risk_notes = row
        else:
            baseline_rate = item.tender_unit_rate * 1.15
            min_rate = item.tender_unit_rate * 0.95
            code = item.item_code or "CUSTOM-LINE-ITEM"
            risk_notes = "Evaluated against 15% procurement labor/overhead index."

        tender_rate = float(item.tender_unit_rate)
        quantity = float(item.estimated_quantity)
        
        item_tender_total = tender_rate * quantity
        item_baseline_total = baseline_rate * quantity
        
        total_tender_value += item_tender_total
        total_baseline_value += item_baseline_total
        
        variance_pct = ((tender_rate - baseline_rate) / baseline_rate) * 100.0 if baseline_rate > 0 else 0.0
        shortfall = max(0.0, item_baseline_total - item_tender_total)
        
        if variance_pct < -15.0:
            classification = "CRITICAL_DEFICIT"
            underpriced_count += 1
            rec = f"Critical shortfall on {item.scope_description}: Unit rate ${tender_rate:.2f} is {abs(variance_pct):.1f}% below baseline cost (${baseline_rate:.2f})."
        elif variance_pct < -5.0:
            classification = "MARGIN_COMPRESSION"
            underpriced_count += 1
            rec = f"Compressed margin on {item.scope_description}: Rate ${tender_rate:.2f} leaves zero contingency."
        elif variance_pct <= 5.0:
            classification = "COMMERCIALLY_VIABLE"
            rec = f"Rate is in line with standard procurement baseline (${baseline_rate:.2f})."
        else:
            classification = "PROFIT_SURPLUS"
            rec = f"Rate provides healthy commercial margin (+{variance_pct:.1f}% above baseline)."

        if classification in ["CRITICAL_DEFICIT", "MARGIN_COMPRESSION"]:
            recommendations.append(rec)

        evaluated_items.append(EvaluatedLineItem(
            item_code=code,
            trade_discipline=item.trade_discipline,
            scope_description=item.scope_description,
            unit_of_measure=item.unit_of_measure,
            estimated_quantity=quantity,
            tender_unit_rate=tender_rate,
            baseline_cost_rate=baseline_rate,
            minimum_acceptable_rate=min_rate,
            variance_percentage=round(variance_pct, 2),
            total_tender_cost=round(item_tender_total, 2),
            total_baseline_cost=round(item_baseline_total, 2),
            margin_exposure_shortfall=round(shortfall, 2),
            risk_classification=classification,
            procurement_recommendation=rec
        ))

    conn.close()

    net_variance_amount = total_tender_value - total_baseline_value
    net_variance_pct = ((total_tender_value - total_baseline_value) / total_baseline_value) * 100.0 if total_baseline_value > 0 else 0.0
    overall_health = "AT_RISK" if net_variance_pct < -10.0 else "COMPRESSED" if net_variance_pct < 0.0 else "HEALTHY"

    return MarginCheckResponse(
        project_name=request.project_name or "Commercial Solar Subcontract Tender",
        total_tender_contract_value=round(total_tender_value, 2),
        total_baseline_cost_requirement=round(total_baseline_value, 2),
        net_margin_variance_amount=round(net_variance_amount, 2),
        net_margin_variance_percentage=round(net_variance_pct, 2),
        overall_tender_margin_health=overall_health,
        items_analyzed_count=len(evaluated_items),
        underpriced_items_count=underpriced_count,
        evaluated_items=evaluated_items,
        commercial_recommendations=recommendations or ["All tendered line item rates meet or exceed baseline subcontractor cost metrics."]
    )

@app.post("/api/send-brief", response_model=SendBriefResponse)
async def send_executive_brief(
    request: SendBriefRequest,
    raw_request: Request = None,
    auth_user: Optional[AuthenticatedUser] = Depends(get_current_user_optional)
):
    """
    Dispatches a formatted executive risk brief via Resend API or simulated mode.
    MAKER-CHECKER GOVERNANCE GATE:
    - Blocks dispatch while Critical or High risk findings remain unresolved without persisted Director Sign-Off.
    - Maker cannot approve their own action (independent checker required).
    - Persists sign-off and dispatch events in the governance audit trail.
    - Uses dialect-safe database transactions to prevent approval/dispatch race conditions.
    """
    # Enforce mandatory authentication for all HTTP client requests
    is_http_call = raw_request is not None and hasattr(raw_request, "headers")
    if is_http_call:
        if not auth_user:
            raise HTTPException(
                status_code=401,
                detail="Authentication required: Please sign in with a verified session to dispatch executive briefs."
            )

    if is_production_mode() and not auth_user:
        raise HTTPException(
            status_code=401,
            detail="Authentication required: Production dispatch requires an active authenticated session."
        )

    audit = None
    if isinstance(auth_user, AuthenticatedUser):
        with session_scope() as session:
            if request.audit_id:
                audit = session.query(AuditRecord).filter(
                    AuditRecord.audit_id == request.audit_id,
                    AuditRecord.org_id == auth_user.org_id
                ).first()
                if not audit:
                    raise HTTPException(
                        status_code=404,
                        detail=f"Audit {request.audit_id} not found in your organization."
                    )
            else:
                audit = session.query(AuditRecord).filter(
                    AuditRecord.org_id == auth_user.org_id,
                    AuditRecord.project_reference == request.project_name
                ).order_by(AuditRecord.created_at.desc()).first()

            has_critical_or_high = False
            if audit:
                has_critical_or_high = any(f.severity in ("CRITICAL", "HIGH") for f in audit.findings)
            if not has_critical_or_high:
                has_critical_or_high = (request.critical_red_flags_count > 0 or request.high_priority_gaps_count > 0)
                if not has_critical_or_high:
                    has_critical_or_high = any(
                        rf.get("severity") in ("CRITICAL", "HIGH") or "CRITICAL" in str(rf.get("clause_id", ""))
                        for rf in request.red_flags
                    )

            if has_critical_or_high:
                if not audit:
                    raise HTTPException(
                        status_code=403,
                        detail="Dispatch blocked: Executive brief contains Critical or High risk items but has no registered audit record in this organization."
                    )

                latest_signoff = session.query(GovernanceSignoffRecord).filter(
                    GovernanceSignoffRecord.audit_id == audit.audit_id,
                    GovernanceSignoffRecord.org_id == auth_user.org_id,
                    GovernanceSignoffRecord.role == "commercial_director"
                ).order_by(
                    GovernanceSignoffRecord.signed_at.desc(),
                    GovernanceSignoffRecord.id.desc()
                ).first()

                if not latest_signoff or latest_signoff.verdict != "APPROVED":
                    raise HTTPException(
                        status_code=403,
                        detail="Dispatch blocked: Unresolved Critical or High risk findings require independent Commercial Director sign-off (latest Commercial Director sign-off verdict to be APPROVED before dispatch)."
                    )

                if audit.created_by_user_id and latest_signoff.user_id == audit.created_by_user_id:
                    raise HTTPException(
                        status_code=403,
                        detail="Dispatch blocked: Maker cannot approve their own audit. Independent Commercial Director sign-off required."
                    )

    flags = request.red_flags
    if not flags and request.top_findings:
        flags = [
            {
                "clause_id": tf.get("category", "Finding"),
                "clause_title": tf.get("category", "Commercial Term"),
                "commercial_risk_analysis": tf.get("impact", ""),
                "recommended_redline": tf.get("action", "")
            }
            for tf in request.top_findings
        ]

    red_flag_rows = "".join([
        f"<tr style='border-bottom: 1px solid #e2e8f0;'>"
        f"<td style='padding: 10px; font-weight: bold; color: #b91c1c;'>{html.escape(str(rf.get('clause_id', 'Clause')))}</td>"
        f"<td style='padding: 10px; font-weight: 600;'>{html.escape(str(rf.get('clause_title', '')))}</td>"
        f"<td style='padding: 10px; font-size: 13px;'>{html.escape(str(rf.get('commercial_risk_analysis', '')))}</td>"
        f"<td style='padding: 10px; font-size: 12px; font-family: monospace; background-color: #f8fafc;'>{html.escape(str(rf.get('recommended_redline', '')))}</td>"
        f"</tr>"
        for rf in flags
    ])

    safe_project = html.escape(str(request.project_name))
    safe_score = html.escape(str(request.contract_risk_score))
    safe_grade = html.escape(str(request.commercial_grade))
    safe_summary = html.escape(str(request.executive_summary))

    brief_subject = request.subject or f"[ContractOps Audit Brief] - {request.project_name} Risk Assessment"

    html_content = f"""
    <!DOCTYPE html>
    <html>
    <body style="font-family: sans-serif; background-color: #f1f5f9; padding: 24px;">
        <div style="max-width: 680px; margin: 0 auto; background-color: #ffffff; border-radius: 8px; border: 1px solid #cbd5e1; overflow: hidden;">
            <div style="background-color: #0f172a; padding: 20px 28px;">
                <h1 style="color: #ffffff; margin: 0; font-size: 20px;">ContractOps Executive Risk Brief</h1>
                <p style="color: #94a3b8; margin: 4px 0 0 0; font-size: 14px;">Project: {safe_project}</p>
            </div>
            <div style="padding: 20px 28px;">
                <p><strong>Risk Score:</strong> {safe_score}/100 ({safe_grade})</p>
                <p>{safe_summary}</p>
                <table style="width: 100%; border-collapse: collapse; font-size: 13px;">
                    <thead><tr style="background-color: #f1f5f9;"><th style="padding: 8px;">Clause</th><th style="padding: 8px;">Issue</th><th style="padding: 8px;">Impact</th><th style="padding: 8px;">Redline</th></tr></thead>
                    <tbody>{red_flag_rows}</tbody>
                </table>
            </div>
        </div>
    </body>
    </html>
    """

    from_email = os.environ.get("RESEND_FROM_EMAIL", "ContractOps Alerts <onboarding@resend.dev>").strip()
    if "\r" in from_email or "\n" in from_email:
        raise HTTPException(status_code=400, detail="Invalid RESEND_FROM_EMAIL: CRLF injection detected.")

    delivery_id = None
    resend_api_key = os.environ.get("RESEND_API_KEY")
    if resend_api_key and resend_api_key != "your_resend_api_key_here":
        try:
            import resend
            resend.api_key = resend_api_key
            r = resend.Emails.send({
                "from": from_email,
                "to": [request.recipient_email],
                "subject": brief_subject,
                "html": html_content
            })
            delivery_id = str(r.get("id", uuid.uuid4().hex))
            status_str = "SENT"
            simulated_flag = False
            msg = f"Executive risk brief dispatched to {request.recipient_email}"
        except HTTPException:
            raise
        except Exception as e:
            logger.error("Resend delivery failed: %s", e)
            if isinstance(auth_user, AuthenticatedUser):
                log_governance_audit_event(
                    org_id=auth_user.org_id,
                    actor_id=auth_user.user_id,
                    actor_role=auth_user.role,
                    action="DISPATCH_FAILED",
                    audit_id=request.audit_id,
                    details={
                        "recipient": request.recipient_email,
                        "project_name": request.project_name,
                        "error": sanitize_error_detail(e),
                        "status": "DISPATCH_FAILED"
                    }
                )
            raise HTTPException(
                status_code=502,
                detail=f"Executive brief delivery failed: {sanitize_error_detail(e)}"
            )

    if not delivery_id:
        delivery_id = f"sim_{uuid.uuid4().hex[:12]}"
        status_str = "SIMULATED"
        simulated_flag = True
        msg = f"Executive risk brief generated in simulated dispatch mode for {request.recipient_email}."

    # Make.com Outbound Webhook Integration
    make_body = request.body or request.executive_summary
    make_standard = request.contract_standard or (audit.contract_standard if audit else "AIA Document Series")
    actor_role = auth_user.role if isinstance(auth_user, AuthenticatedUser) else "commercial_director"

    make_payload = {
        "recipient_email": request.recipient_email,
        "subject": brief_subject,
        "body": make_body,
        "project_name": request.project_name,
        "contract_standard": make_standard,
        "dispatched_by_role": actor_role,
        "audit_id": request.audit_id or (audit.audit_id if audit else None),
        "dispatched_at": datetime.utcnow().isoformat(),
    }

    webhook_dispatched, delivery_status = await dispatch_make_transmittal_webhook(make_payload)

    if isinstance(auth_user, AuthenticatedUser):
        log_governance_audit_event(
            org_id=auth_user.org_id,
            actor_id=auth_user.user_id,
            actor_role=auth_user.role,
            action="BRIEF_DISPATCHED",
            audit_id=request.audit_id,
            details={
                "recipient": request.recipient_email,
                "project_name": request.project_name,
                "contract_risk_score": request.contract_risk_score,
                "commercial_grade": request.commercial_grade,
                "delivery_id": delivery_id,
                "webhook_dispatched": webhook_dispatched,
                "delivery_status": delivery_status,
            }
        )

    return SendBriefResponse(
        status=status_str,
        message=msg,
        delivery_id=delivery_id,
        recipient=request.recipient_email,
        simulated=simulated_flag,
        html_preview=html_content,
        webhook_dispatched=webhook_dispatched,
        delivery_status=delivery_status,
    )

@app.get("/api/rate-card/baseline")
async def get_baseline_rate_card():
    """Returns the DuckDB baseline rate card benchmarks."""
    conn = get_duckdb_conn()
    rows = conn.execute("""
        SELECT item_code, trade_discipline, scope_description, unit_of_measure,
               minimum_acceptable_rate, baseline_cost_rate, prevailing_market_rate, risk_notes
        FROM subcontractor_rate_card
        ORDER BY item_code
    """).fetchall()
    conn.close()

    cards = [{
        "item_code": r[0],
        "trade_discipline": r[1],
        "scope_description": r[2],
        "unit_of_measure": r[3],
        "minimum_acceptable_rate": r[4],
        "baseline_cost_rate": r[5],
        "prevailing_market_rate": r[6],
        "risk_notes": r[7]
    } for r in rows]
    return {"total_benchmark_items": len(cards), "rate_cards": cards}

# ==============================================================================
# STAGE 3: MULTI-TENANT PERSISTENCE & GOVERNANCE ENDPOINTS
# ==============================================================================

class GovernanceSignoffRequest(BaseModel):
    verdict: str = Field(..., description="APPROVED, REJECTED, or CHANGES_REQUESTED")
    notes: Optional[str] = None

@app.get("/api/tenant/status")
async def tenant_status_endpoint():
    """Returns the operational status of server-enforced tenant persistence."""
    return get_tenant_isolation_status()

@app.get("/api/tenant/audits")
async def list_tenant_audits(
    doc_type: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    tenant_context: Optional[TenantContext] = Depends(get_tenant_context_dependency)
):
    """Lists audit summaries strictly within the tenant's organizational boundary."""
    if not tenant_context:
        raise HTTPException(status_code=401, detail="X-Tenant-Org-ID header required.")
    return list_audit_records(tenant_context, doc_type=doc_type, limit=limit)

@app.get("/api/tenant/audits/{audit_id}")
async def get_tenant_audit(
    audit_id: str,
    tenant_context: Optional[TenantContext] = Depends(get_tenant_context_dependency)
):
    """Retrieves an audit and its findings strictly within the tenant boundary."""
    if not tenant_context:
        raise HTTPException(status_code=401, detail="X-Tenant-Org-ID header required.")
    try:
        audit = get_audit_record(tenant_context, audit_id)
        if not audit:
            raise HTTPException(status_code=404, detail=f"Audit {audit_id} not found.")
        return audit
    except TenantAccessDeniedError as e:
        raise HTTPException(status_code=403, detail=str(e))

@app.delete("/api/tenant/audits/{audit_id}")
async def delete_tenant_audit(
    audit_id: str,
    tenant_context: Optional[TenantContext] = Depends(get_tenant_context_dependency)
):
    """Deletes an audit record strictly within the caller's tenant boundary."""
    if not tenant_context:
        raise HTTPException(status_code=401, detail="X-Tenant-Org-ID header required.")
    try:
        deleted = delete_audit_record(tenant_context, audit_id)
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Audit {audit_id} not found.")
        return {"status": "DELETED", "audit_id": audit_id}
    except TenantAccessDeniedError as e:
        raise HTTPException(status_code=403, detail=str(e))

@app.post("/api/tenant/audits/{audit_id}/signoff")
async def signoff_tenant_audit(
    audit_id: str,
    req: GovernanceSignoffRequest,
    auth_user: Optional[AuthenticatedUser] = Depends(get_current_user_optional),
    tenant_context: Optional[TenantContext] = Depends(get_tenant_context_dependency)
):
    """
    Submits a commercial Maker-Checker sign-off strictly verifying tenant ownership.
    Enforces:
    1. Authentication required (rejects forged/unverified headers with HTTP 401).
    2. Only Commercial Directors can approve audits containing Critical or High risk findings (HTTP 403).
    3. Maker cannot approve their own audit (HTTP 403).
    4. Immutable audit trail logging.
    """
    if not auth_user:
        raise HTTPException(
            status_code=401,
            detail="Authentication required: Forged or unverified actor headers are rejected."
        )

    ctx = TenantContext(
        org_id=auth_user.org_id,
        user_id=auth_user.user_id,
        user_role=auth_user.role,
        user_email=auth_user.email,
        is_authenticated=True
    )

    try:
        return submit_governance_signoff(ctx, audit_id, req.verdict, req.notes)
    except TenantAccessDeniedError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))

@app.get("/api/tenant/audits/{audit_id}/signoffs")
async def list_audit_signoffs(
    audit_id: str,
    tenant_context: Optional[TenantContext] = Depends(get_tenant_context_dependency)
):
    """Lists sign-offs for an audit strictly within the tenant boundary."""
    if not tenant_context:
        raise HTTPException(status_code=401, detail="X-Tenant-Org-ID header required.")
    try:
        return list_governance_signoffs(tenant_context, audit_id)
    except TenantAccessDeniedError as e:
        raise HTTPException(status_code=403, detail=str(e))

@app.post("/api/tenant/documents")
async def upload_tenant_document_endpoint(
    file: UploadFile = File(...),
    doc_type: Optional[str] = Form("subcontract_tender"),
    tenant_context: Optional[TenantContext] = Depends(get_tenant_context_dependency)
):
    """
    Uploads and validates a document into the private tenant-isolated secure vault.
    Validates magic bytes, file signature, and size limits before storage,
    and extracts text for supported contract formats (.pdf, .docx, .txt, .csv).
    """
    if not tenant_context:
        raise HTTPException(status_code=401, detail="X-Tenant-Org-ID header required.")

    contents = await file.read()
    validation = validate_uploaded_file(contents, file.filename)
    ext = validation["extension"]

    # Extract text from supported formats
    extracted_text = extract_document_text(contents, ext)

    doc = save_customer_document(
        context=tenant_context,
        filename=file.filename,
        doc_type=doc_type or "subcontract_tender",
        file_bytes=contents
    )

    return {
        "status": "STORED_IN_SECURE_VAULT",
        "doc_id": doc.doc_id,
        "filename": doc.filename,
        "doc_type": doc.doc_type,
        "file_size_bytes": doc.file_size_bytes,
        "sha256": doc.sha256_hash,
        "detected_mime_type": validation["detected_mime_type"],
        "created_at": doc.created_at.isoformat() if doc.created_at else None,
        "extracted_text": extracted_text,
    }

@app.get("/api/tenant/documents/{doc_id}")
async def get_tenant_document_endpoint(
    doc_id: str,
    tenant_context: Optional[TenantContext] = Depends(get_tenant_context_dependency)
):
    """Retrieves document raw bytes from private secure vault strictly verifying tenant boundary."""
    if not tenant_context:
        raise HTTPException(status_code=401, detail="X-Tenant-Org-ID header required.")
    try:
        raw_bytes = read_customer_document_bytes(tenant_context, doc_id)
        from fastapi.responses import Response
        return Response(content=raw_bytes, media_type="application/octet-stream")
    except TenantAccessDeniedError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))

@app.delete("/api/tenant/documents/{doc_id}")
async def delete_tenant_document_endpoint(
    doc_id: str,
    tenant_context: Optional[TenantContext] = Depends(get_tenant_context_dependency)
):
    """Deletes document from private vault and database strictly verifying tenant boundary."""
    if not tenant_context:
        raise HTTPException(status_code=401, detail="X-Tenant-Org-ID header required.")
    try:
        deleted = delete_customer_document(tenant_context, doc_id)
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Document {doc_id} not found.")
        return {"status": "DELETED", "doc_id": doc_id}
    except TenantAccessDeniedError as e:
        raise HTTPException(status_code=403, detail=str(e))

@app.get("/api/health")
async def health_check():
    """Health check endpoint exposing supported workflows and active engines."""
    return {
        "status": "OPERATIONAL",
        "service": "ContractOps Commercial Construction Risk & Contract Control Engine",
        "supported_workflows": [
            "subcontract_tender",
            "change_order",
            "coi_compliance",
            "pay_application"
        ],
        "supported_contract_standards": list(PLAYBOOK_PRESETS.keys()),
        "supported_currencies": list(CURRENCY_SYMBOLS.keys()),
        "duckdb_storage": get_duckdb_path(),
        "relational_storage": "OPERATIONAL",
        "tenant_isolation": get_tenant_isolation_status(),
        "security_hardened": True,
        "cors_allowed_origins": get_allowed_origins(),
        "cors_origin_regex": get_allowed_origin_regex(),
        "max_upload_size_bytes": MAX_FILE_SIZE_BYTES,
        "configured_gemini_model": get_gemini_model(),
        "gemini_embedding_model": GEMINI_EMBEDDING_MODEL,
        "gemini_api_configured": bool(os.environ.get("GEMINI_API_KEY")),
        "resend_api_configured": bool(os.environ.get("RESEND_API_KEY")),
        "make_webhook_configured": bool(get_make_transmittal_webhook_url()),
        "auth_architecture": {
            "token_cryptography": "HMAC-SHA256",
            "server_verified_sessions": True,
            "demo_auth_allowed": is_demo_auth_allowed(),
            "production_mode": is_production_mode(),
            "role_enforcement": "SERVER_ENFORCED_RBAC",
            "maker_checker_enforced": True
        },
        "endpoints": [
            "GET /api/construction/playbooks",
            "POST /api/construction/playbooks",
            "POST /api/construction/playbooks/{standard}/rollback/{version}",
            "POST /api/auth/demo-login",
            "POST /api/auth/logout",
            "POST /api/auth/rotate",
            "GET /api/auth/me",
            "POST /api/audit/construction",
            "POST /api/audit/pay-app",
            "POST /api/negotiate/redline",
            "POST /api/audit-contract",
            "POST /api/margin-check",
            "POST /api/send-brief",
            "GET /api/rate-card/baseline",
            "GET /api/tenant/status",
            "GET /api/tenant/audits",
            "POST /api/tenant/audits/{audit_id}/signoff",
            "POST /api/tenant/documents",
            "GET /api/tenant/documents/{doc_id}",
            "DELETE /api/tenant/documents/{doc_id}",
            "GET /api/health"
        ]
    }
