import os
import sys
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from api.index import app
from api.evidence_integrity import (
    build_page_map_from_pages,
    build_page_map_from_text,
    extract_source_excerpt,
    find_nearest_clause_reference,
    verify_and_anchor_evidence,
    get_page_number_for_offset
)

@pytest.fixture
def client():
    return TestClient(app)

# ==============================================================================
# 1. TEST VERBATIM EXCERPT EXTRACTION FROM ACTUAL DOCUMENT
# ==============================================================================
def test_exact_source_quote_matches_document(client):
    """
    Verifies that every finding's verbatim_excerpt is an exact slice of the
    submitted document text, with preserved clause reference and page number.
    """
    doc_text = """
    ARTICLE 4: PAYMENT AND LIQUIDATED DAMAGES
    4.1 Pay-When-Paid: Contractor shall only pay Subcontractor if and when Contractor
    receives full payment from the Owner for the designated billing period.
    4.2 Delay Penalties: Liquidated damages shall be assessed at $10,000 per day without any cap.

    ARTICLE 11: INDEMNITY
    11.1 Broad Form: Subcontractor agrees to defend and indemnify Contractor regardless of
    whether Contractor's sole negligence caused the incident.
    """

    res = client.post("/api/audit/construction", json={
        "doc_type": "subcontract_tender",
        "currency": "USD",
        "contract_standard": "AIA",
        "document_text": doc_text,
        "project_reference": "Evidence Test Project"
    })
    assert res.status_code == 200
    data = res.json()

    findings = data["findings"]
    assert len(findings) >= 3

    for f in findings:
        if not f.get("is_omission") and f.get("verbatim_excerpt"):
            # MUST be an exact verbatim substring of the document
            excerpt = f["verbatim_excerpt"]
            assert excerpt in doc_text, f"Excerpt '{excerpt}' not found in source document!"
            assert f["evidence_status"] == "VERIFIED_EXCERPT"
            assert f["page_number"] is not None
            assert f["page_number"] >= 1
            # Clause reference must be detected
            if "Pay-When-Paid" in f["issue_title"]:
                assert "Article 4" in f.get("clause_reference", "") or "4.1" in f.get("clause_reference", "")
            elif "Broad-Form" in f["issue_title"]:
                assert "Article 11" in f.get("clause_reference", "") or "11.1" in f.get("clause_reference", "")

# ==============================================================================
# 2. TEST REJECTION / SANITIZATION OF FABRICATED AI QUOTATIONS
# ==============================================================================
def test_reject_fabricated_quote_not_in_document():
    """
    Verifies that verify_and_anchor_evidence rejects a fabricated quote that
    does NOT exist in the document, reclassifying it as UNVERIFIED_RISK and
    stripping the invented quotation.
    """
    doc_text = """
    ARTICLE 1: SCOPE OF SERVICES
    Subcontractor shall furnish all labor and materials for commercial drywall installation.
    All work shall comply with ASTM standards.
    """

    fabricated_finding = {
        "finding_id": "TEST-FAKE-01",
        "category": "PAY_WHEN_PAID",
        "severity": "CRITICAL",
        "issue_title": "Contingent Payment Clause",
        "verbatim_excerpt": "Subcontractor assumes all risk of Owner bankruptcy and shall never be paid if Owner defaults.",
        "commercial_impact": "Severe credit risk exposure.",
        "policy_or_threshold_breached": "No pay-if-paid permitted.",
        "recommended_action": "Strike clause."
    }

    cleaned = verify_and_anchor_evidence(fabricated_finding, doc_text)

    # Must NOT retain the fabricated quote
    assert cleaned["verbatim_excerpt"] is None, "Fabricated quote was not stripped!"
    assert cleaned["evidence_status"] == "UNVERIFIED_RISK"
    assert cleaned["is_omission"] is True
    assert "Evidence Note: Verbatim supporting excerpt could not be verified" in cleaned["commercial_risk_analysis"]

