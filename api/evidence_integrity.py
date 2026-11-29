import re
from typing import List, Optional, Dict, Any, Tuple
from pydantic import BaseModel, Field

# ==============================================================================
# PAGE MAPPING & DOCUMENT STRUCTURE
# ==============================================================================

class PageInfo(BaseModel):
    page_number: int = Field(..., description="1-indexed page number")
    start_char: int = Field(..., description="Starting character index in full document text")
    end_char: int = Field(..., description="Ending character index in full document text")
    text: str = Field(..., description="Raw text of the page")

def build_page_map_from_pages(page_texts: List[str]) -> List[PageInfo]:
    """Builds a structured PageInfo map from a list of per-page extracted texts."""
    pages: List[PageInfo] = []
    current_offset = 0
    for idx, page_text in enumerate(page_texts, start=1):
        clean_text = page_text or ""
        start_char = current_offset
        end_char = current_offset + len(clean_text)
        pages.append(PageInfo(
            page_number=idx,
            start_char=start_char,
            end_char=end_char,
            text=clean_text
        ))
        current_offset = end_char + 2  # account for \n\n delimiter
    return pages

def build_page_map_from_text(full_text: str) -> List[PageInfo]:
    """
    Builds a page map from raw text, looking for explicit page breaks (\\f or '--- Page X ---'),
    falling back to approximate ~2,500 characters per page if no explicit breaks exist.
    """
    if "\f" in full_text:
        raw_pages = full_text.split("\f")
        return build_page_map_from_pages(raw_pages)

    page_marker_pattern = re.compile(r'(?im)^(?:\s*---\s*Page\s*(\d+)\s*---|\s*\[Page\s*(\d+)\]\s*)$')
    splits = [m.start() for m in page_marker_pattern.finditer(full_text)]
    if splits:
        raw_pages = []
        last_idx = 0
        for s in splits:
            raw_pages.append(full_text[last_idx:s])
            last_idx = s
        raw_pages.append(full_text[last_idx:])
        return build_page_map_from_pages([p for p in raw_pages if p.strip()])

    # Approximate 2,500 characters per page for plain text
    chunk_size = 2500
    if len(full_text) <= chunk_size:
        return [PageInfo(page_number=1, start_char=0, end_char=len(full_text), text=full_text)]

    pages: List[PageInfo] = []
    current_offset = 0
    page_num = 1
    while current_offset < len(full_text):
        next_offset = min(current_offset + chunk_size, len(full_text))
        # Snap to nearest newline if possible
        if next_offset < len(full_text):
            nl = full_text.rfind("\n", current_offset + 1500, next_offset)
            if nl != -1 and nl > current_offset:
                next_offset = nl + 1
        pages.append(PageInfo(
            page_number=page_num,
            start_char=current_offset,
            end_char=next_offset,
            text=full_text[current_offset:next_offset]
        ))
        current_offset = next_offset
        page_num += 1
    return pages

def get_page_number_for_offset(offset: int, page_map: Optional[List[PageInfo]]) -> int:
    """Finds the 1-indexed page number corresponding to a character offset."""
    if not page_map:
        return 1
    for page in page_map:
        if page.start_char <= offset <= page.end_char:
            return page.page_number
    return 1

# ==============================================================================
# CLAUSE REFERENCE EXTRACTION
# ==============================================================================

CLAUSE_HEADER_PATTERNS = [
    re.compile(r'(?im)^\s*(?:ARTICLE|CLAUSE|SECTION|Sub-Clause)\s+([0-9A-Z\.]+)(?:\s*[:\-\.]\s*([^\n\r]{0,80}))?'),
    re.compile(r'(?im)^\s*([0-9]+\.[0-9]+(?:\.[0-9]+)?)\s*[:\-\.]?\s*([^\n\r]{0,80})'),
    re.compile(r'(?im)^\s*Schedule\s+([0-9A-Z\.]+)(?:\s*[:\-\.]\s*([^\n\r]{0,80}))?')
]

