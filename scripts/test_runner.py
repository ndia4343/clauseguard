import sys
import os
import time

def log(msg):
    with open("test_trace.txt", "a") as f:
        f.write(f"{msg}\n")
    print(msg, flush=True)

log("1. Starting test runner...")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

log("2. Importing api.index...")
import api.index as idx
log("3. Imported api.index successfully!")

import asyncio
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

async def run_manual_checks():
    log("4. Running health_check...")
    h = await idx.health_check()
    log(f"5. Health check result: {h}")

    log("6. Running DuckDB rate card check...")
    rates = await idx.get_baseline_rate_card()
    log(f"7. Rate cards: {rates['total_benchmark_items']}")

    log("8. Running DuckDB margin check...")
    req = idx.MarginCheckRequest(
        project_name="15MW Solar Farm Subcontract BOQ",
        line_items=[
            idx.TenderLineItemInput(
                item_code="SOLAR-RACK-01",
                trade_discipline="Solar Mechanical / Structural",
                scope_description="Ground-mount racking pile driving & tracker mounting",
                unit_of_measure="pile",
                estimated_quantity=4800,
                tender_unit_rate=34.50
            )
        ]
    )
    m = await idx.check_margins(req)
    log(f"9. Margin check result: variance={m.net_margin_variance_amount}")

    log("10. Running FAISS contract audit...")
    a = await idx.audit_contract(
        file=None,
        project_reference="15MW High-Desert Utility Solar Subcontract",
        contract_text_override=None
    )
    log(f"11. Audit score: {a.overall_contract_risk_score}, Red flags: {len(a.red_flag_clauses)}")

    log("12. Running Send Brief...")
    b_req = idx.SendBriefRequest(
        recipient_email="commercial.director@sunshield-solar.com",
        project_name="15MW High-Desert Commercial Solar Subcontract",
        subcontractor_entity="SunShield Energy Systems Inc.",
        contract_risk_score=a.overall_contract_risk_score,
        commercial_grade=a.commercial_exposure_grade,
        total_margin_exposure=abs(m.net_margin_variance_amount),
        critical_red_flags_count=len(a.red_flag_clauses),
        high_priority_gaps_count=len(a.missing_scope_gaps),
        executive_summary=a.executive_commercial_summary,
        red_flags=[{"clause_id": "14.4", "clause_title": "LDs", "commercial_risk_analysis": "Risk", "recommended_redline": "Redline"}],
        margin_warnings=[],
        negotiation_action_items=["Cap LDs"]
    )
    b = await idx.send_executive_brief(b_req)
    log(f"13. Send Brief result: {b.status}, simulated={b.simulated}")

    log("ALL TESTS FINISHED SUCCESSFULLY!")

asyncio.run(run_manual_checks())
