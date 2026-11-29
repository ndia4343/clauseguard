import os
import re
import logging
from typing import List, Optional, Dict, Any, Tuple
import numpy as np
from pydantic import BaseModel, Field

try:
    import faiss
    FAISS_AVAILABLE = True
except Exception:
    faiss = None
    FAISS_AVAILABLE = False

try:
    from api.evidence_integrity import (
        PageInfo,
        build_page_map_from_text,
        get_page_number_for_offset,
        find_nearest_clause_reference
    )
except ImportError:
    from evidence_integrity import (
        PageInfo,
        build_page_map_from_text,
        get_page_number_for_offset,
        find_nearest_clause_reference
    )

logger = logging.getLogger("clauseguard.retrieval")

# ==============================================================================
# CONSTANTS & CONFIGURATION
# ==============================================================================
GEMINI_EMBEDDING_MODEL = "models/gemini-embedding-001"
DEFAULT_EMBEDDING_DIM = 768

# ==============================================================================
# DATA MODELS
# ==============================================================================

class ClauseChunk(BaseModel):
    chunk_id: str = Field(..., description="Unique chunk identifier, e.g. CHUNK-001")
    document_id: Optional[str] = Field(None, description="Document identifier if persisted")
    clause_reference: Optional[str] = Field(None, description="Identified clause/article header")
    page_number: int = Field(default=1, description="1-indexed source page number")
    char_start: int = Field(default=0, description="Start character offset in full document")
    char_end: int = Field(default=0, description="End character offset in full document")
    chunk_text: str = Field(..., description="Actual clause text from document")

class RetrievalResult(BaseModel):
    chunk: ClauseChunk
    similarity_score: float = Field(..., description="Cosine similarity score (0.0 to 1.0)")
    query: str = Field(..., description="Query for which chunk was retrieved")

# ==============================================================================
# VECTOR NORMALIZATION UTILITIES
# ==============================================================================

def normalize_vector(vec: np.ndarray) -> np.ndarray:
    """
    Normalizes a 1D or 2D numpy array to unit L2 length (||v||_2 == 1.0).
    Ensures that inner product (dot product) equals exact cosine similarity.
    """
    arr = np.asarray(vec, dtype=np.float32)
    if arr.ndim == 1:
        norm = np.linalg.norm(arr)
        if norm > 1e-12:
            return arr / norm
        return arr
    elif arr.ndim == 2:
        norms = np.linalg.norm(arr, axis=1, keepdims=True)
        norms[norms < 1e-12] = 1.0
        return arr / norms
    else:
        raise ValueError(f"Expected 1D or 2D array, got shape {arr.shape}")

# ==============================================================================
# CONTRACT CLAUSE-LEVEL CHUNKER
# ==============================================================================

CLAUSE_BOUNDARY_REGEX = re.compile(
    r'(?im)^(?:\s*(?:ARTICLE|CLAUSE|SECTION|Sub-Clause)\s+[0-9A-Z\.]+|[0-9]+\.[0-9]+(?:\.[0-9]+)?)\s*[:\-\.]?\s*',
    re.MULTILINE
)