def find_nearest_clause_reference(text: str, offset: int) -> Optional[str]:
    """
    Scans backward from the match offset to detect the nearest preceding
    Article, Clause, or Section header.
    """
    search_window_start = max(0, offset - 1500)
    preceding_text = text[search_window_start:offset]

    best_ref: Optional[str] = None
    best_pos = -1

    for pat in CLAUSE_HEADER_PATTERNS:
        for m in pat.finditer(preceding_text):
            if m.start() > best_pos:
                best_pos = m.start()
                raw_num = m.group(1) or ""
                raw_title = m.group(2).strip() if (len(m.groups()) >= 2 and m.group(2)) else ""
                # Format clean label e.g. "Article 4.1: Payment and Timing"
                matched_line = m.group(0).strip()
                if "article" in matched_line.lower():
                    prefix = "Article"
                elif "sub-clause" in matched_line.lower():
                    prefix = "Sub-Clause"
                elif "clause" in matched_line.lower():
                    prefix = "Clause"
                elif "section" in matched_line.lower():
                    prefix = "Section"
                elif "schedule" in matched_line.lower():
                    prefix = "Schedule"
                else:
                    prefix = "Clause"

                if raw_num:
                    best_ref = f"{prefix} {raw_num}"
                    if raw_title and len(raw_title) < 50:
                        best_ref += f" ({raw_title})"
                else:
                    best_ref = matched_line[:60]

    return best_ref

# ==============================================================================
# DYNAMIC SOURCE EXCERPT EXTRACTION
# ==============================================================================

def extract_source_excerpt(
    text: str,
    match_start: int,
    match_end: int,
    page_map: Optional[List[PageInfo]] = None,
    max_chars: int = 380
) -> Dict[str, Any]:
    """
    Extracts an exact, sliceable verbatim excerpt surrounding a match position.
    Expands boundary backwards to sentence/clause start and forwards to sentence end.
    NEVER invents or modifies text; guarantees `verbatim_excerpt in text == True`.
    """
    # 1. Expand backwards to sentence start or newline
    window_back = max(0, match_start - 200)
    sub_back = text[window_back:match_start]
    
    # Check for sentence terminators or newlines
    delim_back = max(
        sub_back.rfind(".\n"),
        sub_back.rfind(". "),
        sub_back.rfind(":\n"),
        sub_back.rfind("\n\n")
    )
    if delim_back != -1:
        slice_start = window_back + delim_back + 1
        # Advance past any leading whitespace or newlines
        while slice_start < match_start and text[slice_start] in " \t\r\n.":
            slice_start += 1
    else:
        slice_start = window_back

    # 2. Expand forwards to sentence terminator or newline
    window_fwd = min(len(text), match_end + 200)
    sub_fwd = text[match_end:window_fwd]

    delim_fwd = -1
    for d in [".\n", ". ", "\n\n", ";\n"]:
        pos = sub_fwd.find(d)
        if pos != -1:
            if delim_fwd == -1 or pos < delim_fwd:
                delim_fwd = pos

    if delim_fwd != -1:
        slice_end = match_end + delim_fwd + 1
    else:
        slice_end = window_fwd

    # 3. Cap length if excessively long
    if slice_end - slice_start > max_chars:
        # Prioritize keeping the match in the excerpt
        half = max_chars // 2
        slice_start = max(0, match_start - half)
        slice_end = min(len(text), match_end + half)

    raw_slice = text[slice_start:slice_end].strip()
    
    # Recalculate true start after strip
    actual_offset = text.find(raw_slice, slice_start) if raw_slice else slice_start
    if actual_offset == -1:
        actual_offset = slice_start

    page_num = get_page_number_for_offset(actual_offset, page_map)
    clause_ref = find_nearest_clause_reference(text, match_end)

    return {
        "verbatim_excerpt": raw_slice,
        "page_number": page_num,
        "clause_reference": clause_ref,
        "char_offset": actual_offset,
        "evidence_status": "VERIFIED_EXCERPT",
        "is_omission": False
    }

# ==============================================================================
# EVIDENCE VALIDATION & RE-ANCHORING LAYER
# ==============================================================================

def normalize_text_for_search(s: str) -> str:
    """Normalizes whitespace and lowercase for reliable fuzzy/whitespace matching."""
    return " ".join(s.lower().split())

