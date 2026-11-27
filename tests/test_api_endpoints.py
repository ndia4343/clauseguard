import os
import sys
import asyncio
import io

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi import UploadFile
from api.index import (
    audit_contract,
    check_margins,
    send_executive_brief,
    get_baseline_rate_card,
    health_check,
    MarginCheckRequest,
    TenderLineItemInput,
    SendBriefRequest
)

async def run_tests():
    print("--- 1. Testing GET /api/health ---")
    h = await health_check()
    assert h["status"] == "OPERATIONAL"
    print("[PASS] Health Check:", h)

    print("\n--- 2. Testing DuckDB Rate Card Initializer & Benchmarks ---")
    rates = await get_baseline_rate_card()
    assert rates["total_benchmark_items"] >= 5
    print(f"[PASS] Pre-seeded {rates['total_benchmark_items']} trade rate cards in DuckDB")
    for r in rates["rate_cards"][:3]:
        print(f"  * {r['item_code']}: {r['scope_description'][:40]}... (Baseline: ${r['baseline_cost_rate']}/{r['unit_of_measure']})")

    print("\n--- 3. Testing POST /api/audit-contract with Subcontract Text & FAISS Indexing ---")
    pdf_path = "public/sample_subcontract.pdf"
    assert os.path.exists(pdf_path), f"File {pdf_path} does not exist"
    
    # Read PDF text using pypdf to verify serverless pypdf extraction
    import pypdf
    pdf_reader = pypdf.PdfReader(pdf_path)
    extracted_pdf_text = "\n\n".join([page.extract_text() for page in pdf_reader.pages])
    assert len(extracted_pdf_text) > 100
    print(f"  * Extracted {len(pdf_reader.pages)} pages ({len(extracted_pdf_text)} chars) with pypdf")

    audit_res = await audit_contract(
        file=None,
        project_reference="15MW High-Desert Commercial Solar Subcontract",
        contract_text_override=extracted_pdf_text
    )
    assert audit_res.total_pages_scanned >= 1
    assert audit_res.faiss_chunks_indexed >= 1
    assert len(audit_res.red_flag_clauses) >= 2
    assert len(audit_res.missing_scope_gaps) >= 2
    assert audit_res.uncapped_liability_detected is True
    print(f"[PASS] Audit Pipeline & FAISS CPU Vector Index Succeeded:")
    print(f"  - Pages Scanned: {audit_res.total_pages_scanned}, FAISS Chunks Indexed: {audit_res.faiss_chunks_indexed}")
    print(f"  - Risk Score: {audit_res.overall_contract_risk_score}/100 ({audit_res.commercial_exposure_grade})")
    print(f"  - Liquidated Damages Daily Exposure: {audit_res.liquidated_damages_daily_exposure}")
    print(f"  - Red Flags Flagged: {len(audit_res.red_flag_clauses)}")
    for rf in audit_res.red_flag_clauses:
        print(f"    * [{rf.severity}] {rf.clause_id} - {rf.clause_title}")
    print(f"  - Missing Scope Gaps: {len(audit_res.missing_scope_gaps)}")
    for gap in audit_res.missing_scope_gaps:
        print(f"    * [{gap.severity}] {gap.gap_id} ({gap.trade_discipline}): {gap.missing_scope_title}")

    print("\n--- 4. Testing POST /api/margin-check against DuckDB Rate Card ---")
    margin_req = MarginCheckRequest(
        project_name="15MW Solar Farm Subcontract BOQ",
        line_items=[
            TenderLineItemInput(
                item_code="SOLAR-RACK-01",
                trade_discipline="Solar Mechanical / Structural",
                scope_description="Ground-mount racking pile driving, torque tube alignment & tracker motor mounting",
                unit_of_measure="pile",
                estimated_quantity=4800,
                tender_unit_rate=34.50
            ),
            TenderLineItemInput(
                item_code="SOLAR-DC-01",
                trade_discipline="Solar Electrical Balance of System (EBOS)",
                scope_description="1500V DC underground trenching (36-inch depth), sand encasement & direct-burial cable pull",
                unit_of_measure="linear_ft",
                estimated_quantity=42000,
                tender_unit_rate=22.00
            ),
            TenderLineItemInput(
                item_code="SOLAR-INV-01",
                trade_discipline="Solar Electrical Balance of System (EBOS)",
                scope_description="Central inverter skid rigging, seismic bolting, DC combiner termination & auxiliary feeds",
                unit_of_measure="inverter_unit",
                estimated_quantity=6,
                tender_unit_rate=5100.00
            )
        ]
    )
    margin_res = await check_margins(margin_req)
    assert margin_res.items_analyzed_count == 3
    assert margin_res.underpriced_items_count >= 1
    assert margin_res.net_margin_variance_amount < 0
    assert margin_res.overall_tender_margin_health in ["AT_RISK", "COMPRESSED"]
    print(f"[PASS] DuckDB Margin Engine Succeeded:")
    print(f"  - Total Tender Sum: ${margin_res.total_tender_contract_value:,.2f}")
    print(f"  - Baseline Cost Requirement: ${margin_res.total_baseline_cost_requirement:,.2f}")
    print(f"  - Net Variance: ${margin_res.net_margin_variance_amount:,.2f} ({margin_res.net_margin_variance_percentage:.1f}%)")
    print(f"  - Underpriced Items Flagged: {margin_res.underpriced_items_count}")
    for item in margin_res.evaluated_items:
        print(f"    * {item.item_code}: Tender ${item.tender_unit_rate:.2f} vs DuckDB Baseline ${item.baseline_cost_rate:.2f} [{item.risk_classification}]")

    print("\n--- 5. Testing POST /api/send-brief with Resend Dispatch / Simulation ---")
    brief_req = SendBriefRequest(
        recipient_email="commercial.director@sunshield-solar.com",
        project_name="15MW High-Desert Commercial Solar Subcontract",
        subcontractor_entity="SunShield Energy Systems Inc.",
        contract_risk_score=84,
        commercial_grade="CRITICAL_RISK (D)",
        total_margin_exposure=284500.0,
        critical_red_flags_count=len(audit_res.red_flag_clauses),
        high_priority_gaps_count=len(audit_res.missing_scope_gaps),
        executive_summary=audit_res.executive_commercial_summary,
        red_flags=[
            {
                "clause_id": rf.clause_id,
                "clause_title": rf.clause_title,
                "commercial_risk_analysis": rf.commercial_risk_analysis,
                "recommended_redline": rf.recommended_redline
            }
            for rf in audit_res.red_flag_clauses
        ],
        margin_warnings=[
            {
                "scope_description": item.scope_description,
                "margin_exposure_shortfall": item.margin_exposure_shortfall,
                "procurement_recommendation": item.procurement_recommendation
            }
            for item in margin_res.evaluated_items if item.margin_exposure_shortfall > 0
        ],
        negotiation_action_items=[
            "[Priority 1] Strike Pay-If-Paid condition precedent",
            "[Priority 2] Cap Liquidated Damages at 5% of Subcontract Price",
            "[Priority 3] Attach Geotechnical Rock Refusal Addendum"
        ]
    )
    brief_res = await send_executive_brief(brief_req)
    assert brief_res.status in ["SENT", "SIMULATED"]
    assert brief_res.html_preview and len(brief_res.html_preview) > 500
    print(f"[PASS] Executive Brief Engine Succeeded:")
    print(f"  - Dispatch Status: {brief_res.status}")
    print(f"  - Reference ID: {brief_res.delivery_id}")
    print(f"  - Recipient: {brief_res.recipient}")
    print(f"  - HTML Email Length: {len(brief_res.html_preview)} bytes")

    print("\n=======================================================")
    print("ALL 5 ENDPOINTS TESTED AND VERIFIED WITH 100% SUCCESS!")
    print("=======================================================")

if __name__ == "__main__":
    asyncio.run(run_tests())