def chunk_contract_document(
    text: str,
    page_map: Optional[List[PageInfo]] = None,
    document_id: Optional[str] = None
) -> List[ClauseChunk]:
    """
    Splits contract text into meaningful clause-level chunks, preserving
    metadata: chunk_id, clause_reference, page_number, char_start, char_end.
    """
    if not text or not text.strip():
        return []

    if page_map is None:
        page_map = build_page_map_from_text(text)

    # Detect boundary splits
    matches = list(CLAUSE_BOUNDARY_REGEX.finditer(text))
    
    chunks: List[ClauseChunk] = []

    if not matches:
        # Fallback to paragraph-based chunking if no explicit clause numbers exist
        paragraphs = re.split(r'\n\s*\n', text)
        curr_offset = 0
        for idx, p in enumerate(paragraphs, start=1):
            clean_p = p.strip()
            if len(clean_p) > 40:
                p_start = text.find(clean_p, curr_offset)
                if p_start == -1:
                    p_start = curr_offset
                p_end = p_start + len(clean_p)
                curr_offset = p_end
                page_num = get_page_number_for_offset(p_start, page_map)
                clause_ref = find_nearest_clause_reference(text, p_start)
                chunks.append(ClauseChunk(
                    chunk_id=f"CHUNK-{idx:03d}",
                    document_id=document_id,
                    clause_reference=clause_ref,
                    page_number=page_num,
                    char_start=p_start,
                    char_end=p_end,
                    chunk_text=clean_p
                ))
        return chunks

    # If first match doesn't start at index 0, add preamble if substantial
    first_match_start = matches[0].start()
    if first_match_start > 50:
        preamble = text[:first_match_start].strip()
        if len(preamble) > 40:
            chunks.append(ClauseChunk(
                chunk_id="CHUNK-000",
                document_id=document_id,
                clause_reference="Preamble / General Conditions",
                page_number=get_page_number_for_offset(0, page_map),
                char_start=0,
                char_end=first_match_start,
                chunk_text=preamble
            ))

    merged_chunks: List[ClauseChunk] = []
    pending_header = ""
    pending_start = 0

    for idx, match in enumerate(matches, start=1):
        start_idx = match.start()
        end_idx = matches[idx].start() if idx < len(matches) else len(text)
        chunk_content = text[start_idx:end_idx].strip()

        # If this chunk is just a short header (< 60 chars) and there are more chunks, buffer it
        if len(chunk_content) < 60 and idx < len(matches):
            if not pending_header:
                pending_start = start_idx
            pending_header += chunk_content + "\n"
            continue

        if pending_header:
            chunk_content = pending_header + chunk_content
            start_idx = pending_start
            pending_header = ""

        if len(chunk_content) < 20:
            continue

        page_num = get_page_number_for_offset(start_idx, page_map)
        clause_ref = find_nearest_clause_reference(text, match.end())

        merged_chunks.append(ClauseChunk(
            chunk_id=f"CHUNK-{len(merged_chunks)+1:03d}",
            document_id=document_id,
            clause_reference=clause_ref,
            page_number=page_num,
            char_start=start_idx,
            char_end=end_idx,
            chunk_text=chunk_content
        ))

    # If trailing pending header exists, append it
    if pending_header and len(pending_header.strip()) >= 20:
        merged_chunks.append(ClauseChunk(
            chunk_id=f"CHUNK-{len(merged_chunks)+1:03d}",
            document_id=document_id,
            clause_reference=find_nearest_clause_reference(text, pending_start),
            page_number=get_page_number_for_offset(pending_start, page_map),
            char_start=pending_start,
            char_end=len(text),
            chunk_text=pending_header.strip()
        ))

    return merged_chunks

# ==============================================================================
# GEMINI EMBEDDING GENERATION
# ==============================================================================

class EmbeddingError(Exception):
    """Raised when an embedding API request fails."""
    pass

class MissingAPIKeyError(EmbeddingError):
    """Raised when GEMINI_API_KEY is not configured and embedding is requested."""
    pass

