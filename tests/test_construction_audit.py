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
# 1. HEALTH AND GLOBAL PLAYBOOKS ENDPOINTS
# ==============================================================================
def test_health_and_playbooks_endpoint(client):
    """Verifies that health check and global construction playbooks return operational status."""
    h_res = client.get("/api/health")
    assert h_res.status_code == 200
    h_data = h_res.json()
    assert h_data["status"] == "OPERATIONAL"
    assert "FIDIC" in h_data["supported_contract_standards"]
    assert "JCT" in h_data["supported_contract_standards"]
    assert "NEC" in h_data["supported_contract_standards"]
    assert "AIA" in h_data["supported_contract_standards"]
    assert "Bespoke" in h_data["supported_contract_standards"]
    assert "GBP" in h_data["supported_currencies"]
    assert "AED" in h_data["supported_currencies"]
    assert "USD" in h_data["supported_currencies"]

    p_res = client.get("/api/construction/playbooks")
    assert p_res.status_code == 200
    p_data = p_res.json()
    assert "FIDIC" in p_data["playbooks"]
    assert "JCT" in p_data["playbooks"]
    assert "NEC" in p_data["playbooks"]
    assert "AIA" in p_data["playbooks"]
    assert p_data["playbooks"]["FIDIC"]["default_currency"] == "AED"
    assert p_data["playbooks"]["JCT"]["default_currency"] == "GBP"
    assert p_data["playbooks"]["AIA"]["default_currency"] == "USD"

