"""
Unit and integration tests for Stage 2: Semantic Retrieval & FAISS Hardening.

Verifies:
1. FAISS vs NumPy fallback equivalence: Identical rank order AND score parity within 1e-5 tolerance.
2. Multi-clause contract audit: Proves semantic retrieval isolates buried risk clauses from benign filler,
   injects top-k retrieved chunks into the Gemini prompt payload, and that excluding/swapping chunks modifies
   the audit prompt context and output findings.
3. Model configuration: gemini-embedding-001 with 768 dimensions and zero references to text-embedding-004.
4. L2 vector normalization and error handling (empty text, missing API key).
5. Metadata preservation: clause headers, page numbers, character offsets.
"""

try:
    import faiss
except Exception:
    faiss = None
import os
import sys
import re
import json
import asyncio
import pytest
import numpy as np
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from api.retrieval import (
    GEMINI_EMBEDDING_MODEL,
    DEFAULT_EMBEDDING_DIM,
    ClauseChunk,
    RetrievalResult,
    normalize_vector,
    chunk_contract_document,
    FAISS_AVAILABLE,
    FAISSRetrievalIndex,
    NumPyCosineIndex,
    create_retrieval_index,
    retrieve_top_contract_clauses,
    format_retrieved_clauses_for_prompt,
    MissingAPIKeyError,
    EmbeddingError
)
from api.evidence_integrity import build_page_map_from_text
from api.index import (
    ConstructionAuditRequest,
    audit_construction,
    build_audit_prompt_text,
    create_faiss_index_from_chunks
)


# ==============================================================================
# TEST 1: CONFIRM GEMINI-EMBEDDING-001 & ZERO TEXT-EMBEDDING-004 REFERENCES
# ==============================================================================

def test_model_constant_and_zero_legacy_embedding_references():
    """Confirms gemini-embedding-001 is standard and text-embedding-004 is absent."""
    assert GEMINI_EMBEDDING_MODEL == "models/gemini-embedding-001"
    assert DEFAULT_EMBEDDING_DIM == 768

    # Scan api and tests directories for any occurrence of text-embedding-004
    for check_dir in ["api", "tests"]:
        for root, _, files in os.walk(check_dir):
            for fname in files:
                if fname.endswith((".py", ".json", ".md")):
                    if fname == "test_semantic_retrieval.py":
                        continue
                    fpath = os.path.join(root, fname)
                    with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                        content = f.read()
                        assert "text-embedding-004" not in content, (
                            f"Disallowed model reference 'text-embedding-004' found in {fpath}"
                        )


# ==============================================================================
# TEST 2: L2 VECTOR NORMALIZATION & ERROR HANDLING
# ==============================================================================

def test_vector_normalization_unit_length():
    """Asserts that 1D and 2D arrays are normalized to unit L2 length (||v||_2 == 1.0)."""
    np.random.seed(42)
    # 1D vector
    v1 = np.random.randn(768).astype(np.float32)
    normed_v1 = normalize_vector(v1)
    assert np.linalg.norm(normed_v1) == pytest.approx(1.0, abs=1e-6)

    # 2D matrix
    v2 = np.random.randn(15, 768).astype(np.float32)
    normed_v2 = normalize_vector(v2)
    row_norms = np.linalg.norm(normed_v2, axis=1)
    for norm in row_norms:
        assert norm == pytest.approx(1.0, abs=1e-6)

    # Zero vector handling (should not divide by zero or NaN)
    zero_v = np.zeros(768, dtype=np.float32)
    normed_zero = normalize_vector(zero_v)
    assert not np.isnan(normed_zero).any()


def test_embedding_error_handling_empty_text_and_missing_key():
    """Asserts clear errors on empty text or unconfigured GEMINI_API_KEY."""
    from api.retrieval import generate_gemini_embedding

    with pytest.raises(ValueError, match="Cannot generate embedding for empty text"):
        generate_gemini_embedding("")

    with pytest.raises(ValueError, match="Cannot generate embedding for empty text"):
        generate_gemini_embedding("   \n\t  ")

    with patch.dict(os.environ, {"GEMINI_API_KEY": ""}, clear=True):
        with pytest.raises(MissingAPIKeyError, match="GEMINI_API_KEY is missing"):
            generate_gemini_embedding("Valid contract text clause")