def generate_gemini_embedding(
    text: str,
    api_key: Optional[str] = None,
    task_type: str = "RETRIEVAL_DOCUMENT"
) -> np.ndarray:
    """
    Generates a 768-dimensional normalized embedding vector using gemini-embedding-001.
    Never fabricates embeddings. Raises clear errors on missing key, empty text, or API failure.
    """
    if not text or not text.strip():
        raise ValueError("Cannot generate embedding for empty text.")

    key = api_key or os.environ.get("GEMINI_API_KEY")
    if not key or key.startswith("your_") or len(key) < 10:
        raise MissingAPIKeyError("GEMINI_API_KEY is missing or invalid in backend environment.")

    # Try official google.generativeai SDK first if available
    try:
        import google.generativeai as genai
        genai.configure(api_key=key)
        response = genai.embed_content(
            model=GEMINI_EMBEDDING_MODEL,
            content=text.strip(),
            task_type=task_type
        )
        if isinstance(response, dict) and "embedding" in response:
            emb_data = response["embedding"]
            if isinstance(emb_data, dict) and "values" in emb_data:
                vec = np.array(emb_data["values"], dtype=np.float32)
            else:
                vec = np.array(emb_data, dtype=np.float32)
        elif hasattr(response, "embedding"):
            emb_data = response.embedding
            if isinstance(emb_data, dict) and "values" in emb_data:
                vec = np.array(emb_data["values"], dtype=np.float32)
            elif hasattr(emb_data, "values"):
                vec = np.array(emb_data.values, dtype=np.float32)
            else:
                vec = np.array(emb_data, dtype=np.float32)
        else:
            raise EmbeddingError("Unexpected response format from google.generativeai.embed_content")
        return normalize_vector(vec)
    except Exception as e:
        logger.debug("google.generativeai SDK call failed (%s), attempting REST API endpoint.", e)

    # Fallback to direct REST API
    import requests
    endpoint_url = f"https://generativelanguage.googleapis.com/v1beta/{GEMINI_EMBEDDING_MODEL}:embedContent"
    headers = {
        "x-goog-api-key": key,
        "Content-Type": "application/json"
    }
    payload = {
        "content": {
            "parts": [{"text": text.strip()}]
        },
        "taskType": task_type
    }
    try:
        gemini_timeout = float(os.environ.get("GEMINI_TIMEOUT_SECONDS", 10.0))
        try:
            res = requests.post(endpoint_url, json=payload, headers=headers, timeout=gemini_timeout)
        except TypeError:
            res = requests.post(f"{endpoint_url}?key={key}", json=payload, timeout=gemini_timeout)
        if res.status_code != 200:
            safe_resp = res.text[:200] if res.text else ""
            if key and safe_resp:
                safe_resp = safe_resp.replace(key, "[REDACTED]")
            raise EmbeddingError(f"Gemini embedding API error (HTTP {res.status_code}): {safe_resp}")
        data = res.json()
        raw_values = data.get("embedding", {}).get("values")
        if not raw_values:
            raise EmbeddingError("Gemini embedding response missing 'values' array.")
        vec = np.array(raw_values, dtype=np.float32)
        return normalize_vector(vec)
    except Exception as e:
        if isinstance(e, EmbeddingError):
            raise
        err_msg = str(e)
        if key:
            err_msg = err_msg.replace(key, "[REDACTED]")
        raise EmbeddingError(f"Network error calling Gemini embedding API: {err_msg}")

def generate_embeddings_batch(
    texts: List[str],
    api_key: Optional[str] = None,
    task_type: str = "RETRIEVAL_DOCUMENT"
) -> np.ndarray:
    """
    Generates normalized embedding vectors for a list of texts using gemini-embedding-001.
    """
    if not texts:
        return np.empty((0, DEFAULT_EMBEDDING_DIM), dtype=np.float32)

    embeddings = []
    for t in texts:
        vec = generate_gemini_embedding(t, api_key=api_key, task_type=task_type)
        embeddings.append(vec)
    return np.vstack(embeddings)

# ==============================================================================
# FAISS PRIMARY INDEX & NUMPY FALLBACK
# ==============================================================================

class BaseRetrievalIndex:
    """Common interface for vector indexing and cosine-similarity retrieval."""
    def add(self, chunks: List[ClauseChunk], embeddings: np.ndarray) -> None:
        raise NotImplementedError

    def search(self, query_vec: np.ndarray, top_k: int = 3) -> List[Tuple[ClauseChunk, float]]:
        raise NotImplementedError

class FAISSRetrievalIndex(BaseRetrievalIndex):
    """
    Primary vector index utilizing faiss.IndexFlatIP.
    Since embeddings are normalized, inner-product computes exact cosine similarity.
    """
    def __init__(self, dimension: int = DEFAULT_EMBEDDING_DIM):
        global faiss, FAISS_AVAILABLE
        if not FAISS_AVAILABLE or faiss is None:
            try:
                import faiss as _f
                faiss = _f
                FAISS_AVAILABLE = True
            except Exception:
                pass
        if not FAISS_AVAILABLE or faiss is None:
            raise RuntimeError("FAISS library is unavailable in this environment.")
        self.dimension = dimension
        self.index = faiss.IndexFlatIP(dimension)
        self.chunks: List[ClauseChunk] = []

    def add(self, chunks: List[ClauseChunk], embeddings: np.ndarray) -> None:
        if len(chunks) == 0:
            return
        norm_embs = normalize_vector(embeddings)
        self.index.add(norm_embs)
        self.chunks.extend(chunks)

    def search(self, query_vec: np.ndarray, top_k: int = 3) -> List[Tuple[ClauseChunk, float]]:
        if len(self.chunks) == 0:
            return []
        q_norm = normalize_vector(query_vec).reshape(1, -1)
        k = min(top_k, len(self.chunks))
        scores, indices = self.index.search(q_norm, k)
        
        results: List[Tuple[ClauseChunk, float]] = []
        for score, idx in zip(scores[0], indices[0]):
            if idx != -1 and idx < len(self.chunks):
                results.append((self.chunks[idx], float(score)))
        return results

