import os
import sys
import pytest
from fastapi.testclient import TestClient

# Ensure root directory is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from api.index import app

@pytest.fixture
def client():
    return TestClient(app)

# ==============================================================================
# 1. HEALTH AND SERVICE DISCOVERY TESTS
# ==============================================================================
def test_health_endpoint(client):
    """Verifies that the health check returns OPERATIONAL and exposes all 4 workflows."""
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "OPERATIONAL"
    assert "subcontract_tender" in data["supported_workflows"]
    assert "change_order" in data["supported_workflows"]
    assert "coi_compliance" in data["supported_workflows"]
    assert "pay_application" in data["supported_workflows"]
    assert "POST /api/audit/construction" in data["endpoints"]
    assert "POST /api/audit/pay-app" in data["endpoints"]
    assert "POST /api/negotiate/redline" in data["endpoints"]

# ==============================================================================
# 2. WORKFLOW 1: SUBCONTRACT & TENDER AUDIT TESTS
# ==============================================================================
def test_subcontract_tender_audit_red_flags(client):
    """
    Audits commercial subcontract with:
    - Strict Pay-If-Paid condition precedent
    - Uncapped liquidated damages
    - Broad-form indemnity covering contractor's contributory negligence
    - Asymmetric termination for convenience without demobilization fees
    - Omission of material price escalation
    """
    subcontract_text = """
    COMMERCIAL EPC SOLAR SUBCONTRACT AGREEMENT
    Project: Desert Sky 20MWdc Solar PV & BESS Facility
    Contractor: Titan Industrial Constructors LLC
    Subcontractor: SunPulse Power Systems Inc.

    ARTICLE 4: PROGRESS PAYMENTS
    4.1 Payment Terms: Receipt of payment by Contractor from Project Owner shall be an express
    condition precedent to Contractor's obligation to make any progress payment or final payment to Subcontractor.
    Subcontractor explicitly agrees that it bears the insolvency and credit default risk of Owner.

    ARTICLE 9: LIQUIDATED DAMAGES FOR DELAY
    9.1 Substantial Completion: Guaranteed Substantial Completion is October 15, 2026.
    9.2 Daily Assessment: If Subcontractor fails to achieve Substantial Completion by the guaranteed date,
    Subcontractor shall pay Contractor liquidated damages of $4,500 per calendar day. Said damages shall
    accrue without financial limitation or cap, and shall not be deemed a penalty.

    ARTICLE 12: INDEMNIFICATION
    12.1 Broad Form: Subcontractor shall defend, indemnify and hold harmless Contractor and Owner from all
    claims, liabilities, damages, and defense costs arising out of the Work, regardless of whether caused in part
    by the negligence, fault, or breach of Contractor or Owner.

    ARTICLE 18: TERMINATION
    18.1 Termination for Convenience: Contractor may terminate this Subcontract for convenience at any time
    at Contractor's sole discretion without further liability, restock fees, or demobilization payment.

    ARTICLE 21: FIXED PRICE STIPULATION
    21.1 Lump Sum: The contract sum is fixed-price turnkey. Subcontractor disclaims any adjustments for labor rate
    escalation or commodity material increases.
    """

    payload = {
        "doc_type": "subcontract_tender",
        "document_text": subcontract_text,
        "project_reference": "Desert Sky 20MWdc Solar PV Facility",
        "playbook_thresholds": {
            "max_liquidated_damages_cap_pct": 10.0,
            "allow_pay_if_paid": False,
            "allow_uncapped_indemnity": False,
            "require_material_escalation": True
        }
    }

    response = client.post("/api/audit/construction", json=payload)
    assert response.status_code == 200
    res = response.json()

    assert res["doc_type"] == "subcontract_tender"
    assert res["overall_risk_score"] >= 70
    assert res["compliance_status"] == "REJECTED_NON_COMPLIANT"
    assert res["risk_grade"] == "CRITICAL_RISK (D)"
    assert res["workflow_metrics"]["pay_if_paid_detected"] is True
    assert res["workflow_metrics"]["liquidated_damages_cap_pct"] == "UNCAPPED"
    assert res["workflow_metrics"]["broad_form_indemnity_detected"] is True
    assert res["workflow_metrics"]["asymmetric_termination_detected"] is True
    assert res["workflow_metrics"]["material_escalation_clause_present"] is False

    # Check specific findings
    categories = [f["category"] for f in res["findings"]]
    assert "PAY_WHEN_PAID" in categories
    assert "LIQUIDATED_DAMAGES" in categories
    assert "UNCAPPED_INDEMNITY" in categories
    assert "TERMINATION_FOR_CONVENIENCE" in categories
    assert "SCOPE_OMISSION" in categories

    # Verify suggested redline is provided for key issues
    for f in res["findings"]:
        if f["category"] in ["PAY_WHEN_PAID", "LIQUIDATED_DAMAGES", "UNCAPPED_INDEMNITY"]:
            assert f["suggested_redline"] is not None
            assert len(f["suggested_redline"]) > 10