def verify_and_anchor_evidence(
    finding_dict: Dict[str, Any],
    full_text: str,
    page_map: Optional[List[PageInfo]] = None
) -> Dict[str, Any]:
    """
    Validates a finding's evidence:
    - If finding represents a missing provision, sets `is_omission=True`,
      `evidence_status="POTENTIAL_OMISSION"`, and clears `verbatim_excerpt=None`.
    - If a verbatim quote is provided, verifies it exists in `full_text`.
    - If quote is not found (e.g. AI hallucination or paraphrasing), attempts to locate
      the genuine corresponding sentence in `full_text`.
    - If no supporting text can be verified, reclassifies as `UNVERIFIED_RISK` and strips
      the fake quote. Never returns a fabricated quote.
    """
    is_omission = finding_dict.get("is_omission", False)
    category = (finding_dict.get("category") or "").upper()
    quote = finding_dict.get("verbatim_excerpt")

    # Detect omission categories
    omission_categories = [
        "SCOPE_OMISSION", "MISSING_SCOPE", "MISSING_LIEN_WAIVER",
        "MISSING_ESCALATION", "MISSING_ENDORSEMENT", "POLICY_EXPIRY"
    ]
    if category in omission_categories or not quote or quote.strip() == "":
        finding_dict["is_omission"] = True
        finding_dict["evidence_status"] = "POTENTIAL_OMISSION"
        finding_dict["verbatim_excerpt"] = None
        return finding_dict

    # Check 1: Exact substring match
    if quote in full_text:
        offset = full_text.find(quote)
        finding_dict["char_offset"] = offset
        finding_dict["page_number"] = get_page_number_for_offset(offset, page_map)
        if not finding_dict.get("clause_reference"):
            finding_dict["clause_reference"] = find_nearest_clause_reference(full_text, offset)
        finding_dict["evidence_status"] = "VERIFIED_EXCERPT"
        finding_dict["is_omission"] = False
        return finding_dict

    # Check 2: Normalized whitespace match
    norm_quote = normalize_text_for_search(quote)
    norm_full = normalize_text_for_search(full_text)
    if norm_quote in norm_full:
        # Locate the approximate character in the original full_text
        words = quote.strip().split()
        if len(words) >= 3:
            first_three = " ".join(words[:3])
            m = re.search(re.escape(first_three), full_text, re.IGNORECASE)
            if m:
                offset = m.start()
                finding_dict["char_offset"] = offset
                finding_dict["page_number"] = get_page_number_for_offset(offset, page_map)
                if not finding_dict.get("clause_reference"):
                    finding_dict["clause_reference"] = find_nearest_clause_reference(full_text, offset)
                finding_dict["evidence_status"] = "VERIFIED_EXCERPT"
                finding_dict["is_omission"] = False
                return finding_dict

    # Check 3: Candidate sentence re-anchoring
    # If the quote was altered by LLM, try to find a true sentence in full_text containing keywords
    keywords = [w for w in re.findall(r'\b[A-Za-z0-9\-]{4,}\b', quote.lower()) if w not in {"shall", "contractor", "subcontractor", "with", "this", "that", "from"}]
    best_candidate_sentence = None
    best_candidate_offset = -1
    best_score = 0

    sentences = re.split(r'(?<=[.!?\n])\s+', full_text)
    curr_char = 0
    for s in sentences:
        s_len = len(s)
        s_lower = s.lower()
        matched_kw = sum(1 for kw in keywords if kw in s_lower)
        if matched_kw > best_score and matched_kw >= 2:
            best_score = matched_kw
            best_candidate_sentence = s.strip()
            best_candidate_offset = curr_char
        curr_char += s_len + 1

    if best_candidate_sentence and best_score >= len(keywords) * 0.4:
        # Re-anchor to the actual sentence from the document
        finding_dict["verbatim_excerpt"] = best_candidate_sentence[:380]
        finding_dict["char_offset"] = best_candidate_offset
        finding_dict["page_number"] = get_page_number_for_offset(best_candidate_offset, page_map)
        if not finding_dict.get("clause_reference"):
            finding_dict["clause_reference"] = find_nearest_clause_reference(full_text, best_candidate_offset)
        finding_dict["evidence_status"] = "VERIFIED_EXCERPT"
        finding_dict["is_omission"] = False
        return finding_dict

    # Check 4: The quotation is completely fabricated / not in document
    # Reject the fake quote and flag as UNVERIFIED_RISK or POTENTIAL_OMISSION
    finding_dict["verbatim_excerpt"] = None
    finding_dict["evidence_status"] = "UNVERIFIED_RISK"
    finding_dict["is_omission"] = True
    finding_dict["page_number"] = None
    finding_dict["clause_reference"] = None
    if not finding_dict.get("commercial_risk_analysis"):
        finding_dict["commercial_risk_analysis"] = finding_dict.get("commercial_impact", "")
    finding_dict["commercial_risk_analysis"] += (
        " [Evidence Note: Verbatim supporting excerpt could not be verified in the submitted document. "
        "Reviewing as an unverified contractual risk or potential omission.]"
    )
    return finding_dict