class NumPyCosineIndex(BaseRetrievalIndex):
    """
    Fallback vector index executing exact cosine similarity using pure NumPy matrix math.
    Matches FAISS IndexFlatIP scores within 1e-5 tolerance.
    """
    def __init__(self, dimension: int = DEFAULT_EMBEDDING_DIM):
        self.dimension = dimension
        self.embeddings: Optional[np.ndarray] = None
        self.chunks: List[ClauseChunk] = []

    def add(self, chunks: List[ClauseChunk], embeddings: np.ndarray) -> None:
        if len(chunks) == 0:
            return
        norm_embs = normalize_vector(embeddings)
        if self.embeddings is None:
            self.embeddings = norm_embs
        else:
            self.embeddings = np.vstack([self.embeddings, norm_embs])
        self.chunks.extend(chunks)

    def search(self, query_vec: np.ndarray, top_k: int = 3) -> List[Tuple[ClauseChunk, float]]:
        if self.embeddings is None or len(self.chunks) == 0:
            return []
        q_norm = normalize_vector(query_vec).flatten()
        # Compute exact dot products on L2-normalized vectors
        sims = self.embeddings @ q_norm
        k = min(top_k, len(self.chunks))
        top_indices = np.argsort(sims)[::-1][:k]

        results: List[Tuple[ClauseChunk, float]] = []
        for idx in top_indices:
            results.append((self.chunks[idx], float(sims[idx])))
        return results

def create_retrieval_index(
    dimension: int = DEFAULT_EMBEDDING_DIM,
    force_numpy_fallback: bool = False
) -> BaseRetrievalIndex:
    """
    Factory creating a FAISSRetrievalIndex by default, or NumPyCosineIndex fallback
    when FAISS is unavailable or force_numpy_fallback is True.
    Logs an explicit warning whenever falling back to NumPy.
    """
    if force_numpy_fallback or not FAISS_AVAILABLE:
        if not FAISS_AVAILABLE and not force_numpy_fallback:
            logger.warning("FAISS library unavailable. Falling back to NumPyCosineIndex.")
        return NumPyCosineIndex(dimension=dimension)

    try:
        return FAISSRetrievalIndex(dimension=dimension)
    except Exception as e:
        logger.warning(
            "FAISS library failed to initialize (%s). Falling back to NumPyCosineIndex.",
            e
        )
        return NumPyCosineIndex(dimension=dimension)

# ==============================================================================
# RETRIEVAL WORKFLOW ORCHESTRATOR
# ==============================================================================

COMMERCIAL_RISK_QUERY_DOMAINS = {
    "PAY_WHEN_PAID": "contingent pay-when-paid or pay-if-paid condition precedent to payment shifting owner credit default",
    "LIQUIDATED_DAMAGES": "delay liquidated damages per calendar day financial cap or uncapped delay penalties",
    "CONTRA_CHARGES": "unilateral back-charges contra-charges set-off without 48-hour cure notice",
    "UNCAPPED_INDEMNITY": "broad-form indemnity defend and hold harmless covering contractor sole or contributory negligence",
    "TERMINATION_FOR_CONVENIENCE": "asymmetric termination for convenience without demobilization compensation or material restock costs",
    "MATERIAL_ESCALATION": "material price escalation clause commodity index protection copper steel fuel adjustment",
    "SCOPE_BOUNDARIES": "trade scope boundaries jobsite cleanup daily debris dumpster haul-off temporary power"
}