def test_subcontract_tender_ld_cap_breach(client):
    """Tests that liquidated damages capped at 15% triggers high risk when playbook ceiling is 10%."""
    text = """
    ARTICLE 8: LIQUIDATED DAMAGES
    Subcontractor agrees to pay liquidated damages of $2,500 per day capped at 15% of Subcontract Price.
    Payment terms: Standard 30 days.
    Indemnity: Subcontractor indemnifies to the extent of its own proportionate fault.
    """
    payload = {
        "doc_type": "subcontract_tender",
        "document_text": text,
        "project_reference": "Warehouse Civil Package",
        "playbook_thresholds": {
            "max_liquidated_damages_cap_pct": 10.0,
            "allow_pay_if_paid": False
        }
    }
    response = client.post("/api/audit/construction", json=payload)
    assert response.status_code == 200
    res = response.json()
    assert res["workflow_metrics"]["liquidated_damages_cap_pct"] == 15.0
    ld_finding = next(f for f in res["findings"] if f["category"] == "LIQUIDATED_DAMAGES")
    assert ld_finding["severity"] == "HIGH"
    assert "15%" in ld_finding["issue_title"]

# ==============================================================================
# 3. WORKFLOW 2: CHANGE ORDER & SOW VERIFICATION TESTS
# ==============================================================================
def test_change_order_markup_and_sow_overlap(client):
    """
    Audits a draft Change Order against baseline SOW:
    - Flags excessive OH&P markup (draft claims 20% vs allowable 10% OH + 5% profit = 15%)
    - Flags duplicate base scope claims (daily cleanup and standard submittals)
    - Flags schedule extension requested without CPM critical path analysis
    """
    baseline_sow = """
    SECTION 01 00 00 - BASELINE ELECTRICAL SCOPE OF WORK
    1.1 Scope Inclusions:
    - Furnish and install 35kV switchgear line-up and auxiliary control panels.
    - Preparation of all standard submittals, shop drawings, and single-line schematics.
    - Daily cleanup and continuous debris removal to designated jobsite dumpsters.
    - Trench excavation and standard bedding for 1500V DC feeders up to 36-inch invert.
    """

    change_order_draft = """
    CHANGE ORDER PROPOSAL #04 (COP-004)
    Project: Metro Commercial Battery Storage Facility
    Contractor: Apex Electric Systems LLC

    Description of Additional Work:
    Item 1: Reroute 35kV feeders around underground utility obstruction ($45,000 direct cost).
    Item 2: Overtime for daily cleanup and debris removal due to compressed shift ($8,500).
    Item 3: Expedited preparation of shop drawings and submittals for switchgear ($6,200).

    Summary of Proposed Pricing:
    - Direct Labor & Materials: $59,700
    - Overhead & Profit Markup of 20%: $11,940
    - Total Requested Change Order: $71,640

    Schedule Impact:
    Contractor requests 14 calendar days extension of project substantial completion.
    """

    payload = {
        "doc_type": "change_order",
        "document_text": change_order_draft,
        "baseline_scope_text": baseline_sow,
        "project_reference": "Metro Commercial Battery Storage",
        "playbook_thresholds": {
            "standard_overhead_markup_pct": 10.0,
            "standard_profit_markup_pct": 5.0
        }
    }

    response = client.post("/api/audit/construction", json=payload)
    assert response.status_code == 200
    res = response.json()

    assert res["doc_type"] == "change_order"
    assert res["overall_risk_score"] >= 50
    assert res["workflow_metrics"]["claimed_oh_and_p_markup_pct"] == 20.0
    assert res["workflow_metrics"]["max_allowable_oh_and_p"] == 15.0
    assert res["workflow_metrics"]["baseline_scope_overlaps_detected"] >= 2
    assert res["workflow_metrics"]["requested_schedule_days"] == 14
    assert res["workflow_metrics"]["has_cpm_time_impact_analysis"] is False

    # Check finding categories
    categories = [f["category"] for f in res["findings"]]
    assert "OH_AND_P_MARKUP" in categories
    assert "UNAUTHORIZED_SCOPE_CLAIM" in categories
    assert "SCHEDULE_EXTENSION_DISPUTE" in categories