# ==============================================================================
# 3. TEST RE-ANCHORING PARAPHRASED QUOTES TO ACTUAL SOURCE TEXT
# ==============================================================================
def test_reanchor_paraphrased_quote_to_source():
    """
    Verifies that if an LLM paraphrases a sentence that genuinely exists in the contract,
    verify_and_anchor_evidence re-anchors verbatim_excerpt to the exact source sentence.
    """
    source_sentence = "Liquidated damages shall accrue at five thousand dollars per calendar day without limitation."
    doc_text = f"ARTICLE 9: DELAY\n9.1 {source_sentence}\nARTICLE 10: NOTICES"

    paraphrased_finding = {
        "finding_id": "TEST-PARAPHRASE-01",
        "category": "LIQUIDATED_DAMAGES",
        "severity": "CRITICAL",
        "issue_title": "Uncapped Delay Damages",
        "verbatim_excerpt": "Liquidated damages accrue at five thousand dollars daily without limitation.",  # slightly paraphrased
        "commercial_impact": "Uncapped delay risk.",
        "policy_or_threshold_breached": "LD cap required.",
        "recommended_action": "Cap at 10%."
    }

    cleaned = verify_and_anchor_evidence(paraphrased_finding, doc_text)

    # Must re-anchor to the EXACT text in doc_text
    assert source_sentence in cleaned["verbatim_excerpt"]
    assert cleaned["verbatim_excerpt"] in doc_text
    assert cleaned["evidence_status"] == "VERIFIED_EXCERPT"
    assert cleaned["is_omission"] is False

# ==============================================================================
# 4. TEST CLEAR DISTINCTION: PRESENT CLAUSE VS. OMISSION
# ==============================================================================
def test_missing_clause_labeled_as_omission(client):
    """
    Verifies that missing clauses (e.g. absent price escalation or missing lien waiver)
    are strictly labeled as omissions (is_omission=True, evidence_status='POTENTIAL_OMISSION')
    and do NOT return synthetic quotations.
    """
    # Document with NO price escalation clause whatsoever
    clean_doc = """
    ARTICLE 1: SCOPE
    Subcontractor agrees to perform commercial electrical rough-in for lump sum $250,000.
    ARTICLE 2: SCHEDULE
    Work shall commence on June 1, 2026.
    """

    res = client.post("/api/audit/construction", json={
        "doc_type": "subcontract_tender",
        "currency": "USD",
        "contract_standard": "Bespoke",
        "document_text": clean_doc,
        "project_reference": "Omission Test Project",
        "playbook_thresholds": {
            "require_material_escalation": True
        }
    })
    assert res.status_code == 200
    data = res.json()

    omission_finding = next((f for f in data["findings"] if f["category"] == "SCOPE_OMISSION"), None)
    assert omission_finding is not None
    assert omission_finding["is_omission"] is True
    assert omission_finding["evidence_status"] == "POTENTIAL_OMISSION"
    assert omission_finding["verbatim_excerpt"] is None
    assert "Omission of Material Price Escalation" in omission_finding["issue_title"]

# ==============================================================================
# 5. TEST PAGE NUMBER MAPPING
# ==============================================================================
def test_page_number_tracking():
    """
    Verifies that multi-page documents correctly assign page numbers to findings.
    """
    page1 = "ARTICLE 1: PREAMBLE\nGeneral conditions apply.\n" + ("x" * 2400)
    page2 = "ARTICLE 4: PAYMENT\n4.1 Receipt of payment from owner is express condition precedent.\n" + ("y" * 2400)
    page3 = "ARTICLE 9: PENALTIES\n9.1 Liquidated damages $5,000 per day uncapped without limit."
    multi_page_doc = f"{page1}\f{page2}\f{page3}"

    page_map = build_page_map_from_text(multi_page_doc)
    assert len(page_map) == 3
    assert page_map[0].page_number == 1
    assert page_map[1].page_number == 2
    assert page_map[2].page_number == 3

    # Finding in page 2
    offset_p2 = multi_page_doc.find("Receipt of payment from owner")
    page_num_p2 = get_page_number_for_offset(offset_p2, page_map)
    assert page_num_p2 == 2

    # Finding in page 3
    offset_p3 = multi_page_doc.find("Liquidated damages $5,000")
    page_num_p3 = get_page_number_for_offset(offset_p3, page_map)
    assert page_num_p3 == 3