def retrieve_top_contract_clauses(
    text: str,
    query_domains: Optional[Dict[str, str]] = None,
    api_key: Optional[str] = None,
    top_k: int = 2,
    min_similarity: float = 0.25,
    force_numpy: bool = False,
    mock_embeddings_fn: Optional[Any] = None
) -> Dict[str, Any]:
    """
    Segments document into clause chunks, generates real embeddings, indexes into
    FAISS (or NumPy fallback), and retrieves the top-k most relevant contract clauses
    for each commercial risk domain exceeding min_similarity.
    """
    page_map = build_page_map_from_text(text)
    chunks = chunk_contract_document(text, page_map)

    if not chunks:
        return {
            "retrieval_active": False,
            "total_chunks_indexed": 0,
            "retrieved_clauses_by_domain": {},
            "top_relevant_chunks": []
        }

    embed_fn = mock_embeddings_fn or (lambda txts: generate_embeddings_batch(txts, api_key=api_key))

    try:
        chunk_texts = [c.chunk_text for c in chunks]
        chunk_embeddings = embed_fn(chunk_texts)
        dimension = chunk_embeddings.shape[1] if chunk_embeddings.ndim == 2 else DEFAULT_EMBEDDING_DIM
    except Exception as e:
        logger.warning("Could not generate embeddings for document chunks (%s). Retrieval inactive.", e)
        return {
            "retrieval_active": False,
            "total_chunks_indexed": 0,
            "retrieved_clauses_by_domain": {},
            "top_relevant_chunks": []
        }

    index = create_retrieval_index(dimension=dimension, force_numpy_fallback=force_numpy)
    index.add(chunks, chunk_embeddings)

    domains = query_domains or COMMERCIAL_RISK_QUERY_DOMAINS
    domain_results: Dict[str, List[Dict[str, Any]]] = {}
    seen_chunk_ids = set()
    top_chunks: List[ClauseChunk] = []

    for domain_key, query_text in domains.items():
        try:
            query_emb = embed_fn([query_text])[0]
            search_results = index.search(query_emb, top_k=top_k)
            # Filter matches by min_similarity to exclude unrelated filler
            filtered_results = [
                (chunk, score) for chunk, score in search_results if score >= min_similarity
            ]
            domain_results[domain_key] = [
                {
                    "chunk_id": chunk.chunk_id,
                    "clause_reference": chunk.clause_reference,
                    "page_number": chunk.page_number,
                    "similarity_score": score,
                    "text_preview": chunk.chunk_text[:180] + ("..." if len(chunk.chunk_text) > 180 else "")
                }
                for chunk, score in filtered_results
            ]
            for chunk, score in filtered_results:
                if chunk.chunk_id not in seen_chunk_ids:
                    seen_chunk_ids.add(chunk.chunk_id)
                    top_chunks.append(chunk)
        except Exception as e:
            logger.debug("Failed querying domain %s: %s", domain_key, e)
            domain_results[domain_key] = []

    return {
        "retrieval_active": True,
        "total_chunks_indexed": len(chunks),
        "retrieved_clauses_by_domain": domain_results,
        "top_relevant_chunks": [
            c.model_dump() if hasattr(c, "model_dump") else c.dict() for c in top_chunks
        ]
    }

def format_retrieved_clauses_for_prompt(
    rag_summary: Optional[Dict[str, Any]],
    min_score: float = 0.25
) -> str:
    """
    Formats FAISS-retrieved top contract clauses into a priority context block
    for injection into Gemini prompt payloads. Excludes matches below min_score.
    """
    if not rag_summary or not rag_summary.get("retrieval_active"):
        return ""

    clauses_by_domain = rag_summary.get("retrieved_clauses_by_domain", {})
    if not clauses_by_domain:
        return ""

    context_lines = []
    seen_refs = set()
    for domain, matches in clauses_by_domain.items():
        for match in matches:
            score = match.get("similarity_score", 0.0)
            if score < min_score:
                continue
            ref = match.get("clause_reference") or "Unreferenced Clause"
            page = match.get("page_number", 1)
            preview = match.get("text_preview", "")
            key = (ref, page)
            if key not in seen_refs:
                seen_refs.add(key)
                context_lines.append(f"- [{domain}] {ref} (Page {page}, Cosine Score: {score:.3f}): {preview}")

    if not context_lines:
        return ""

    return (
        "PRIORITY RETRIEVED CLAUSES (Semantic Vector Search via FAISS & gemini-embedding-001):\n"
        + "\n".join(context_lines)
        + "\n\n"
    )