# ==============================================================================
# 4. WORKFLOW 3: CERTIFICATE OF INSURANCE (COI) COMPLIANCE TESTS
# ==============================================================================
def test_coi_compliance_audit_deficiencies(client):
    """
    Audits ACORD Certificate of Insurance with:
    - Sub-limit GL ($500,000 occurrence vs required $1,000,000)
    - Sub-limit Umbrella ($2,000,000 vs required $5,000,000)
    - Missing Additional Insured endorsement
    - Missing Waiver of Subrogation
    - Expired policy date (05/15/2024)
    """
    coi_text = """
    ACORD CERTIFICATE OF LIABILITY INSURANCE
    PRODUCER: Horizon Risk & Insurance Brokers Inc.
    INSURED: Granite Mechanical Contractors LLC
    PROJECT: 100MW Solar Farm Civil & Mechanical Package

    COVERAGES:
    COMMERCIAL GENERAL LIABILITY:
    Policy Number: GL-984321
    Effective Date: 05/15/2023 | Expiration Date: 05/15/2024
    Limits:
    - Each Occurrence: $500,000
    - Damage to Rented Premises: $100,000
    - General Aggregate: $1,000,000
    - Products - Comp/Op Agg: $1,000,000

    AUTOMOBILE LIABILITY:
    Any Auto: $1,000,000 Combined Single Limit

    EXCESS / UMBRELLA LIABILITY:
    Policy Number: UMB-112233
    Effective Date: 01/01/2025 | Expiration Date: 01/01/2026
    Limits:
    - Each Occurrence: $2,000,000
    - Aggregate: $2,000,000

    WORKERS COMPENSATION AND EMPLOYERS' LIABILITY:
    Statutory Limits: Yes
    E.L. Each Accident: $1,000,000

    DESCRIPTION OF OPERATIONS:
    Certificate holder is listed as an interested party.
    """

    payload = {
        "doc_type": "coi_compliance",
        "document_text": coi_text,
        "project_reference": "100MW Solar Farm Civil Package",
        "playbook_thresholds": {
            "min_general_liability_per_occurrence": 1000000.0,
            "min_general_liability_aggregate": 2000000.0,
            "min_umbrella_liability": 5000000.0,
            "require_additional_insured": True,
            "require_waiver_of_subrogation": True
        }
    }

    response = client.post("/api/audit/construction", json=payload)
    assert response.status_code == 200
    res = response.json()

    assert res["doc_type"] == "coi_compliance"
    assert res["compliance_status"] == "REJECTED_NON_COMPLIANT"
    assert res["overall_risk_score"] >= 70

    metrics = res["workflow_metrics"]
    assert metrics["general_liability_listed"] is True
    assert metrics["gl_occurrence_limit"] == 500000.0
    assert metrics["gl_aggregate_limit"] == 1000000.0
    assert metrics["umbrella_limit"] == 2000000.0
    assert metrics["additional_insured_endorsed"] is False
    assert metrics["waiver_of_subrogation_endorsed"] is False
    assert len(metrics["expired_policy_dates_found"]) >= 1

    categories = [f["category"] for f in res["findings"]]
    assert "INSURANCE_DEFICIENCY" in categories
    assert "EXPIRED_POLICY" in categories