# ==============================================================================
# 2. USD SCENARIO: SUBCONTRACT TENDER AUDIT (AIA / COMMERCIAL SOLAR & EPC)
# ==============================================================================
def test_usd_subcontract_tender_audit(client):
    """
    USD Scenario (AIA Commercial Subcontract):
    - Strict Pay-If-Paid condition precedent shifting owner credit default
    - Uncapped liquidated damages for delay ($5,000/day)
    - Unilateral contra-charges / back-charges without 48-hour cure notice
    - Broad-form indemnity covering general contractor's contributory fault
    - Asymmetric termination for convenience without demobilization compensation
    - Omission of copper/steel price escalation
    - Scope interface ambiguity on debris haul-off and temporary site power
    """
    subcontract_text = """
    COMMERCIAL EPC SOLAR & BATTERY SUBCONTRACT AGREEMENT
    Project: High-Desert 50MW Solar & 20MW BESS Storage Facility
    Contractor: Apex Commercial Constructors LLC
    Subcontractor: SunShield Energy Systems Inc.

    ARTICLE 4: PAYMENT AND TIMING
    4.1 Pay-When-Paid Condition Precedent: Receipt of payment by Contractor from Project Owner
    shall be an express condition precedent to Contractor's obligation to make any progress payment or
    final payment to Subcontractor. Subcontractor explicitly assumes the risk of Owner insolvency or credit default.

    ARTICLE 9: SCHEDULE, DELAYS AND LIQUIDATED DAMAGES
    9.1 Time of Essence: Guaranteed Substantial Completion Date is November 1, 2026.
    9.2 Liquidated Damages: If Subcontractor fails to achieve Substantial Completion by the guaranteed date,
    Subcontractor shall pay Contractor liquidated damages of $5,000 per calendar day. Said damages shall
    accrue without financial limitation or cap, and are not subject to any maximum liability ceiling.

    ARTICLE 11: CONTRA-CHARGES AND BACK-CHARGES
    11.1 Re-work and Deductions: Contractor reserves the right to back-charge Subcontractor for any cleanup,
    punchlist re-work, or corrective tasks at Contractor's discretion without notice, and deduct from any monies due.

    ARTICLE 14: INDEMNIFICATION
    14.1 Broad Form: Subcontractor shall defend, indemnify and hold harmless Contractor and Owner from all
    claims, liabilities, and defense costs arising out of the Work, regardless of whether caused in part
    by the negligence, fault, or breach of Contractor or Owner.

    ARTICLE 18: TERMINATION
    18.1 Termination for Convenience: Contractor may terminate this Subcontract for convenience at any time
    at Contractor's sole discretion without further liability, restock fees, or demobilization payment.

    ARTICLE 22: SCOPE AND SITE INTERFACES
    22.1 General Housekeeping: Subcontractor is responsible for cleanup, temporary power, dumpster haul-off,
    and patching behind other trades.
    22.2 Lump Sum: Contract sum is strictly fixed-price with no material price escalation for copper or structural steel.
    """

    payload = {
        "doc_type": "subcontract_tender",
        "currency": "USD",
        "contract_standard": "AIA",
        "document_text": subcontract_text,
        "project_reference": "High-Desert 50MW Solar & BESS",
        "playbook_thresholds": {
            "currency": "USD",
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
    assert res["currency"] == "USD"
    assert res["contract_standard"] == "AIA"
    assert res["overall_risk_score"] >= 70
    assert res["compliance_status"] == "REJECTED_NON_COMPLIANT"
    assert res["risk_grade"] == "CRITICAL_RISK (D)"

    # Verify workflow metrics
    metrics = res["workflow_metrics"]
    assert metrics["pay_if_paid_detected"] is True
    assert metrics["liquidated_damages_cap_pct"] == "UNCAPPED"
    assert metrics["has_48h_cure_notice"] is False
    assert metrics["broad_form_indemnity_detected"] is True
    assert metrics["asymmetric_termination_detected"] is True
    assert metrics["material_escalation_clause_present"] is False

    # Verify key finding categories
    categories = [f["category"] for f in res["findings"]]
    assert "PAY_WHEN_PAID" in categories
    assert "LIQUIDATED_DAMAGES" in categories
    assert "CONTRA_CHARGES" in categories
    assert "UNCAPPED_INDEMNITY" in categories
    assert "TERMINATION_FOR_CONVENIENCE" in categories
    assert "SCOPE_OMISSION" in categories
    assert "SCOPE_BOUNDARY_AMBIGUITY" in categories

    # Verify plain commercial director pushback draft
    assert res["pushback_draft"] is not None
    assert "AIA Commercial Review" in res["pushback_draft"]["subject"]
    assert "pay-if-paid" in res["pushback_draft"]["body_text"]
    assert "48-hour" in res["pushback_draft"]["body_text"]

# ==============================================================================
# 3. GBP SCENARIO: CHANGE ORDER / VARIATION AUDIT (JCT / NEC4 COMMERCIAL)
# ==============================================================================
def test_gbp_change_order_jct_eot_and_markup(client):
    """
    GBP Scenario (JCT / NEC Commercial Fit-Out & Plant in Central London):
    - Currency: GBP (£)
    - Draft Variation claims 20% OH&P markup (violates 10% OH + 5% profit = 15% contract cap)
    - Out-of-scope claim overlaps with base contract SOW (daily cleanup and standard submittals)
    - Unpriced extra scope slipped into an RFI answer (reroute high-voltage duct at no additional cost)
    - Release wording that waives Extension of Time (EOT) and direct loss and expense rights
    """
    baseline_sow = """
    JCT DESIGN & BUILD SECTION 02 - MECHANICAL & ELECTRICAL WORKS
    1. Scope Inclusions:
    - Primary 11kV transformer installation and busbar trunking.
    - Preparation of standard submittals, shop drawings, and single-line schematics.
    - Daily cleanup and continuous debris removal to designated site dumpsters.
    """

    variation_text = """
    VARIATION QUOTATION #03 (VQ-003) - PLANT ROOM MODIFICATIONS
    Project: London City Core Commercial Office Redevelopment
    Main Contractor: Thames Gateway Constructors Ltd
    Trade Contractor: Sterling Mechanical & Electrical Ltd
    Currency: GBP (£)

    Item 1: RFI Response #14 directs rerouting of 11kV busbar ductwork 'at no additional cost to Owner' (£18,500 direct cost).
    Item 2: Overtime for daily cleanup and debris removal following weekend shifts (£4,200).
    Item 3: Preparation of shop drawings and submittals for altered distribution switchboards (£3,800).

    Financial Summary:
    - Direct Labor & Materials: £26,500
    - Overhead & Profit Markup at 20%: £5,300
    - Total Variation Value: £31,800

    Schedule & Commercial Terms:
    Acceptance of this Variation Quote constitutes full and final settlement of all time and cost claims;
    Trade Contractor waives all rights to EOT, delay compensation, or direct loss and expense.
    """

    payload = {
        "doc_type": "change_order",
        "currency": "GBP",
        "contract_standard": "JCT",
        "document_text": variation_text,
        "baseline_scope_text": baseline_sow,
        "project_reference": "London City Core Office Redevelopment",
        "playbook_thresholds": {
            "currency": "GBP",
            "standard_overhead_markup_pct": 10.0,
            "standard_profit_markup_pct": 5.0
        }
    }

    response = client.post("/api/audit/construction", json=payload)
    assert response.status_code == 200
    res = response.json()

    assert res["doc_type"] == "change_order"
    assert res["currency"] == "GBP"
    assert res["contract_standard"] == "JCT"
    assert res["overall_risk_score"] >= 60

    metrics = res["workflow_metrics"]
    assert metrics["claimed_oh_and_p_markup_pct"] == 20.0
    assert metrics["max_allowable_oh_and_p"] == 15.0
    assert metrics["baseline_scope_overlaps_detected"] >= 2
    assert metrics["unpriced_rfi_scope_detected"] is True
    assert metrics["eot_waiver_clause_detected"] is True

    # Verify findings
    categories = [f["category"] for f in res["findings"]]
    assert "OH_AND_P_MARKUP" in categories
    assert "UNAUTHORIZED_SCOPE_CLAIM" in categories
    assert "UNPRICED_RFI_EXTRA" in categories
    assert "EOT_RIGHTS_WAIVER" in categories

# ==============================================================================
# 4. AED SCENARIO: COI COMPLIANCE & SITE CLEARANCE (FIDIC DUBAI / MIDDLE EAST)
# ==============================================================================
def test_aed_coi_compliance_fidic(client):
    """
    AED Scenario (FIDIC Commercial Infrastructure in UAE):
    - Currency: AED
    - Public Liability: AED 1,000,000 occurrence limit (below AED 2,000,000 requirement)
    - Missing Principal's Indemnity / Additional Insured endorsement
    - Missing Waiver of Subrogation
    - Expired policy date (lapsed 05/15/2024)
    - Returns actionable verdict: 'Hold Mobilization'
    """
    coi_text = """
    CERTIFICATE OF INSURANCE / BROKER SCHEDULE
    Insured: Al-Futtaim Civil Contracting LLC
    Project: Dubai Marina Commercial Towers EPC Package
    Governing Standard: FIDIC Conditions of Contract (Silver Book)
    Currency: AED

    POLICY 1: PUBLIC LIABILITY INSURANCE
    Policy Number: PL-DXB-98765
    Effective Date: 05/15/2023 | Expiration Date: 05/15/2024
    Limits of Liability:
    - Any One Occurrence Limit: AED 1,000,000
    - In the Aggregate: AED 2,000,000

    POLICY 2: EMPLOYER'S LIABILITY / WORKMEN'S COMPENSATION
    Policy Number: WC-DXB-54321
    Effective Date: 01/01/2025 | Expiration Date: 01/01/2026
    Statutory Limits under UAE Federal Labor Law No. 33 of 2021.

    POLICY 3: EXCESS UMBRELLA LIABILITY
    Policy Number: UMB-DXB-1122
    Occurrence Limit: AED 2,500,000

    SPECIAL CONDITIONS:
    Certificate holder is noted as interested party.
    """

    payload = {
        "doc_type": "coi_compliance",
        "currency": "AED",
        "contract_standard": "FIDIC",
        "document_text": coi_text,
        "project_reference": "Dubai Marina Commercial Towers",
        "playbook_thresholds": {
            "currency": "AED",
            "min_general_liability_per_occurrence": 2000000.0,
            "min_umbrella_liability": 5000000.0,
            "require_additional_insured": True,
            "require_waiver_of_subrogation": True
        }
    }

    response = client.post("/api/audit/construction", json=payload)
    assert response.status_code == 200
    res = response.json()

    assert res["doc_type"] == "coi_compliance"
    assert res["currency"] == "AED"
    assert res["contract_standard"] == "FIDIC"
    assert res["site_clearance_verdict"] == "Hold Mobilization"
    assert res["compliance_status"] == "REJECTED_NON_COMPLIANT"

    metrics = res["workflow_metrics"]
    assert metrics["general_liability_listed"] is True
    assert metrics["gl_occurrence_limit"] == 1000000.0
    assert metrics["umbrella_limit"] == 2500000.0
    assert metrics["additional_insured_endorsed"] is False
    assert metrics["waiver_of_subrogation_endorsed"] is False
    assert len(metrics["expired_policy_dates_found"]) >= 1

    categories = [f["category"] for f in res["findings"]]
    assert "INSURANCE_DEFICIENCY" in categories
    assert "EXPIRED_POLICY" in categories

# ==============================================================================
# 5. DUCKDB SQL PAY APPLICATION AUDITS (USD & GBP)
# ==============================================================================
def test_duckdb_pay_application_usd(client):
    """
    USD Scenario (AIA G702/G703 SOV Audit via DuckDB SQL):
    - Cumulative overbilling on roof decking ($30,000 over scheduled value)
    - Front-loaded billing on architectural steel (billed 60% vs 30% physical completion)
    - 10% retention calculation: $24,000
    - Net payment calculation with deductions: $186,000
    """
    pay_app_data = {
        "project_name": "Apex Distribution Center Building A",
        "currency": "USD",
        "contract_standard": "AIA",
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

    assert res["currency"] == "USD"
    assert res["contract_standard"] == "AIA"
    assert res["formatted_contract_sum"] == "$1,000,000.00"
    assert res["overbilling_detected"] is True
    assert res["overbilled_amount"] == 30000.0
    assert res["formatted_overbilled_amount"] == "$30,000.00"
    assert res["current_retention_withheld"] == 24000.0
    assert res["formatted_current_retention_withheld"] == "$24,000.00"
    assert res["net_payment_recommended"] == 186000.0
    assert res["formatted_net_payment_recommended"] == "$186,000.00"

def test_duckdb_pay_application_gbp(client):
    """
    GBP Scenario (JCT Interim Valuation in London):
    - Currency: GBP (£)
    - 5% JCT retention withholding rate
    - Overbilling on line 02-01 by £15,000
    - Verifies £ currency formatting
    """
    pay_app_data = {
        "project_name": "Canary Wharf Office Fit-Out",
        "currency": "GBP",
        "contract_standard": "JCT",
        "contractor_name": "London City Builders Ltd",
        "subcontractor_name": "Canary Drylining Ltd",
        "application_number": 3,
        "period_ending": "2026-11-30",
        "contract_sum": 500000.0,
        "retention_rate_pct": 5.0,
        "lien_waiver_submitted": True,
        "lien_waiver_type": "STATUTORY_DECLARATION",
        "sov_line_items": [
            {
                "item_number": "02-01",
                "description": "Acoustic Partition Wall Construction",
                "scheduled_value": 200000.0,
                "previous_billed": 150000.0,
                "current_billed": 65000.0,
                "materials_stored": 0.0,
                "completed_pct": 100.0
            },
            {
                "item_number": "02-02",
                "description": "Suspended Mineral Fiber Ceiling Tiles",
                "scheduled_value": 300000.0,
                "previous_billed": 100000.0,
                "current_billed": 80000.0,
                "materials_stored": 0.0,
                "completed_pct": 60.0
            }
        ]
    }

    response = client.post("/api/audit/pay-app", json=pay_app_data)
    assert response.status_code == 200
    res = response.json()

    assert res["currency"] == "GBP"
    assert res["formatted_contract_sum"] == "£500,000.00"
    assert res["overbilling_detected"] is True
    assert res["overbilled_amount"] == 15000.0
    assert res["formatted_overbilled_amount"] == "£15,000.00"
    # 5% retention on £145,000 current = £7,250
    assert res["current_retention_withheld"] == 7250.0
    assert res["formatted_current_retention_withheld"] == "£7,250.00"
    # Net recommended: £145,000 - £7,250 retention - £15,000 overbilling = £122,750
    assert res["net_payment_recommended"] == 122750.0
    assert res["formatted_net_payment_recommended"] == "£122,750.00"

def test_pay_application_missing_lien_waiver_rejection(client):
    """Verifies that missing lien waiver / statutory declaration halts fund release."""
    data = {
        "project_name": "Highway Interchange Works",
        "currency": "USD",
        "contract_standard": "AIA",
        "contractor_name": "Interstate Paving LLC",
        "subcontractor_name": "Bridge Deck Reinforcing Inc.",
        "application_number": 2,
        "period_ending": "2026-11-15",
        "contract_sum": 400000.0,
        "retention_rate_pct": 10.0,
        "lien_waiver_submitted": False,
        "lien_waiver_type": "NONE",
        "sov_line_items": [
            {
                "item_number": "03-01",
                "description": "Cast-in-Place Concrete Parapets",
                "scheduled_value": 400000.0,
                "previous_billed": 100000.0,
                "current_billed": 100000.0,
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

# ==============================================================================
# 6. NEGOTIATE REDLINE GENERATION TESTS (MULTI-CURRENCY & VOICE)
# ==============================================================================
def test_negotiate_redline_global_builder(client):
    """
    Tests negotiation redlines and pushback email generation in the direct voice of a Commercial Director.
    """
    req_data = {
        "project_name": "Dubai Marina Commercial Infrastructure",
        "currency": "AED",
        "contract_standard": "FIDIC",
        "subcontractor_or_vendor_entity": "Emirates Electrical Contracting LLC",
        "contractor_or_owner_entity": "Arabian Main Contractors PJSC",
        "flagged_findings": [
            {
                "clause_or_item_id": "Sub-Clause 14.7",
                "issue_category": "PAY_WHEN_PAID",
                "original_text_or_claim": "Receipt of payment from Employer is express condition precedent to payment.",
                "commercial_concern": "Shifts Employer credit default directly to our ledger."
            },
            {
                "clause_or_item_id": "Sub-Clause 8.7",
                "issue_category": "LIQUIDATED_DAMAGES",
                "original_text_or_claim": "Subcontractor pays delay damages uncapped without maximum ceiling.",
                "commercial_concern": "Unlimited financial exposure exceeds our entire 6% job margin."
            },
            {
                "clause_or_item_id": "Clause 11.2",
                "issue_category": "CONTRA_CHARGES",
                "original_text_or_claim": "Main Contractor may back-charge Subcontractor without notice.",
                "commercial_concern": "Unilateral contra-charges without 48-hour inspection notice."
            }
        ],
        "negotiation_tone": "FIRM_COMMERCIAL",
        "subcontractor_leverage": "BALANCED"
    }

    response = client.post("/api/negotiate/redline", json=req_data)
    assert response.status_code == 200
    res = response.json()

    assert res["project_name"] == "Dubai Marina Commercial Infrastructure"
    assert res["currency"] == "AED"
    assert res["contract_standard"] == "FIDIC"
    assert len(res["redlined_clauses"]) == 3

    pwp_redline = next(r for r in res["redlined_clauses"] if r["clause_id"] == "Sub-Clause 14.7")
    assert "thirty (30) days" in pwp_redline["insert_replacement_text"]
    assert "financing institution" in pwp_redline["plain_english_rationale"].lower()

    contra_redline = next(r for r in res["redlined_clauses"] if r["clause_id"] == "Clause 11.2")
    assert "forty-eight (48) hours" in contra_redline["insert_replacement_text"]

    email = res["pushback_email"]
    assert "FIDIC Commercial Addendum" in email["subject"]
    assert "Emirates Electrical Contracting LLC" in email["body_text"]
    assert "Arabian Main Contractors PJSC" in email["body_text"]
    assert "Commercial Director" in email["body_text"]

# ==============================================================================
# 7. BACKWARD COMPATIBILITY TESTS
# ==============================================================================
def test_legacy_baseline_rate_card(client):
    response = client.get("/api/rate-card/baseline")
    assert response.status_code == 200
    data = response.json()
    assert data["total_benchmark_items"] >= 8

def test_legacy_margin_check(client):
    payload = {
        "project_name": "Solar Subcontract Tender BOQ",
        "line_items": [
            {
                "item_code": "SOLAR-RACK-01",
                "trade_discipline": "Solar Mechanical / Structural",
                "scope_description": "Ground-mount racking pile driving",
                "unit_of_measure": "pile",
                "estimated_quantity": 1000,
                "tender_unit_rate": 35.0
            }
        ]
    }
    response = client.post("/api/margin-check", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["items_analyzed_count"] == 1
    assert data["underpriced_items_count"] == 1