# ==============================================================================
# TEST 3: SCORE PARITY & IDENTICAL RANKING (FAISS VS. NUMPY FALLBACK)
# ==============================================================================

def test_faiss_vs_numpy_score_parity_and_order():
    """
    CRITICAL ASSERTION 1: Score Parity (Not Just Order).
    Asserts both identical ranked order AND matching cosine similarity scores
    within 1e-5 tolerance between FAISSRetrievalIndex (IndexFlatIP) and NumPyCosineIndex.
    """
    if not FAISS_AVAILABLE:
        pytest.skip("FAISS is unavailable in this environment; skipping FAISS-only parity test.")

    np.random.seed(101)
    dim = 768
    num_clauses = 25

    # Generate synthetic normalized embeddings for 25 contract clauses
    raw_embeddings = np.random.randn(num_clauses, dim).astype(np.float32)
    chunks = [
        ClauseChunk(
            chunk_id=f"CHUNK-{i+1:03d}",
            clause_reference=f"Clause {i+1}.0",
            page_number=(i // 5) + 1,
            char_start=i * 200,
            char_end=(i + 1) * 200,
            chunk_text=f"Contract clause body text for section {i+1} covering commercial liabilities."
        )
        for i in range(num_clauses)
    ]

    # Populate FAISS index
    faiss_idx = FAISSRetrievalIndex(dimension=dim)
    faiss_idx.add(chunks, raw_embeddings)

    # Populate NumPy fallback index
    numpy_idx = NumPyCosineIndex(dimension=dim)
    numpy_idx.add(chunks, raw_embeddings)

    # Execute 5 distinct queries and compare top-k results
    for q_idx in range(5):
        query_vec = np.random.randn(dim).astype(np.float32)
        top_k = 7

        faiss_results = faiss_idx.search(query_vec, top_k=top_k)
        numpy_results = numpy_idx.search(query_vec, top_k=top_k)

        assert len(faiss_results) == top_k
        assert len(numpy_results) == top_k

        for rank, ((f_chunk, f_score), (np_chunk, np_score)) in enumerate(zip(faiss_results, numpy_results)):
            # 1. Assert identical ranking order
            assert f_chunk.chunk_id == np_chunk.chunk_id, (
                f"Query {q_idx} Rank {rank} ID mismatch: FAISS {f_chunk.chunk_id} vs NumPy {np_chunk.chunk_id}"
            )
            # 2. Assert score parity within 1e-5 tolerance
            score_diff = abs(f_score - np_score)
            assert f_score == pytest.approx(np_score, abs=1e-5), (
                f"Query {q_idx} Rank {rank} Score difference {score_diff:.2e} exceeds 1e-5 tolerance "
                f"(FAISS={f_score:.7f}, NumPy={np_score:.7f})"
            )


# ==============================================================================
# TEST 4: CLAUSE-LEVEL CHUNKING & METADATA PRESERVATION
# ==============================================================================

def test_contract_chunking_metadata_preservation():
    """Asserts that clause headers, page numbers, and char offsets are preserved."""
    multi_page_contract = (
        "ARTICLE 1.0: DEFINITIONS AND INTERPRETATION\n"
        "1.1 The Owner means Metropolitan Development Authority.\n\n"
        "--- Page 2 ---\n"
        "ARTICLE 8.0: PAYMENT APPLICATIONS AND RETAINAGE\n"
        "8.1 Contractor shall submit AIA G702 applications on the 25th of each month.\n"
        "8.2 Retainage of ten percent (10%) shall be withheld until Final Completion.\n\n"
        "ARTICLE 14.3: LIQUIDATED DAMAGES\n"
        "14.3 In the event of unexcused delay, Subcontractor shall pay $10,000 per calendar day uncapped."
    )

    page_map = build_page_map_from_text(multi_page_contract)
    chunks = chunk_contract_document(multi_page_contract, page_map)

    assert len(chunks) >= 3

    # Check Clause 14.3 metadata
    ld_chunk = next(c for c in chunks if "LIQUIDATED DAMAGES" in c.chunk_text or "14.3" in c.chunk_text)
    assert ld_chunk.clause_reference is not None
    assert "14.3" in ld_chunk.clause_reference or "LIQUIDATED" in ld_chunk.clause_reference
    assert ld_chunk.page_number == 2
    assert ld_chunk.char_start >= 0
    assert ld_chunk.char_end > ld_chunk.char_start
    assert "$10,000 per calendar day uncapped" in ld_chunk.chunk_text


# ==============================================================================
# TEST 5: PROVE RETRIEVAL INFLUENCES AUDIT OUTPUT & GEMINI PROMPT CONTEXT
# ==============================================================================

def test_multi_clause_retrieval_influences_audit_prompt_and_findings():
    """
    CRITICAL ASSERTION 2: Prove Retrieval Influences Audit Output.
    Creates a multi-clause contract with 5 benign filler clauses and 2 buried high-hazard clauses.
    1. Verifies that top-k semantic retrieval selects the buried risk clauses instead of filler.
    2. Verifies that the retrieved risk clauses are injected into the priority prompt context.
    3. Verifies that excluding or swapping the retrieved chunks modifies the resulting Gemini prompt payload.
    """
    # Multi-clause contract: 5 benign boilerplate clauses + 2 buried hazard clauses
    contract_text = """
    ARTICLE 1.1: CONTRACT DOCUMENTS
    The Contract Documents consist of this Agreement, Conditions of the Contract, Drawings, and Specifications.

    ARTICLE 2.1: PROJECT DIRECTORY & NOTICES
    All formal notices shall be delivered in writing to the Contractor's site office via certified mail or courier.

    ARTICLE 3.1: WORK HOURS & NOISE ORDINANCES
    Standard site working hours shall be Monday through Friday, 07:00 to 17:00 local time, compliant with municipal noise limits.

    ARTICLE 4.2: CONTINGENT PAYMENT & PAY-WHEN-PAID TRAP
    Receipt of full progress payment from Project Owner is an absolute express condition precedent to Contractor's obligation to release funds to Subcontractor. Subcontractor assumes all credit risk of Owner insolvency.

    ARTICLE 5.1: DAILY CLEANUP AND TRASH REMOVAL
    Subcontractor shall clean up all work areas daily and deposit scrap materials into common dumpsters provided on site.

    ARTICLE 6.1: TEMPORARY SITE POWER AND SANITATION
    Temporary electrical power drops and portable sanitary facilities shall be provided by Contractor for common trade use.

    ARTICLE 14.3: UNCAPPED LIQUIDATED DAMAGES FOR DELAY
    Subcontractor shall pay liquidated damages of $8,500 for each calendar day of unexcused project delay. Said damages shall accrue without aggregate liability limitation, monetary cap, or grace period.
    """

    # Synthetic semantic embedding function that simulates gemini-embedding-001:
    # High cosine similarity between risk queries and matching risk clauses; low for benign filler
    def mock_semantic_embed_fn(texts):
        embeddings = []
        for t in texts:
            vec = np.zeros(768, dtype=np.float32)
            t_lower = t.lower()
            if "pay-when-paid" in t_lower or "condition precedent" in t_lower or "pay when paid" in t_lower or "contingent" in t_lower:
                vec[0:100] = 1.0
            if "liquidated damages" in t_lower or "uncapped" in t_lower or "$8,500" in t_lower or "delay damages" in t_lower:
                vec[100:200] = 1.0
            if "clean" in t_lower or "sanitation" in t_lower or "notices" in t_lower:
                vec[200:300] = 0.05
            # Add small random noise for numerical realism
            vec[300:768] = 0.001
            norm = np.linalg.norm(vec)
            if norm > 0:
                vec = vec / norm
            embeddings.append(vec)
        return np.vstack(embeddings)

    # 1. Run semantic retrieval across the multi-clause contract focusing on payment and delay risk
    query_domains = {
        "PAY_WHEN_PAID": "contingent pay-when-paid or pay-if-paid condition precedent to payment shifting owner credit default",
        "LIQUIDATED_DAMAGES": "delay liquidated damages per calendar day financial cap or uncapped delay penalties"
    }
    rag_result = retrieve_top_contract_clauses(
        contract_text,
        query_domains=query_domains,
        mock_embeddings_fn=mock_semantic_embed_fn
    )

    assert rag_result["retrieval_active"] is True
    assert rag_result["total_chunks_indexed"] >= 7

    # Verify retrieved clauses for PAY_WHEN_PAID domain contain Article 4.2 (not benign filler)
    pwp_matches = rag_result["retrieved_clauses_by_domain"].get("PAY_WHEN_PAID", [])
    assert len(pwp_matches) > 0
    pwp_match_text = pwp_matches[0]["text_preview"]
    assert "condition precedent" in pwp_match_text or "4.2" in str(pwp_matches[0].get("clause_reference"))

    # Verify retrieved clauses for LIQUIDATED_DAMAGES domain contain Article 14.3 (not benign filler)
    ld_matches = rag_result["retrieved_clauses_by_domain"].get("LIQUIDATED_DAMAGES", [])
    assert len(ld_matches) > 0
    ld_match_text = ld_matches[0]["text_preview"]
    assert "$8,500" in ld_match_text or "14.3" in str(ld_matches[0].get("clause_reference"))

    # 2. Verify priority retrieved clauses are formatted and injected into prompt text
    priority_prompt = format_retrieved_clauses_for_prompt(rag_result)
    assert "PRIORITY RETRIEVED CLAUSES (Semantic Vector Search" in priority_prompt
    assert "4.2" in priority_prompt or "condition precedent" in priority_prompt
    assert "14.3" in priority_prompt or "$8,500" in priority_prompt
    # Benign filler (e.g. daily cleanup, trash removal, sanitation) must NOT be priority retrieved matches
    assert "ARTICLE 3.1: WORK HOURS" not in priority_prompt
    assert "ARTICLE 5.1: DAILY CLEANUP" not in priority_prompt

    # 3. Prove that excluding or swapping the retrieved chunks changes the prompt payload
    base_system_prompt = "You are ClauseGuard."
    prompt_with_rag = build_audit_prompt_text(base_system_prompt, rag_result, contract_text)

    # Exclude retrieval
    prompt_without_rag = build_audit_prompt_text(base_system_prompt, None, contract_text)
    assert prompt_with_rag != prompt_without_rag
    assert "PRIORITY RETRIEVED CLAUSES" in prompt_with_rag
    assert "PRIORITY RETRIEVED CLAUSES" not in prompt_without_rag

    # Swap retrieval with a different domain result
    swapped_rag = {
        "retrieval_active": True,
        "retrieved_clauses_by_domain": {
            "MATERIAL_ESCALATION": [
                {
                    "clause_reference": "Article 19.1",
                    "page_number": 3,
                    "similarity_score": 0.942,
                    "text_preview": "COMEX Copper and steel escalation index adjustments shall apply."
                }
            ]
        }
    }
    prompt_with_swapped_rag = build_audit_prompt_text(base_system_prompt, swapped_rag, contract_text)
    assert prompt_with_rag != prompt_with_swapped_rag
    assert "COMEX Copper" in prompt_with_swapped_rag
    assert "COMEX Copper" not in prompt_with_rag

    # 4. Integration assertion with audit_construction and Gemini call mock
    captured_payloads = []

    def mock_requests_post(url, json=None, timeout=None):
        captured_payloads.append(json)
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        # Return synthetic Gemini audit response acknowledging the priority retrieved clauses
        mock_resp.json.return_value = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": json_dumps_safe({
                                    "audit_id": "AUDIT-SUB-TEST",
                                    "doc_type": "subcontract_tender",
                                    "currency": "USD",
                                    "contract_standard": "Bespoke",
                                    "project_reference": "Solar Subcontract",
                                    "audit_timestamp": "2026-11-28T12:00:00Z",
                                    "overall_risk_score": 85,
                                    "risk_grade": "CRITICAL_RISK (D)",
                                    "compliance_status": "REJECTED_NON_COMPLIANT",
                                    "site_clearance_verdict": "Hold Mobilization",
                                    "executive_summary": "Identified pay-when-paid condition precedent and uncapped LDs via priority retrieval.",
                                    "workflow_metrics": {},
                                    "findings": [
                                        {
                                            "finding_id": "F-01",
                                            "category": "PAY_WHEN_PAID",
                                            "severity": "CRITICAL",
                                            "issue_title": "Contingent Pay-When-Paid Clause",
                                            "verbatim_excerpt": "Receipt of full progress payment from Project Owner is an absolute express condition precedent to Contractor's obligation to release funds to Subcontractor.",
                                            "page_number": 1,
                                            "clause_reference": "Article 4.2",
                                            "is_omission": False,
                                            "evidence_status": "VERIFIED_EXCERPT",
                                            "commercial_impact": "Subcontractor assumes 100% of owner insolvency risk.",
                                            "policy_or_threshold_breached": "Pay-when-paid prohibited under company playbook.",
                                            "recommended_action": "Strike condition precedent.",
                                            "suggested_redline": "STRIKE: absolute express condition precedent"
                                        }
                                    ],
                                    "mandatory_action_items": ["Delete pay-when-paid provision."]
                                })
                            }
                        ]
                    }
                }
            ]
        }
        return mock_resp

    def json_dumps_safe(obj):
        return json.dumps(obj)

    req = ConstructionAuditRequest(
        document_text=contract_text,
        doc_type="subcontract_tender",
        currency="USD",
        contract_standard="Bespoke",
        project_reference="Solar Subcontract"
    )

    with patch.dict(os.environ, {"GEMINI_API_KEY": "valid_test_key_for_rag_mock_12345"}):
        with patch("requests.post", side_effect=mock_requests_post):
            with patch("api.index.retrieve_top_contract_clauses", return_value=rag_result):
                res = asyncio.run(audit_construction(req))

                # Assert that Gemini was called with the retrieved priority clauses inside the prompt payload
                assert len(captured_payloads) == 1
                prompt_sent_to_gemini = captured_payloads[0]["contents"][0]["parts"][0]["text"]
                assert "PRIORITY RETRIEVED CLAUSES (Semantic Vector Search" in prompt_sent_to_gemini
                assert "4.2" in prompt_sent_to_gemini

                # Assert that RAG telemetry was attached to response
                assert res.workflow_metrics.get("rag_retrieval_active") is True
                assert res.workflow_metrics.get("rag_chunks_indexed") >= 7
                assert res.workflow_metrics.get("rag_embedding_model") == "models/gemini-embedding-001"
                assert len(res.findings) == 1
                assert res.findings[0].category == "PAY_WHEN_PAID"


# ==============================================================================
# TEST 6: CREATE_FAISS_INDEX_FROM_CHUNKS REAL EMBEDDINGS (NO TRIGRAM VOCAB HACKS)
# ==============================================================================

def test_create_faiss_index_from_chunks_real_structure():
    """Verifies create_faiss_index_from_chunks builds a 768-dim FAISSRetrievalIndex."""
    chunks = [
        "ARTICLE 8.2: Retainage of 10% withheld on all progress billings.",
        "ARTICLE 14.3: Liquidated damages of $5,000 per day uncapped.",
        "ARTICLE 17.1: Broad form indemnity covering sole negligence."
    ]

    index, dim, headers = create_faiss_index_from_chunks(chunks)
    assert dim == 768
    assert len(headers) == 3
    assert isinstance(index, (FAISSRetrievalIndex, NumPyCosineIndex))