# ==============================================================================
# 5. WORKFLOW 4: DUCKDB IN-MEMORY SQL PAY APPLICATION (SOV) AUDIT TESTS
# ==============================================================================
def test_pay_application_duckdb_sov_audit(client):
    """
    Audits a commercial construction Pay Application (Schedule of Values) using DuckDB in-memory SQL:
    - Line 1: Normal progress ($500,000 scheduled, $200k previous, $100k current = 60% total)
    - Line 2: Critical Overbilling ($300,000 scheduled, $250k previous, $80k current = $330k total -> overbilled by $30,000)
    - Line 3: Front-loaded billing ($200,000 scheduled, $120k billed = 60%, but claimed field completion is 30%)
    - Retention: 10% withholding calculated via DuckDB
    - Lien waiver: Missing lien waiver flags rejection
    """
    pay_app_data = {
        "project_name": "Apex Distribution Center Building A",
        "contractor_name": "BuildCorp General Contractors",
        "subcontractor_name": "Precision Steel Erectors Inc.",
        "application_number": 4,
        "period_ending": "2026-10-31",
        "contract_sum": 1000000.0,
        "retention_rate_pct": 10.0,
        "lien_waiver_submitted": True,
        "lien_waiver_type": "CONDITIONAL_PROGRESS",
        "sov_line_items": [
            {
                "item_number": "05-100",
                "description": "Structural Steel Columns & Beams Fabrication",
                "scheduled_value": 500000.0,
                "previous_billed": 200000.0,
                "current_billed": 100000.0,
                "materials_stored": 0.0,
                "completed_pct": 60.0
            },
            {
                "item_number": "05-200",
                "description": "Metal Roof Decking & Joist Placement",
                "scheduled_value": 300000.0,
                "previous_billed": 250000.0,
                "current_billed": 80000.0,
                "materials_stored": 0.0,
                "completed_pct": 100.0
            },
            {
                "item_number": "05-300",
                "description": "Architectural Steel Stairs & Railings",
                "scheduled_value": 200000.0,
                "previous_billed": 60000.0,
                "current_billed": 60000.0,
                "materials_stored": 0.0,
                "completed_pct": 30.0
            }
        ]
    }

    response = client.post("/api/audit/pay-app", json=pay_app_data)
    assert response.status_code == 200
    res = response.json()

    assert res["project_name"] == "Apex Distribution Center Building A"
    assert res["total_scheduled_value"] == 1000000.0
    assert res["total_previous_billed"] == 510000.0
    assert res["total_current_billed"] == 240000.0
    assert res["total_billed_to_date"] == 750000.0
    assert res["percent_complete"] == 75.0

    # Overbilling detection
    assert res["overbilling_detected"] is True
    assert res["overbilled_amount"] == 30000.0  # Line 05-200: $330k - $300k = $30k

    # Retention calculation: 10% of $240,000 = $24,000
    assert res["retention_rate_pct"] == 10.0
    assert res["current_retention_withheld"] == 24000.0
    assert res["total_retention_withheld"] == 75000.0

    # Net payment recommended: $240,000 current - $24,000 retention - $30,000 overbilling = $186,000
    assert res["net_payment_recommended"] == 186000.0
    assert res["compliance_status"] == "APPROVED_AS_NOTED_WITHHOLDINGS"

    # Line item status verification
    variances = {v["item_number"]: v for v in res["line_item_variances"]}
    assert variances["05-100"]["variance_status"] == "COMPLIANT"
    assert variances["05-200"]["variance_status"] == "CRITICAL_OVERBILLING"
    assert variances["05-200"]["overbilled_amount"] == 30000.0
    assert variances["05-300"]["variance_status"] == "FRONT_LOADED_BILLING"

    # DuckDB query metrics verification
    metrics = res["duckdb_query_metrics"]
    assert metrics["total_sov_lines_queried"] == 3
    assert metrics["overbilled_lines_count"] == 1
    assert metrics["frontloaded_lines_count"] == 1
    assert metrics["duckdb_sql_execution"] == "IN_MEMORY_ISOLATED"

def test_pay_application_missing_lien_waiver_rejection(client):
    """Tests that missing lien waiver rejects pay app for rebilling/withholding."""
    data = {
        "project_name": "Solar Substation Expansion",
        "contractor_name": "PowerGrid Constructors",
        "subcontractor_name": "HighVolt Electric LLC",
        "application_number": 2,
        "period_ending": "2026-11-15",
        "contract_sum": 500000.0,
        "retention_rate_pct": 10.0,
        "lien_waiver_submitted": False,
        "lien_waiver_type": "NONE",
        "sov_line_items": [
            {
                "item_number": "16-01",
                "description": "Transformer Setting & MV Terminations",
                "scheduled_value": 500000.0,
                "previous_billed": 100000.0,
                "current_billed": 150000.0,
                "materials_stored": 0.0,
                "completed_pct": 50.0
            }
        ]
    }
    response = client.post("/api/audit/pay-app", json=data)
    assert response.status_code == 200
    res = response.json()
    assert res["missing_lien_waiver"] is True
    assert res["compliance_status"] == "REJECTED_REBILLING_REQUIRED"
    assert any("lien waiver" in f.lower() for f in res["audit_flags"])

