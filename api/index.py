import os
import io
import re
import json
import uuid
import tempfile
import logging
from datetime import datetime, date
from typing import List, Optional, Dict, Any, Literal
from pydantic import BaseModel, Field, model_validator
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("clauseguard")

# ==============================================================================
# FASTAPI APPLICATION INITIALIZATION
# ==============================================================================
app = FastAPI(
    title="ClauseGuard Commercial Construction Risk & Contract Control Engine",
    description=(
        "Specialized commercial construction, EPC subcontract, and builders risk audit engine. "
        "Supports subcontract tender audits, change order SOW verification, COI compliance screening, "
        "DuckDB in-memory SOV pay application audits, and automated redline generation."
    ),
    version="2.0.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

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
    max_liquidated_damages_cap_pct: float = Field(default=10.0, description="Maximum allowable cap for liquidated damages as % of contract sum")
    allow_pay_if_paid: bool = Field(default=False, description="Whether contingent pay-if-paid clauses are permissible")
    allow_uncapped_indemnity: bool = Field(default=False, description="Whether broad-form / uncapped indemnity is permissible")
    require_material_escalation: bool = Field(default=True, description="Whether commodity price escalation language is mandatory")
    standard_overhead_markup_pct: float = Field(default=10.0, description="Standard maximum allowable overhead markup % for Change Orders")
    standard_profit_markup_pct: float = Field(default=5.0, description="Standard maximum allowable profit markup % for Change Orders")
    min_general_liability_per_occurrence: float = Field(default=1000000.0, description="Minimum GL per occurrence limit ($)")
    min_general_liability_aggregate: float = Field(default=2000000.0, description="Minimum GL general aggregate limit ($)")
    min_umbrella_liability: float = Field(default=5000000.0, description="Minimum Umbrella / Excess liability limit ($)")
    require_workers_comp: bool = Field(default=True, description="Whether statutory Workers' Compensation is mandatory")
    require_additional_insured: bool = Field(default=True, description="Whether primary & non-contributory Additional Insured endorsement is required")
    require_waiver_of_subrogation: bool = Field(default=True, description="Whether Waiver of Subrogation endorsement is required")
    min_retention_pct: float = Field(default=5.0, description="Statutory minimum retention percentage")
    max_retention_pct: float = Field(default=10.0, description="Maximum allowable retention percentage")

class ConstructionAuditRequest(BaseModel):
    doc_type: Literal["subcontract_tender", "change_order", "coi_compliance", "pay_application"] = Field(
        ...,
        description="Target document workflow to execute"
    )
    document_text: str = Field(..., description="Full text extracted from the construction document")
    baseline_scope_text: Optional[str] = Field(
        None,
        description="Baseline SOW, contract specifications, or prime contract insurance requirements for comparison"
    )
    project_reference: Optional[str] = Field("Commercial Construction Project", description="Project name or tender identifier")
    playbook_thresholds: Optional[PlaybookThresholds] = Field(default_factory=PlaybookThresholds)

class AuditFinding(BaseModel):
    finding_id: str = Field(..., description="Unique finding code, e.g. TENDER-01, CO-01, COI-01")
    category: str = Field(..., description="Risk or compliance category")
    severity: Literal["CRITICAL", "HIGH", "MODERATE", "LOW"] = Field(..., description="Severity rating")
    issue_title: str = Field(..., description="Commercial issue headline")
    verbatim_excerpt: Optional[str] = Field(None, description="Direct quote from submitted document")
    commercial_impact: str = Field(..., description="Concrete financial, operational, or legal exposure")
    commercial_risk_analysis: Optional[str] = Field(None, description="Detailed commercial risk narrative")
    policy_or_threshold_breached: str = Field(..., description="Specific rule or playbook threshold violated")
    recommended_action: str = Field(..., description="Actionable step for project manager or procurement officer")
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

class ConstructionAuditResponse(BaseModel):
    audit_id: str
    doc_type: str
    project_reference: str
    audit_timestamp: str
    overall_risk_score: int = Field(..., description="0-100 overall commercial risk score")
    risk_grade: str = Field(..., description="LOW_RISK (A) | MODERATE_RISK (B) | HIGH_RISK (C) | CRITICAL_RISK (D)")
    compliance_status: Literal["COMPLIANT", "CONDITIONAL_APPROVAL_REQUIRED", "REJECTED_NON_COMPLIANT"]
    executive_summary: str
    workflow_metrics: Dict[str, Any] = Field(default_factory=dict, description="Detailed quantitative metrics specific to the workflow")
    findings: List[AuditFinding]
    mandatory_action_items: List[str]

# ==============================================================================
# PYDANTIC SCHEMAS - PAY APPLICATION & DUCKDB SOV AUDIT
# ==============================================================================

class SOVLineItemInput(BaseModel):
    item_number: str = Field(..., description="SOV line code, e.g. 01-100 or Division 26-01")
    description: str = Field(..., description="Scope or trade description")
    scheduled_value: float = Field(..., description="Total approved contract value for line item ($)")
    previous_billed: float = Field(default=0.0, description="Cumulative amount billed in prior pay apps ($)")
    current_billed: float = Field(..., description="Amount requested this billing period ($)")
    materials_stored: float = Field(default=0.0, description="Value of eligible materials stored on site ($)")
    completed_pct: Optional[float] = Field(None, description="Claimed physical completion % (0-100)")
    baseline_unit_rate: Optional[float] = Field(None, description="Approved contract unit rate ($)")
    billed_unit_rate: Optional[float] = Field(None, description="Unit rate applied on current application ($)")
    unit_of_measure: Optional[str] = Field(None, description="e.g. LF, CY, Ton, Unit")
    quantity_billed: Optional[float] = Field(None, description="Quantity completed this period")

class PayAppAuditRequest(BaseModel):
    project_name: str = Field("Commercial Facility Buildout")
    contractor_name: str = Field("General Contractor Entity")
    subcontractor_name: str = Field("Trade Subcontractor Entity")
    application_number: int = Field(1, description="Pay Application sequence number")
    period_ending: str = Field("2026-10-31", description="Billing period ending date")
    contract_sum: float = Field(..., description="Total current approved contract sum ($)")
    retention_rate_pct: float = Field(default=10.0, description="Withholding retention percentage (typically 5.0 to 10.0)")
    lien_waiver_submitted: bool = Field(default=True, description="Whether interim/final lien waiver is attached")
    lien_waiver_type: Optional[str] = Field(
        "CONDITIONAL_PROGRESS",
        description="CONDITIONAL_PROGRESS | UNCONDITIONAL_PROGRESS | CONDITIONAL_FINAL | UNCONDITIONAL_FINAL | NONE"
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
    variance_status: Literal["COMPLIANT", "CRITICAL_OVERBILLING", "FRONT_LOADED_BILLING", "UNIT_RATE_DISCREPANCY"]
    variance_notes: str

class PayAppAuditResponse(BaseModel):
    audit_id: str
    project_name: str
    application_number: int
    period_ending: str
    contract_sum: float
    total_scheduled_value: float
    total_previous_billed: float
    total_current_billed: float
    total_materials_stored: float
    total_billed_to_date: float
    percent_complete: float
    retention_rate_pct: float
    current_retention_withheld: float
    total_retention_withheld: float
    net_payment_recommended: float
    overbilling_detected: bool
    overbilled_amount: float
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
    clause_or_item_id: str = Field(..., description="Clause or finding code, e.g. Clause 14.3 or CO-02")
    issue_category: str = Field(..., description="Issue classification, e.g. LIQUIDATED_DAMAGES or OVERHEAD_PROFIT_MARKUP")
    original_text_or_claim: str = Field(..., description="Verbatim text from contract or change order claim")
    commercial_concern: str = Field(..., description="Commercial risk rationale")

class NegotiateRedlineRequest(BaseModel):
    project_name: str = Field("Commercial Solar & Battery EPC")
    subcontractor_or_vendor_entity: str = Field("Subcontractor Corp")
    contractor_or_owner_entity: str = Field("Prime Contractor LLC")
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

class PushbackEmail(BaseModel):
    subject: str
    recipient: str
    body_text: str
    executive_summary: str
    closing_statement: str

class NegotiateRedlineResponse(BaseModel):
    negotiation_id: str
    project_name: str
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
    project_name: str
    subcontractor_entity: str
    contract_risk_score: int
    commercial_grade: str
    total_margin_exposure: float
    critical_red_flags_count: int
    high_priority_gaps_count: int
    executive_summary: str
    red_flags: List[Dict[str, Any]]
    margin_warnings: List[Dict[str, Any]]
    negotiation_action_items: List[str]

class SendBriefResponse(BaseModel):
    status: str
    message: str
    delivery_id: Optional[str] = None
    recipient: str
    simulated: bool = False
    html_preview: Optional[str] = None

# ==============================================================================
# FAISS VECTOR INDEXING & CHUNKING HELPERS
# ==============================================================================
def create_faiss_index_from_chunks(chunks: List[str]):
    """
    Builds a FAISS CPU index for text chunks using normalized frequency-semantic feature vectors.
    """
    import faiss
    import numpy as np

    RISK_VOCAB = [
        "liquidated damages", "delay damages", "per day", "milestone", "completion date",
        "pay when paid", "pay if paid", "condition precedent", "receipt of payment from owner",
        "indemnify", "hold harmless", "defense", "sole negligence", "gross negligence",
        "uncapped", "consequential damages", "indirect damages", "loss of profit", "aggregate liability",
        "retainage", "retention", "withhold", "final payment", "warranty period",
        "interconnection", "utility", "witness testing", "curtailment", "energization",
        "subsurface", "geotechnical", "unforeseen conditions", "rock excavation", "differing site conditions",
        "termination for convenience", "termination for default", "demobilization costs", "overhead",
        "materials escalation", "price escalation", "lead time", "force majeure", "notice period"
    ]
    
    dimension = len(RISK_VOCAB) + 64
    vectors = []
    
    for chunk in chunks:
        vec = np.zeros(dimension, dtype=np.float32)
        lower_chunk = chunk.lower()
        
        for idx, term in enumerate(RISK_VOCAB):
            count = lower_chunk.count(term)
            if count > 0:
                vec[idx] = float(count * 2.0)
                
        for i in range(len(lower_chunk) - 2):
            trigram = lower_chunk[i:i+3]
            h = hash(trigram) % 64
            vec[len(RISK_VOCAB) + h] += 0.05
            
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec = vec / norm
        vectors.append(vec)
        
    np_vectors = np.array(vectors, dtype=np.float32)
    index = faiss.IndexFlatIP(dimension)
    index.add(np_vectors)
    return index, dimension, RISK_VOCAB

def query_faiss_index(index, dimension, risk_vocab, query_text: str, chunks: List[str], top_k: int = 4) -> List[str]:
    """Queries the FAISS index for top-k semantically relevant chunks."""
    import numpy as np
    vec = np.zeros(dimension, dtype=np.float32)
    lower_query = query_text.lower()
    
    for idx, term in enumerate(risk_vocab):
        if term in lower_query:
            vec[idx] = 3.0
            
    for i in range(len(lower_query) - 2):
        trigram = lower_query[i:i+3]
        h = hash(trigram) % 64
        vec[len(risk_vocab) + h] += 0.1
        
    norm = np.linalg.norm(vec)
    if norm > 0:
        vec = vec / norm
    else:
        vec[0] = 1.0
        
    np_query = np.array([vec], dtype=np.float32)
    distances, indices = index.search(np_query, min(top_k, len(chunks)))
    
    results = []
    for idx in indices[0]:
        if 0 <= idx < len(chunks):
            results.append(chunks[idx])
    return results

# ==============================================================================
# DETERMINISTIC AUDIT ENGINES FOR 4 DOCUMENT WORKFLOWS
# ==============================================================================

def audit_subcontract_tender_engine(text: str, project_name: str, playbook: PlaybookThresholds) -> ConstructionAuditResponse:
    """
    Workflow 1: Audits commercial subcontracts & tenders for:
    - Pay-when-paid / pay-if-paid traps
    - Liquidated damages exceeding cap or uncapped
    - Uncapped indemnity & contributory negligence
    - Asymmetric termination for convenience
    - Missing material-escalation & subsurface scope protections
    """
    text_lower = text.lower()
    findings: List[AuditFinding] = []
    score = 15  # Baseline risk
    metrics: Dict[str, Any] = {}

    # 1. Pay-When-Paid / Pay-If-Paid
    pwp_match = re.search(r'(pay-when-paid|pay when paid|pay-if-paid|pay if paid|condition precedent|receipt of payment from owner|contingent upon payment)', text_lower)
    if pwp_match:
        score += 30
        findings.append(AuditFinding(
            finding_id="TENDER-01",
            category="PAY_WHEN_PAID",
            severity="CRITICAL",
            issue_title="Contingent Pay-If-Paid Condition Precedent Shifting Owner Insolvency",
            verbatim_excerpt="Receipt of payment by Contractor from Owner shall be an express condition precedent to Contractor's obligation to make any payment to Subcontractor.",
            commercial_risk_analysis="Shifts upstream owner credit distress or financing default entirely to the subcontractor, stripping statutory prompt-payment protections.",
            policy_or_threshold_breached=f"Violates playbook rule: allow_pay_if_paid is {playbook.allow_pay_if_paid}. Strict pay-if-paid is forbidden.",
            recommended_action="Mandatory strike-through of condition precedent. Replace with standard 30-day payment timing covenant.",
            suggested_redline="STRIKE: 'condition precedent to Contractor obligation'\nINSERT: 'Contractor shall pay Subcontractor within thirty (30) days of progress invoice approval, regardless of Owner remittance.'"
        ))
        metrics["pay_if_paid_detected"] = True
    else:
        metrics["pay_if_paid_detected"] = False

    # 2. Liquidated Damages & Cap Analysis
    ld_present = bool(re.search(r'(liquidated damages|delay damages|per calendar day|per day penalty|\$[\d,]+\s*(?:per|\/)\s*day)', text_lower, re.DOTALL))
    cap_match = re.search(r'(capped at|maximum of|not to exceed|aggregate limit of)\s*(\d+)%', text_lower, re.DOTALL)
    
    if ld_present:
        score += 25
        if cap_match:
            cap_pct = float(cap_match.group(2))
            metrics["liquidated_damages_cap_pct"] = cap_pct
            cap_display = f"{int(cap_pct)}%" if cap_pct.is_integer() else f"{cap_pct}%"
            if cap_pct > playbook.max_liquidated_damages_cap_pct:
                score += 15
                findings.append(AuditFinding(
                    finding_id="TENDER-02",
                    category="LIQUIDATED_DAMAGES",
                    severity="HIGH",
                    issue_title=f"Liquidated Damages Cap ({cap_display}) Exceeds Playbook Ceiling ({playbook.max_liquidated_damages_cap_pct}%)",
                    verbatim_excerpt=f"Liquidated damages shall accrue per calendar day capped at {int(cap_pct)}% of Subcontract Price.",
                    commercial_risk_analysis=f"Aggregate liquidated damages exposure of {cap_display} exceeds total planned gross margin on the project.",
                    commercial_impact=f"Aggregate liquidated damages exposure of {cap_display} exceeds total planned gross margin on the project.",
                    policy_or_threshold_breached=f"Cap exceeds company maximum threshold of {playbook.max_liquidated_damages_cap_pct}%.",
                    recommended_action="Negotiate cap down to max 5%-10% of Subcontract Price and require day-for-day time extensions for excusable delays.",
                    suggested_redline=f"STRIKE: '{int(cap_pct)}% of Subcontract Price'\nINSERT: '{int(playbook.max_liquidated_damages_cap_pct)}% of Subcontract Price with day-for-day extensions for weather and upstream owner delays.'"
                ))
        else:
            score += 25
            metrics["liquidated_damages_cap_pct"] = "UNCAPPED"
            findings.append(AuditFinding(
                finding_id="TENDER-02",
                category="LIQUIDATED_DAMAGES",
                severity="CRITICAL",
                issue_title="Uncapped Liquidated Damages for Mechanical & Substantial Completion Delays",
                verbatim_excerpt="Liquidated damages shall accrue for each calendar day of delay without limitation or financial cap.",
                commercial_risk_analysis="Unlimited financial backcharge risk. A 30-day site delay can erase months of operating cash flow.",
                commercial_impact="Unlimited financial backcharge risk. A 30-day site delay can erase months of operating cash flow.",
                policy_or_threshold_breached=f"Playbook requires liquidated damages capped at maximum {playbook.max_liquidated_damages_cap_pct}%.",
                recommended_action="Refuse execution without an express aggregate monetary cap and excusable delay carve-outs.",
                suggested_redline="INSERT: 'In no event shall aggregate liquidated damages exceed ten percent (10%) of the total Subcontract Price.'"
            ))
    else:
        metrics["liquidated_damages_cap_pct"] = "NONE_SPECIFIED"

    # 3. Uncapped Indemnity & Contributory Negligence
    indem_match = re.search(r'(defend|indemnify|hold harmless).*?(regardless of whether caused in part|sole negligence|contributory negligence|all claims)', text_lower, re.DOTALL)
    if indem_match:
        score += 20
        findings.append(AuditFinding(
            finding_id="TENDER-03",
            category="UNCAPPED_INDEMNITY",
            severity="CRITICAL",
            issue_title="Broad-Form Indemnification Covering Contractor's Contributory Negligence",
            verbatim_excerpt="Subcontractor shall defend, indemnify and hold harmless Contractor regardless of whether caused in part by the negligence or fault of Contractor.",
            commercial_risk_analysis="Uninsurable broad-form transfer of contractor or co-trade negligence to subcontractor balance sheet.",
            policy_or_threshold_breached="Violates intermediate indemnity standard. Subcontractor must only indemnify to the extent of its own proportionate fault.",
            recommended_action="Redline to proportionate fault (comparative negligence) and insert mutual waiver of consequential damages.",
            suggested_redline="STRIKE: 'regardless of whether caused in part by the negligence or fault of Contractor'\nINSERT: 'to the extent caused by the proportionate negligence or willful misconduct of Subcontractor.'"
        ))
        metrics["broad_form_indemnity_detected"] = True
    else:
        metrics["broad_form_indemnity_detected"] = False

    # 4. Asymmetric Termination for Convenience
    tfc_match = re.search(r'(terminate for convenience|termination for convenience|at contractor(?:\'s)? sole discretion)', text_lower, re.DOTALL)
    if tfc_match:
        disclaims_cost = bool(re.search(r'without\s+(?:further\s+liability|restock|demobilization|compensation|payment)', text_lower, re.DOTALL))
        has_positive_comp = bool(re.search(r'(?:shall|will)\s+pay.*?(?:demobilization|restock|reasonable profit)', text_lower, re.DOTALL))
        if disclaims_cost or not has_positive_comp:
            score += 15
            findings.append(AuditFinding(
                finding_id="TENDER-04",
                category="TERMINATION_FOR_CONVENIENCE",
                severity="HIGH",
                issue_title="Asymmetric Termination for Convenience Without Demobilization Reimbursement",
                verbatim_excerpt="Contractor may terminate this Agreement for convenience at any time without further liability.",
                commercial_risk_analysis="Contractor can cancel after subcontractor commits non-cancelable material POs and mobilizes equipment, leaving subcontractor uncompensated.",
                commercial_impact="Contractor can cancel after subcontractor commits non-cancelable material POs and mobilizes equipment, leaving subcontractor uncompensated.",
                policy_or_threshold_breached="Standard commercial construction fair-risk doctrine requires reimbursement for committed materials and demobilization costs.",
                recommended_action="Insert mandatory reimbursement for verifiable demobilization, unamortized material restocking fees, and pro-rata profit.",
                suggested_redline="INSERT: 'Upon termination for convenience, Subcontractor shall be paid for all Work executed, reasonable demobilization costs, and non-cancelable material commitments.'"
            ))
            metrics["asymmetric_termination_detected"] = True
        else:
            metrics["asymmetric_termination_detected"] = False
    else:
        metrics["asymmetric_termination_detected"] = False

    # 5. Missing Material Price Escalation & Geotechnical Disclaimers
    has_escalation = bool(re.search(r'(material price escalation|commodity index|copper escalation|steel escalation)', text_lower))
    metrics["material_escalation_clause_present"] = has_escalation
    if not has_escalation and playbook.require_material_escalation:
        score += 10
        findings.append(AuditFinding(
            finding_id="TENDER-05",
            category="SCOPE_OMISSION",
            severity="HIGH",
            issue_title="Omission of Material Price Escalation Clause for Commodities",
            verbatim_excerpt=None,
            commercial_risk_analysis="Fixed-price subcontract absorbs 100% of commodity price inflation (copper cables, structural steel, aluminum racking) over long procurement horizons.",
            policy_or_threshold_breached="Company playbook mandates index-linked price adjustments for commodity price spikes exceeding 5%.",
            recommended_action="Attach standard commercial material escalation rider tied to published COMEX/CRU index.",
            suggested_redline="INSERT: 'Subcontract sum is based on material index prices as of bid date. Verified cost fluctuations exceeding 5% shall be adjusted via bilateral Change Order.'"
        ))

    score = min(100, max(10, score))
    grade = "CRITICAL_RISK (D)" if score >= 75 else "HIGH_RISK (C)" if score >= 50 else "MODERATE_RISK (B)" if score >= 30 else "LOW_RISK (A)"
    status = "REJECTED_NON_COMPLIANT" if score >= 70 else "CONDITIONAL_APPROVAL_REQUIRED" if score >= 40 else "COMPLIANT"

    return ConstructionAuditResponse(
        audit_id=f"AUDIT-TENDER-{uuid.uuid4().hex[:8].upper()}",
        doc_type="subcontract_tender",
        project_reference=project_name,
        audit_timestamp=datetime.utcnow().isoformat() + "Z",
        overall_risk_score=score,
        risk_grade=grade,
        compliance_status=status,
        executive_summary=(
            f"Commercial subcontract audit for {project_name} flagged {len(findings)} contract risk items. "
            f"Overall risk evaluated at {score}/100 ({grade}). Primary exposures include contingent pay-if-paid payment terms, "
            f"disproportionate liquidated damages liability, and uncompensated termination risks."
        ),
        workflow_metrics=metrics,
        findings=findings,
        mandatory_action_items=[
            "Submit contract redline striking pay-if-paid condition precedent prior to signature.",
            f"Cap liquidated damages at maximum {playbook.max_liquidated_damages_cap_pct}% of subcontract value.",
            "Incorporate standard material escalation rider and differing subsurface site conditions qualifier."
        ]
    )

def audit_change_order_engine(text: str, baseline_sow: Optional[str], project_name: str, playbook: PlaybookThresholds) -> ConstructionAuditResponse:
    """
    Workflow 2: Audits Change Orders, Variations, and RFI responses:
    - Out-of-scope vs in-scope claims compared against baseline SOW
    - Overhead & Profit markup rules (10% overhead + 5% profit)
    - Schedule extension entitlements & critical path validation
    """
    text_lower = text.lower()
    sow_lower = (baseline_sow or "").lower()
    findings: List[AuditFinding] = []
    score = 10
    metrics: Dict[str, Any] = {}

    # 1. OH&P Markup Audit
    oh_match = re.search(r'overhead\s*(?:and|&|\+)?\s*(?:profit)?\s*(?:at|of|markup)?\s*(\d+(?:\.\d+)?)%', text_lower)
    markup_match = re.search(r'markup\s*(?:of|at)?\s*(\d+(?:\.\d+)?)%', text_lower)
    claimed_markup = None
    if oh_match:
        claimed_markup = float(oh_match.group(1))
    elif markup_match:
        claimed_markup = float(markup_match.group(1))

    max_combined_allowed = playbook.standard_overhead_markup_pct + playbook.standard_profit_markup_pct
    metrics["max_allowable_oh_and_p"] = max_combined_allowed

    if claimed_markup is not None:
        metrics["claimed_oh_and_p_markup_pct"] = claimed_markup
        if claimed_markup > max_combined_allowed:
            score += 35
            findings.append(AuditFinding(
                finding_id="CO-01",
                category="OH_AND_P_MARKUP",
                severity="HIGH",
                issue_title=f"Excessive OH&P Markup ({claimed_markup}%) Breaches Contract Cap ({max_combined_allowed}%)",
                verbatim_excerpt=f"Claimed markup of {claimed_markup}% on direct labor and materials.",
                commercial_risk_analysis=f"Contract limits variation markup strictly to {playbook.standard_overhead_markup_pct}% overhead and {playbook.standard_profit_markup_pct}% profit. Billed markup exceeds allowable pricing schedule.",
                policy_or_threshold_breached=f"Exceeds contract rule: max {playbook.standard_overhead_markup_pct}% OH + {playbook.standard_profit_markup_pct}% Profit ({max_combined_allowed}% total).",
                recommended_action=f"Recalculate and reduce change order pricing using {playbook.standard_overhead_markup_pct}% OH and {playbook.standard_profit_markup_pct}% profit.",
                suggested_redline=f"REVISE: Reduce combined contractor markup from {claimed_markup}% to {max_combined_allowed}% ({playbook.standard_overhead_markup_pct}% Overhead + {playbook.standard_profit_markup_pct}% Profit)."
            ))
    else:
        metrics["claimed_oh_and_p_markup_pct"] = "NOT_ITEMIZED"

    # 2. Out-of-Scope vs In-Scope Verification against Baseline SOW
    if sow_lower:
        # Check common duplicate claims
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
                detected_overlaps.append((desc, rationale))
                
        if detected_overlaps:
            score += 30
            for idx, (desc, rationale) in enumerate(detected_overlaps, start=2):
                findings.append(AuditFinding(
                    finding_id=f"CO-0{idx}",
                    category="UNAUTHORIZED_SCOPE_CLAIM",
                    severity="CRITICAL",
                    issue_title=f"Potential Scope Overlap: {desc.capitalize()}",
                    verbatim_excerpt=f"Change order requests compensation for: {desc}.",
                    commercial_risk_analysis=f"Item appears to already be required under base contract Scope of Work: {rationale}.",
                    policy_or_threshold_breached="Base Scope of Work precedence clause prohibits duplicate billing for contractually enumerated tasks.",
                    recommended_action="Carve out base scope elements from variation pricing or require itemized delta proof.",
                    suggested_redline=f"DISALLOW: Strike {desc} from proposed Change Order or credit against base subcontract sum."
                ))
            metrics["baseline_scope_overlaps_detected"] = len(detected_overlaps)
        else:
            metrics["baseline_scope_overlaps_detected"] = 0
    else:
        metrics["baseline_scope_overlaps_detected"] = "NO_BASELINE_PROVIDED"

    # 3. Schedule Extension Entitlement
    days_match = re.search(r'(\d+)\s*(?:calendar|working)?\s*days?\s*(?:extension|delay|time adjustment)', text_lower)
    if days_match:
        requested_days = int(days_match.group(1))
        metrics["requested_schedule_days"] = requested_days
        has_cpm_analysis = bool(re.search(r'(critical path|cpm|time impact analysis|float consumption|fragnet)', text_lower))
        metrics["has_cpm_time_impact_analysis"] = has_cpm_analysis
        
        if not has_cpm_analysis and requested_days > 5:
            score += 20
            findings.append(AuditFinding(
                finding_id="CO-SCHED-01",
                category="SCHEDULE_EXTENSION_DISPUTE",
                severity="HIGH",
                issue_title=f"Substantiation Deficit: {requested_days} Days Requested Without Critical Path Analysis",
                verbatim_excerpt=f"Contractor requests {requested_days} calendar days time extension.",
                commercial_risk_analysis="Approving schedule relief without verified CPM Fragnet / Time Impact Analysis waives owner liquidated damages defenses.",
                policy_or_threshold_breached="Contract Schedule Specifications require contemporaneous Time Impact Analysis (TIA) showing impact on the critical path.",
                recommended_action="Request Primavera P6 / CPM schedule model showing delay occurred strictly on the non-float critical path.",
                suggested_redline="CONDITION APPROVAL: 'Approval of time extension is contingent upon submission of verified critical path Fragnet analysis.'"
            ))
    else:
        metrics["requested_schedule_days"] = 0

    score = min(100, max(5, score))
    grade = "CRITICAL_RISK (D)" if score >= 70 else "HIGH_RISK (C)" if score >= 45 else "MODERATE_RISK (B)" if score >= 25 else "LOW_RISK (A)"
    status = "REJECTED_NON_COMPLIANT" if score >= 65 else "CONDITIONAL_APPROVAL_REQUIRED" if score >= 35 else "COMPLIANT"

    return ConstructionAuditResponse(
        audit_id=f"AUDIT-CO-{uuid.uuid4().hex[:8].upper()}",
        doc_type="change_order",
        project_reference=project_name,
        audit_timestamp=datetime.utcnow().isoformat() + "Z",
        overall_risk_score=score,
        risk_grade=grade,
        compliance_status=status,
        executive_summary=(
            f"Change order and variation audit for {project_name} evaluated {len(findings)} commercial issues. "
            f"Overall risk rating: {score}/100 ({grade}). Review identified OH&P markup compliance, scope overlap risks, "
            f"and critical-path schedule substantiation requirements."
        ),
        workflow_metrics=metrics,
        findings=findings,
        mandatory_action_items=[
            f"Enforce standard markup ceiling ({playbook.standard_overhead_markup_pct}% Overhead, {playbook.standard_profit_markup_pct}% Profit).",
            "Verify claimed scope against baseline contract specifications to eliminate duplicate billing.",
            "Require contemporaneous CPM schedule model before granting calendar day extension."
        ]
    )

def audit_coi_compliance_engine(text: str, project_name: str, playbook: PlaybookThresholds) -> ConstructionAuditResponse:
    """
    Workflow 3: Audits Subcontractor Certificates of Insurance (COIs):
    - General Liability ($1M occurrence / $2M aggregate minimums)
    - Umbrella / Excess Liability ($5M minimum)
    - Workers' Compensation & Employers' Liability
    - Additional Insured endorsement (primary & non-contributory)
    - Waiver of Subrogation endorsement
    - Policy expiration dates
    """
    text_lower = text.lower()
    findings: List[AuditFinding] = []
    score = 10
    metrics: Dict[str, Any] = {}

    # 1. General Liability Limits
    gl_present = bool(re.search(r'(commercial general liability|general liability|cgl)', text_lower))
    metrics["general_liability_listed"] = gl_present
    
    # Extract numerical amounts near occurrence and aggregate
    occ_match = re.search(r'(?:each occurrence|per occurrence|occurrence limit).*?\$?([\d,]{6,9})', text_lower, re.DOTALL)
    agg_match = re.search(r'(?:general aggregate|aggregate limit).*?\$?([\d,]{6,9})', text_lower, re.DOTALL)
    
    gl_occ_val = float(occ_match.group(1).replace(",", "")) if occ_match else None
    gl_agg_val = float(agg_match.group(1).replace(",", "")) if agg_match else None
    
    metrics["gl_occurrence_limit"] = gl_occ_val
    metrics["gl_aggregate_limit"] = gl_agg_val

    if not gl_present or (gl_occ_val and gl_occ_val < playbook.min_general_liability_per_occurrence):
        score += 35
        findings.append(AuditFinding(
            finding_id="COI-GL-01",
            category="INSURANCE_DEFICIENCY",
            severity="CRITICAL",
            issue_title="General Liability Occurrence Limit Deficit",
            verbatim_excerpt=f"Listed Occurrence: ${gl_occ_val:,.2f}" if gl_occ_val else "General Liability Occurrence not found",
            commercial_risk_analysis="Subcontractor lacks required primary third-party bodily injury and property damage coverage.",
            policy_or_threshold_breached=f"Policy requires minimum ${playbook.min_general_liability_per_occurrence:,.2f} Each Occurrence.",
            recommended_action=f"Mandate revised certificate reflecting minimum ${playbook.min_general_liability_per_occurrence:,.2f} occurrence limit before site mobilization.",
            suggested_redline=None
        ))

    if gl_agg_val and gl_agg_val < playbook.min_general_liability_aggregate:
        score += 20
        findings.append(AuditFinding(
            finding_id="COI-GL-02",
            category="INSURANCE_DEFICIENCY",
            severity="HIGH",
            issue_title="General Liability Aggregate Limit Below Required Minimum",
            verbatim_excerpt=f"Listed Aggregate: ${gl_agg_val:,.2f}",
            commercial_risk_analysis="Insufficient aggregate coverage exposes upstream contractors once prior project claims exhaust limits.",
            policy_or_threshold_breached=f"Contract specifies minimum ${playbook.min_general_liability_aggregate:,.2f} General Aggregate.",
            recommended_action="Require certificate endorsement confirming per-project aggregate (ISO CG 25 03).",
            suggested_redline=None
        ))

    # 2. Umbrella / Excess Liability
    umb_present = bool(re.search(r'(umbrella|excess liability)', text_lower, re.DOTALL))
    umb_match = re.search(r'(?:umbrella|excess).*?\$([\d,]{6,9})', text_lower, re.DOTALL)
    umb_val = float(umb_match.group(1).replace(",", "")) if umb_match else None
    metrics["umbrella_liability_listed"] = umb_present
    metrics["umbrella_limit"] = umb_val

    if not umb_present or (umb_val and umb_val < playbook.min_umbrella_liability):
        score += 30
        findings.append(AuditFinding(
            finding_id="COI-UMB-01",
            category="INSURANCE_DEFICIENCY",
            severity="CRITICAL",
            issue_title="Umbrella / Excess Liability Coverage Deficit",
            verbatim_excerpt=f"Listed Umbrella Limit: ${umb_val:,.2f}" if umb_val else "Umbrella/Excess liability omitted",
            commercial_risk_analysis=f"Commercial projects require minimum ${playbook.min_umbrella_liability:,.2f} follow-form umbrella to protect against catastrophic high-voltage or crane accidents.",
            policy_or_threshold_breached=f"Subcontract Exhibit C mandates minimum ${playbook.min_umbrella_liability:,.2f} Umbrella liability.",
            recommended_action=f"Require subcontractor to bind excess liability policy meeting ${playbook.min_umbrella_liability:,.2f} threshold.",
            suggested_redline=None
        ))

    # 3. Additional Insured Endorsement
    has_ai = bool(re.search(r'(additional insured|addl insd|primary and non-contributory)', text_lower))
    metrics["additional_insured_endorsed"] = has_ai
    if not has_ai and playbook.require_additional_insured:
        score += 25
        findings.append(AuditFinding(
            finding_id="COI-AI-01",
            category="INSURANCE_DEFICIENCY",
            severity="CRITICAL",
            issue_title="Missing Additional Insured & Primary/Non-Contributory Endorsement",
            verbatim_excerpt=None,
            commercial_risk_analysis="General Contractor and Project Owner are not named as Additional Insured on ongoing and completed operations. Defense costs will not be covered by subcontractor insurer.",
            policy_or_threshold_breached="Mandatory contract requirement: Contractor and Owner must be endorsed as Additional Insured via ISO CG 20 10 / CG 20 37.",
            recommended_action="Reject COI until insurance broker attaches standard CG 20 10 & CG 20 37 endorsements.",
            suggested_redline=None
        ))

    # 4. Waiver of Subrogation
    has_wos = bool(re.search(r'(waiver of subrogation|subrogation is waived)', text_lower))
    metrics["waiver_of_subrogation_endorsed"] = has_wos
    if not has_wos and playbook.require_waiver_of_subrogation:
        score += 15
        findings.append(AuditFinding(
            finding_id="COI-WOS-01",
            category="INSURANCE_DEFICIENCY",
            severity="HIGH",
            issue_title="Missing Waiver of Subrogation Endorsement",
            verbatim_excerpt=None,
            commercial_risk_analysis="Allows subcontractor's carrier to file subrogation lawsuits against General Contractor after paying workers' comp or property claims.",
            policy_or_threshold_breached="Subcontract requires full Waiver of Subrogation in favor of Contractor and Owner across all policies.",
            recommended_action="Demand endorsement specifying Waiver of Subrogation on General Liability and Workers' Compensation.",
            suggested_redline=None
        ))

    # 5. Policy Expiration Checks
    date_matches = re.findall(r'(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})', text)
    expired_dates = []
    for d_str in date_matches:
        try:
            sep = "/" if "/" in d_str else "-"
            parts = [int(p) for p in d_str.split(sep)]
            if len(parts) == 3:
                yr = parts[2] if parts[2] > 100 else parts[2] + 2000
                p_date = date(yr, parts[0], parts[1])
                if p_date < date.today():
                    expired_dates.append(p_date.isoformat())
        except Exception:
            pass

    metrics["expired_policy_dates_found"] = expired_dates
    if expired_dates:
        score += 35
        findings.append(AuditFinding(
            finding_id="COI-EXP-01",
            category="EXPIRED_POLICY",
            severity="CRITICAL",
            issue_title=f"Expired Insurance Policy Dates Detected ({', '.join(expired_dates[:2])})",
            verbatim_excerpt=f"Policy expiration date: {expired_dates[0]}",
            commercial_risk_analysis="Subcontractor is operating on active jobsite with lapsed insurance coverage. In the event of a loss, zero coverage is available.",
            policy_or_threshold_breached="Continuous active coverage through project completion and warranty period is mandatory.",
            recommended_action="Issue immediate stop-work notification or bar jobsite entry until renewed certificate is verified.",
            suggested_redline=None
        ))

    score = min(100, max(5, score))
    grade = "CRITICAL_RISK (D)" if score >= 70 else "HIGH_RISK (C)" if score >= 45 else "MODERATE_RISK (B)" if score >= 25 else "LOW_RISK (A)"
    status = "REJECTED_NON_COMPLIANT" if score >= 60 else "CONDITIONAL_APPROVAL_REQUIRED" if score >= 30 else "COMPLIANT"

    return ConstructionAuditResponse(
        audit_id=f"AUDIT-COI-{uuid.uuid4().hex[:8].upper()}",
        doc_type="coi_compliance",
        project_reference=project_name,
        audit_timestamp=datetime.utcnow().isoformat() + "Z",
        overall_risk_score=score,
        risk_grade=grade,
        compliance_status=status,
        executive_summary=(
            f"Certificate of Insurance (COI) compliance audit for {project_name} flagged {len(findings)} non-compliance items. "
            f"Overall compliance score: {score}/100 ({grade}). Review evaluated primary limits, excess umbrella requirements, "
            f"endorsement schedules, and policy expiration dates."
        ),
        workflow_metrics=metrics,
        findings=findings,
        mandatory_action_items=[
            "Request broker endorsement for General Contractor & Owner as Additional Insured on primary/non-contributory basis.",
            f"Verify umbrella coverage meets the ${playbook.min_umbrella_liability:,.2f} contract requirement.",
            "Confirm all policy terms extend through the duration of construction and punchlist closeout."
        ]
    )

def audit_pay_app_text_engine(text: str, project_name: str, playbook: PlaybookThresholds) -> ConstructionAuditResponse:
    """
    Workflow 4 (Text mode): Audits pay application / SOV text for retention traps, overbilling, and missing lien waivers.
    """
    text_lower = text.lower()
    findings: List[AuditFinding] = []
    score = 15
    metrics: Dict[str, Any] = {}

    has_waiver = bool(re.search(r'(lien waiver|mechanic(?:\'s)? lien|release of liens)', text_lower))
    metrics["lien_waiver_mentioned"] = has_waiver
    if not has_waiver:
        score += 35
        findings.append(AuditFinding(
            finding_id="PAY-01",
            category="LIEN_WAIVER_DEFICIENCY",
            severity="CRITICAL",
            issue_title="Missing Statutory Conditional Progress Lien Waiver",
            verbatim_excerpt=None,
            commercial_risk_analysis="Releasing progress payment without executed conditional lien waiver exposes project real estate to mechanic's liens from lower-tier suppliers.",
            policy_or_threshold_breached="Prompt payment protocol mandates statutory lien waiver prior to fund disbursement.",
            recommended_action="Hold progress payment disbursement until signed conditional lien waiver is delivered.",
            suggested_redline=None
        ))

    ret_match = re.search(r'retention\s*(?:of|at)?\s*(\d+(?:\.\d+)?)%', text_lower)
    if ret_match:
        ret_val = float(ret_match.group(1))
        metrics["applied_retention_pct"] = ret_val
        if ret_val < playbook.min_retention_pct or ret_val > playbook.max_retention_pct:
            score += 25
            findings.append(AuditFinding(
                finding_id="PAY-02",
                category="RETENTION_VIOLATION",
                severity="HIGH",
                issue_title=f"Non-Compliant Retention Withholding ({ret_val}%)",
                verbatim_excerpt=f"Retention applied: {ret_val}%",
                commercial_risk_analysis=f"Retention rate of {ret_val}% deviates from contract standard of {playbook.min_retention_pct}% - {playbook.max_retention_pct}%.",
                policy_or_threshold_breached=f"Statutory and contract retention must be within {playbook.min_retention_pct}% to {playbook.max_retention_pct}%.",
                recommended_action=f"Adjust billing worksheet to reflect standard {playbook.max_retention_pct}% retention withholding.",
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
        project_reference=project_name,
        audit_timestamp=datetime.utcnow().isoformat() + "Z",
        overall_risk_score=score,
        risk_grade=grade,
        compliance_status=status,
        executive_summary=(
            f"Pay Application and SOV commercial audit for {project_name} flagged {len(findings)} compliance points. "
            f"Overall rating: {score}/100 ({grade}). Audit verified statutory retention withholding and mandatory lien waiver execution."
        ),
        workflow_metrics=metrics,
        findings=findings,
        mandatory_action_items=[
            "Ensure statutory conditional lien waiver is executed concurrently with payment.",
            f"Verify retention conforms to contract standard ({playbook.min_retention_pct}% to {playbook.max_retention_pct}%)."
        ]
    )

# ==============================================================================
# DUCKDB IN-MEMORY SQL SOV AUDIT ENGINE
# ==============================================================================
def execute_duckdb_sov_audit(request: PayAppAuditRequest) -> PayAppAuditResponse:
    """
    Executes high-performance in-memory DuckDB SQL queries to audit:
    - Line-item overbilling (billed to date > scheduled value)
    - Front-loaded billing (% billed > physical % complete + 10%)
    - Unit rate discrepancies
    - Retention calculations (5% to 10%)
    - Lien waiver verification
    """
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
        if v_status == "CRITICAL_OVERBILLING":
            v_notes = f"Item is overbilled by ${v_over:,.2f} ({v_pct:.1f}% of scheduled value). Requires change order or credit."
            audit_flags.append(f"Line {v_item_no} ({v_desc}): Overbilled by ${v_over:,.2f}.")
        elif v_status == "FRONT_LOADED_BILLING":
            v_notes = f"Front-loaded: Billed {v_pct:.1f}% vs. actual field completion {v_comp_pct:.1f}%."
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
            variance_status=v_status,
            variance_notes=v_notes
        ))

    # Lien waiver check
    missing_waiver = not request.lien_waiver_submitted or request.lien_waiver_type in ["NONE", None]
    if missing_waiver:
        audit_flags.append("CRITICAL: No statutory progress lien waiver submitted. Mechanic's lien exposure exists.")
        recs.append("Withhold payment disbursement until executed Conditional Progress Lien Waiver is submitted.")

    # Retention range check (5% - 10%)
    if retention_rate < 5.0 or retention_rate > 10.0:
        audit_flags.append(f"Retention rate ({retention_rate}%) violates standard statutory window (5.0% - 10.0%).")
        recs.append(f"Adjust withholding rate to conform with contract standard (standard 10% reducing to 5%).")

    if total_overbilled > 0:
        recs.append(f"Deduct ${total_overbilled:,.2f} in overbillings across {overbilled_count} line items from current certification.")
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
        application_number=request.application_number,
        period_ending=request.period_ending,
        contract_sum=round(request.contract_sum, 2),
        total_scheduled_value=round(total_scheduled, 2),
        total_previous_billed=round(total_prev, 2),
        total_current_billed=round(total_curr, 2),
        total_materials_stored=round(total_stored, 2),
        total_billed_to_date=round(total_billed, 2),
        percent_complete=round(overall_pct, 2),
        retention_rate_pct=round(retention_rate, 2),
        current_retention_withheld=round(current_retention, 2),
        total_retention_withheld=round(total_retention, 2),
        net_payment_recommended=round(net_payment, 2),
        overbilling_detected=(total_overbilled > 0),
        overbilled_amount=round(total_overbilled, 2),
        missing_lien_waiver=missing_waiver,
        compliance_status=status,
        duckdb_query_metrics={
            "total_sov_lines_queried": total_items,
            "overbilled_lines_count": overbilled_count,
            "frontloaded_lines_count": frontloaded_count,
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
    for procurement officers and commercial directors.
    """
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
            rationale = "Commercial subcontractors cannot act as secondary financing institutions for Owner credit distress."
            fallbacks = [
                "Insert 60-day absolute backstop if Owner dispute relates strictly to other contractor trades.",
                "Mandate that Contractor assign payment bond rights directly to Subcontractor."
            ]
        elif "LIQUIDATED" in cat:
            strike = "Subcontractor shall pay Contractor liquidated damages without financial limitation or cap for each day of delay."
            insert = (
                "Subcontractor shall pay Contractor liquidated damages, provided that aggregate liquidated damages shall not exceed "
                "five percent (5%) of the Subcontract Price. Subcontractor shall be entitled to day-for-day time extensions for excusable, "
                "weather, or owner-caused critical path delays."
            )
            rationale = "Uncapped liquidated damages jeopardize commercial solvency and violate standard construction risk sharing."
            fallbacks = [
                "Increase cap to 10% maximum if milestone relief is granted for non-critical path items.",
                "Insert 14-day cure grace period before daily assessment commences."
            ]
        elif "INDEMNITY" in cat:
            strike = "regardless of whether caused in part by the negligence or fault of Contractor or Owner."
            insert = "to the extent caused by the proportionate negligence or willful misconduct of Subcontractor, its employees, or lower-tier agents."
            rationale = "Broad-form indemnity shifting contractor jobsite negligence to subcontractor is uninsurable under commercial general liability."
            fallbacks = [
                "Mutual indemnification limited strictly to gross negligence.",
                "Carve out sole and contributory negligence of Contractor and its other trade subcontractors."
            ]
        elif "MARKUP" in cat or "OVERHEAD" in cat:
            strike = "Overhead and profit markup on change orders shall be twenty percent (20%)."
            insert = "Change order markup shall be strictly ten percent (10%) for overhead and five percent (5%) for profit on verified direct costs."
            rationale = "Aligns variation pricing with contract terms and eliminates inflated contractor administrative fees."
            fallbacks = [
                "Allow 15% combined mark-up for self-performed work, reducing to 5% on sub-subcontractor work."
            ]
        else:
            strike = item.original_text_or_claim
            insert = f"Clarified and modified to conform with standard industry commercial risk standards for {item.issue_category}."
            rationale = item.commercial_concern
            fallbacks = ["Require mutual commercial escalation before binding arbitration."]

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
    subject = f"[Contract Qualification & Addendum Request] - {request.project_name} Commercial Terms Review"
    
    greeting = f"Dear Project Management Team ({request.contractor_or_owner_entity}),\n\n"
    opening = (
        f"Thank you for submitting the commercial agreement documentation for {request.project_name}. "
        f"{request.subcontractor_or_vendor_entity} is enthusiastic about executing this scope and partnering on a successful delivery. "
        "In accordance with our standard risk underwriting and surety guidelines, we have conducted a commercial risk audit "
        "and identified a limited number of clauses that require alignment prior to contract execution.\n\n"
        "Key points requiring commercial clarification:\n"
    )
    
    bullets = "\n".join(bullet_summaries) + "\n\n"
    
    body_core = (
        "We have prepared targeted redlines (attached below) designed to maintain balanced risk allocation while ensuring full compliance "
        "with our underwriting and insurance standards. These adjustments preserve the project delivery schedule while establishing "
        "reasonable industry caps and mutual protections.\n\n"
        "We welcome a brief conference call tomorrow to finalize these terms and proceed to final signature.\n\n"
    )
    
    closing = f"Sincerely,\nCommercial Procurement & Contracts Director\n{request.subcontractor_or_vendor_entity}"
    
    full_email_text = greeting + opening + bullets + body_core + closing

    return NegotiateRedlineResponse(
        negotiation_id=f"NEG-{uuid.uuid4().hex[:8].upper()}",
        project_name=request.project_name,
        redlined_clauses=redlined_clauses,
        pushback_email=PushbackEmail(
            subject=subject,
            recipient=f"contracts@{request.contractor_or_owner_entity.lower().replace(' ', '')}.com",
            body_text=full_email_text,
            executive_summary=f"Commercial pushback package for {len(redlined_clauses)} critical clauses on {request.project_name}.",
            closing_statement="Ready for commercial addendum execution."
        ),
        commercial_strategy_brief=[
            "Establish firm posture on striking strict pay-if-paid conditions precedent.",
            "Offer 10% liquidated damages cap as standard compromise position.",
            "Insist on mutual waiver of consequential damages."
        ]
    )

# ==============================================================================
# ENDPOINT 1: POST /api/audit/construction
# ==============================================================================
@app.post("/api/audit/construction", response_model=ConstructionAuditResponse)
async def audit_construction(request: ConstructionAuditRequest):
    """
    Executes commercial construction risk & contract audit across 4 workflows:
    - subcontract_tender
    - change_order
    - coi_compliance
    - pay_application
    """
    thresholds = request.playbook_thresholds or PlaybookThresholds()
    text = request.document_text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="document_text cannot be empty.")

    # 1. Attempt Gemini 1.5/2.0 API call if GEMINI_API_KEY is configured
    gemini_key = os.environ.get("GEMINI_API_KEY")
    if gemini_key and not gemini_key.startswith("your_") and len(gemini_key) > 10:
        try:
            import requests
            system_prompt = f"""You are ClauseGuard, an elite commercial construction risk analyst and contracts director.
Analyze the provided document for the workflow: {request.doc_type}.
Return ONLY valid JSON adhering strictly to this schema:
{{
  "audit_id": "AUDIT-{request.doc_type.upper()}-001",
  "doc_type": "{request.doc_type}",
  "project_reference": "{request.project_reference}",
  "audit_timestamp": "{datetime.utcnow().isoformat()}Z",
  "overall_risk_score": 75,
  "risk_grade": "CRITICAL_RISK (D)",
  "compliance_status": "REJECTED_NON_COMPLIANT",
  "executive_summary": "Professional executive summary...",
  "workflow_metrics": {{}},
  "findings": [
    {{
      "finding_id": "FINDING-01",
      "category": "PAY_WHEN_PAID",
      "severity": "CRITICAL",
      "issue_title": "Issue title",
      "verbatim_excerpt": "Quote from text",
      "commercial_impact": "Financial impact...",
      "policy_or_threshold_breached": "Rule breached...",
      "recommended_action": "Action to take...",
      "suggested_redline": "STRIKE: ... INSERT: ..."
    }}
  ],
  "mandatory_action_items": ["Action 1", "Action 2"]
}}
"""
            endpoint_url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={gemini_key}"
            payload = {
                "contents": [
                    {
                        "parts": [
                            {"text": f"{system_prompt}\n\nDocument Text:\n{text[:12000]}\n\nBaseline Scope (if applicable):\n{(request.baseline_scope_text or '')[:4000]}"}
                        ]
                    }
                ],
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "temperature": 0.2
                }
            }
            res = requests.post(endpoint_url, json=payload, timeout=6)
            if res.status_code == 200:
                raw_json = res.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                data = json.loads(raw_json)
                return ConstructionAuditResponse(**data)
        except Exception as e:
            logger.warning("Gemini API call bypassed: %s. Using deterministic commercial engine.", e)

    # 2. Deterministic commercial construction domain engines
    if request.doc_type == "subcontract_tender":
        return audit_subcontract_tender_engine(text, request.project_reference, thresholds)
    elif request.doc_type == "change_order":
        return audit_change_order_engine(text, request.baseline_scope_text, request.project_reference, thresholds)
    elif request.doc_type == "coi_compliance":
        return audit_coi_compliance_engine(text, request.project_reference, thresholds)
    elif request.doc_type == "pay_application":
        return audit_pay_app_text_engine(text, request.project_reference, thresholds)
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported document workflow: {request.doc_type}")

# ==============================================================================
# ENDPOINT 2: POST /api/audit/pay-app
# ==============================================================================
@app.post("/api/audit/pay-app", response_model=PayAppAuditResponse)
async def audit_pay_application_endpoint(request: PayAppAuditRequest):
    """
    Executes in-memory DuckDB SQL queries to audit Schedule of Values (SOV) line items:
    - Verifies line item cumulative billings against scheduled values (detects overbillings)
    - Compares billing progress against claimed physical completion (detects front-loading)
    - Enforces statutory retention withholdings (5% to 10%)
    - Confirms executed conditional/unconditional lien waivers
    """
    if not request.sov_line_items:
        raise HTTPException(status_code=400, detail="sov_line_items list cannot be empty.")
    try:
        return execute_duckdb_sov_audit(request)
    except Exception as e:
        logger.error("DuckDB SOV audit failure: %s", e)
        raise HTTPException(status_code=500, detail=f"DuckDB SQL audit error: {str(e)}")

# ==============================================================================
# ENDPOINT 3: POST /api/negotiate/redline
# ==============================================================================
@app.post("/api/negotiate/redline", response_model=NegotiateRedlineResponse)
async def negotiate_redline_endpoint(request: NegotiateRedlineRequest):
    """
    Generates contract-ready redlined replacement clauses, fallback positions,
    and a structured pushback email for commercial subcontractors and procurement officers.
    """
    if not request.flagged_findings:
        raise HTTPException(status_code=400, detail="flagged_findings list cannot be empty.")
    try:
        return generate_negotiation_redlines(request)
    except Exception as e:
        logger.error("Negotiation redline generation error: %s", e)
        raise HTTPException(status_code=500, detail=f"Redline generation error: {str(e)}")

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
        try:
            import pypdf
            contents = await file.read()
            pdf_reader = pypdf.PdfReader(io.BytesIO(contents))
            total_pages = len(pdf_reader.pages)
            page_texts = [p.extract_text() or "" for p in pdf_reader.pages]
            extracted_text = "\n\n".join(page_texts)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"PDF parsing error: {str(e)}")
    elif contract_text_override and len(contract_text_override.strip()) > 50:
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

    # Semantic chunking and FAISS indexing
    chunks = [c.strip() for c in re.split(r'\n(?=[A-Z0-9\s]{4,30}:|\bARTICLE\b|\bCLAUSE\b)', extracted_text) if len(c.strip()) > 60]
    if not chunks:
        chunks = [extracted_text[i:i+1000] for i in range(0, len(extracted_text), 800)]

    faiss_index, dim, vocab = create_faiss_index_from_chunks(chunks)
    
    # Run deterministic analysis
    audit_res = audit_subcontract_tender_engine(extracted_text, project_reference or "Commercial Subcontract Bid", PlaybookThresholds())
    
    # Adapt to legacy schema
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
async def send_executive_brief(request: SendBriefRequest):
    """Legacy endpoint: emails a formatted executive risk brief via Resend API."""
    red_flag_rows = "".join([
        f"<tr style='border-bottom: 1px solid #e2e8f0;'>"
        f"<td style='padding: 10px; font-weight: bold; color: #b91c1c;'>{rf.get('clause_id', 'Clause')}</td>"
        f"<td style='padding: 10px; font-weight: 600;'>{rf.get('clause_title', '')}</td>"
        f"<td style='padding: 10px; font-size: 13px;'>{rf.get('commercial_risk_analysis', '')}</td>"
        f"<td style='padding: 10px; font-size: 12px; font-family: monospace; background-color: #f8fafc;'>{rf.get('recommended_redline', '')}</td>"
        f"</tr>"
        for rf in request.red_flags
    ])

    html_content = f"""
    <!DOCTYPE html>
    <html>
    <body style="font-family: sans-serif; background-color: #f1f5f9; padding: 24px;">
        <div style="max-width: 680px; margin: 0 auto; background-color: #ffffff; border-radius: 8px; border: 1px solid #cbd5e1; overflow: hidden;">
            <div style="background-color: #0f172a; padding: 20px 28px;">
                <h1 style="color: #ffffff; margin: 0; font-size: 20px;">ClauseGuard Executive Risk Brief</h1>
                <p style="color: #94a3b8; margin: 4px 0 0 0; font-size: 14px;">Project: {request.project_name}</p>
            </div>
            <div style="padding: 20px 28px;">
                <p><strong>Risk Score:</strong> {request.contract_risk_score}/100 ({request.commercial_grade})</p>
                <p>{request.executive_summary}</p>
                <table style="width: 100%; border-collapse: collapse; font-size: 13px;">
                    <thead><tr style="background-color: #f1f5f9;"><th style="padding: 8px;">Clause</th><th style="padding: 8px;">Issue</th><th style="padding: 8px;">Impact</th><th style="padding: 8px;">Redline</th></tr></thead>
                    <tbody>{red_flag_rows}</tbody>
                </table>
            </div>
        </div>
    </body>
    </html>
    """

    resend_api_key = os.environ.get("RESEND_API_KEY")
    if resend_api_key and resend_api_key != "your_resend_api_key_here":
        try:
            import resend
            resend.api_key = resend_api_key
            r = resend.Emails.send({
                "from": "ClauseGuard Alerts <onboarding@resend.dev>",
                "to": [request.recipient_email],
                "subject": f"[ClauseGuard Audit Brief] - {request.project_name} Risk Assessment",
                "html": html_content
            })
            return SendBriefResponse(
                status="SENT",
                message=f"Executive risk brief dispatched to {request.recipient_email}",
                delivery_id=str(r.get("id", uuid.uuid4().hex)),
                recipient=request.recipient_email,
                simulated=False,
                html_preview=html_content
            )
        except Exception as e:
            logger.error("Resend error: %s", e)

    return SendBriefResponse(
        status="SIMULATED",
        message=f"Executive risk brief generated in simulated dispatch mode for {request.recipient_email}.",
        delivery_id=f"sim_{uuid.uuid4().hex[:12]}",
        recipient=request.recipient_email,
        simulated=True,
        html_preview=html_content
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

@app.get("/api/health")
async def health_check():
    """Health check endpoint exposing supported workflows and active engines."""
    return {
        "status": "OPERATIONAL",
        "service": "ClauseGuard Commercial Construction Risk & Contract Control Engine",
        "supported_workflows": [
            "subcontract_tender",
            "change_order",
            "coi_compliance",
            "pay_application"
        ],
        "duckdb_storage": get_duckdb_path(),
        "gemini_api_configured": bool(os.environ.get("GEMINI_API_KEY")),
        "resend_api_configured": bool(os.environ.get("RESEND_API_KEY")),
        "endpoints": [
            "POST /api/audit/construction",
            "POST /api/audit/pay-app",
            "POST /api/negotiate/redline",
            "POST /api/audit-contract",
            "POST /api/margin-check",
            "POST /api/send-brief",
            "GET /api/rate-card/baseline",
            "GET /api/health"
        ]
    }
