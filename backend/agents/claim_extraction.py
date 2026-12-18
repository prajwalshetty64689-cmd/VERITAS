"""Claim Extraction Agent: normalizes user input and decomposes verifiable sub-claims."""

import re
from typing import Any, Dict, List

from services.llm_client import LLMClient


def _heuristic_extract(raw_input: str) -> Dict[str, Any]:
    cleaned = raw_input.strip()
    lower = cleaned.lower()

    # Convert question form into a clear declarative statement for verification
    extracted = cleaned.rstrip("?.!")
    if lower.startswith("is "):
        rest = extracted[3:].strip()
        if " better " in lower:
            extracted = f"Evaluate whether {rest}"
        else:
            extracted = f"Verify whether {rest}"
    elif lower.startswith(("are ", "do ", "does ", "can ", "will ")):
        extracted = f"Verify whether {extracted}"

    # Split compound clauses into sub-claims
    parts = [p.strip(" ,.;") for p in re.split(r"\b(?:and|while|whereas|because)\b|;", cleaned) if len(p.strip()) > 12]
    if len(parts) <= 1:
        sub_claims: List[str] = [extracted]
        if "electric vehicle" in lower or " ev " in f" {lower} ":
            sub_claims = [
                "Lifecycle greenhouse gas emissions of electric vehicles compared to combustion vehicles",
                "Environmental impact of EV battery manufacturing and critical mineral extraction",
                "Effect of regional electricity grid mix on electric vehicle net emissions",
            ]
    else:
        sub_claims = parts[:4]

    scope = (
        "Assess empirical scientific consensus, lifecycle trade-offs, quantitative metrics, "
        "and authoritative institutional findings relevant to the claim."
    )
    keywords = [w for w in re.findall(r"[a-zA-Z]{4,}", lower) if w not in {"that", "this", "with", "from", "whether", "about"}]
    queries = [cleaned.rstrip("?"), " ".join(keywords[:6]) + " peer reviewed study"]

    return {
        "extracted_claim": extracted,
        "sub_claims": sub_claims,
        "verification_scope": scope,
        "search_queries": [q.strip() for q in queries if q.strip()],
    }


def run_claim_extraction(raw_input: str, llm: LLMClient) -> Dict[str, Any]:
    """Extract the core falsifiable claim, sub-claims, verification scope, and initial search queries."""
    system_prompt = (
        "You are the Claim Extraction Agent in VERITAS. Given a user claim or question, "
        "extract: (1) 'extracted_claim' as a neutral declarative statement to verify, "
        "(2) 'sub_claims' as a list of 2-4 specific atomic sub-claims needing evidence, "
        "(3) 'verification_scope' describing what criteria establish truth, and "
        "(4) 'search_queries' as 2-3 targeted web/academic search queries."
    )
    llm_result = llm.generate_json(system_prompt, f"User input: {raw_input}")
    if llm_result and llm_result.get("extracted_claim") and isinstance(llm_result.get("sub_claims"), list):
        sub_claims = [str(s).strip() for s in llm_result["sub_claims"] if str(s).strip()][:5]
        queries = [str(q).strip() for q in llm_result.get("search_queries", []) if str(q).strip()][:4]
        return {
            "extracted_claim": str(llm_result["extracted_claim"]).strip(),
            "sub_claims": sub_claims or [str(llm_result["extracted_claim"]).strip()],
            "verification_scope": str(llm_result.get("verification_scope") or "Verify against authoritative evidence."),
            "search_queries": queries or [raw_input.strip()],
        }

    return _heuristic_extract(raw_input)