# ==============================================================================
# 6. NEGOTIATION & REDLINE ENGINE TESTS
# ==============================================================================
def test_negotiate_redline_generation(client):
    """
    Tests automated generation of redlined replacement clauses and commercial pushback email
    for flagged contract clauses.
    """
    req_data = {
        "project_name": "Mojave 50MW Solar EPC Package",
        "subcontractor_or_vendor_entity": "SunShield Energy Systems Inc.",
        "contractor_or_owner_entity": "Apex Commercial Constructors LLC",
        "flagged_findings": [
            {
                "clause_or_item_id": "Clause 8.3",
                "issue_category": "PAY_WHEN_PAID",
                "original_text_or_claim": "Receipt of payment from Owner is express condition precedent to Subcontractor payment.",
                "commercial_concern": "Shifts Owner insolvency risk to Subcontractor."
            },
            {
                "clause_or_item_id": "Clause 14.3",
                "issue_category": "LIQUIDATED_DAMAGES",
                "original_text_or_claim": "Subcontractor pays $5,000 per calendar day uncapped.",
                "commercial_concern": "Unlimited financial exposure exceeds project gross margin."
            },
            {
                "clause_or_item_id": "CO-01",
                "issue_category": "OVERHEAD_PROFIT_MARKUP",
                "original_text_or_claim": "Claimed 20% markup on change orders.",
                "commercial_concern": "Exceeds standard 10% OH and 5% profit ceiling."
            }
        ],
        "negotiation_tone": "FIRM_COMMERCIAL",
        "subcontractor_leverage": "BALANCED"
    }

    response = client.post("/api/negotiate/redline", json=req_data)
    assert response.status_code == 200
    res = response.json()

    assert res["project_name"] == "Mojave 50MW Solar EPC Package"
    assert len(res["redlined_clauses"]) == 3

    # Check redline strike and insert
    pwp_redline = next(r for r in res["redlined_clauses"] if r["clause_id"] == "Clause 8.3")
    assert "condition precedent" in pwp_redline["strike_through_text"].lower()
    assert "thirty (30) days" in pwp_redline["insert_replacement_text"]
    assert len(pwp_redline["commercial_fallbacks"]) >= 1

    ld_redline = next(r for r in res["redlined_clauses"] if r["clause_id"] == "Clause 14.3")
    assert "five percent (5%)" in ld_redline["insert_replacement_text"]

    markup_redline = next(r for r in res["redlined_clauses"] if r["clause_id"] == "CO-01")
    assert "ten percent (10%)" in markup_redline["insert_replacement_text"]

    # Check formatted pushback email
    email = res["pushback_email"]
    assert "Mojave 50MW Solar EPC Package" in email["subject"]
    assert "SunShield Energy Systems Inc." in email["body_text"]
    assert "Apex Commercial Constructors LLC" in email["body_text"]
    assert "Clause 8.3" in email["body_text"]
    assert "Clause 14.3" in email["body_text"]

# ==============================================================================
# 7. BACKWARD COMPATIBILITY TESTS
# ==============================================================================
def test_legacy_baseline_rate_card(client):
    """Verifies existing GET /api/rate-card/baseline returns pre-seeded DuckDB rates."""
    response = client.get("/api/rate-card/baseline")
    assert response.status_code == 200
    data = response.json()
    assert data["total_benchmark_items"] >= 8
    assert any("SOLAR-RACK-01" in item["item_code"] for item in data["rate_cards"])

def test_legacy_margin_check(client):
    """Verifies existing POST /api/margin-check against DuckDB rate cards."""
    payload = {
        "project_name": "Solar Subcontract Tender BOQ",
        "line_items": [
            {
                "item_code": "SOLAR-RACK-01",
                "trade_discipline": "Solar Mechanical / Structural",
                "scope_description": "Ground-mount racking pile driving",
                "unit_of_measure": "pile",
                "estimated_quantity": 1000,
                "tender_unit_rate": 35.0  # Below baseline $55.00
            }
        ]
    }
    response = client.post("/api/margin-check", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["items_analyzed_count"] == 1
    assert data["underpriced_items_count"] == 1
    assert data["overall_tender_margin_health"] in ["AT_RISK", "COMPRESSED"]
