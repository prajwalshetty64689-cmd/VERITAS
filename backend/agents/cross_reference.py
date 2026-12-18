"""Cross-Reference Agent: synthesizes multi-source consensus and checks evidence sufficiency."""

from typing import Any, Dict, List


def run_cross_reference(
    extracted_claim: str,
    sub_claims: List[str],
    sources: List[Dict[str, Any]],
    evidence_items: List[Dict[str, Any]],
    contradictions: List[Dict[str, Any]],
    iteration: int,
    max_iterations: int,
) -> Dict[str, Any]:
    """Compare evidence across credible sources and determine whether more discovery is needed."""
    cred_by_url = {s["url"]: s.get("credibility_score", 0.5) for s in sources}

    weighted_support = 0.0
    weighted_refute = 0.0
    weighted_nuance = 0.0
    total_weight = 0.0

    for ev in evidence_items:
        cred = cred_by_url.get(ev.get("source_url", ""), 0.5)
        rel = ev.get("relevance_score", 0.5)
        weight = max(0.05, cred * rel)
        total_weight += weight

        stance = ev.get("stance", "neutral")
        if stance == "supports":
            weighted_support += weight
        elif stance == "refutes":
            weighted_refute += weight
        elif stance == "nuanced":
            weighted_nuance += weight

    # Check sub-claim coverage
    covered_subs = {ev.get("sub_claim") for ev in evidence_items if ev.get("relevance_score", 0.0) >= 0.35}
    uncovered_subs = [sc for sc in sub_claims if sc not in covered_subs]

    high_cred_sources = [s for s in sources if s.get("credibility_score", 0.0) >= 0.75]
    is_sufficient = (
        len(sources) >= 3
        and len(high_cred_sources) >= 2
        and len(evidence_items) >= 2
        and (len(uncovered_subs) == 0 or iteration >= max_iterations)
    )

    refined_queries: List[str] = []
    if not is_sufficient and iteration < max_iterations:
        if uncovered_subs:
            refined_queries = [f"{sc} official research" for sc in uncovered_subs[:2]]
        else:
            refined_queries = [f"{extracted_claim} peer reviewed meta analysis"]

    support_ratio = round(weighted_support / total_weight, 3) if total_weight else 0.0
    refute_ratio = round(weighted_refute / total_weight, 3) if total_weight else 0.0
    nuance_ratio = round(weighted_nuance / total_weight, 3) if total_weight else 0.0

    consensus_summary = (
        f"Cross-referenced {len(evidence_items)} evidence items across {len(sources)} sources "
        f"({len(high_cred_sources)} high-credibility). Weighted stance distribution — "
        f"Support: {support_ratio:.0%}, Nuanced: {nuance_ratio:.0%}, Refute: {refute_ratio:.0%}. "
        f"Detected {len(contradictions)} contradiction/caveat item(s)."
    )

    return {
        "is_sufficient": is_sufficient,
        "support_ratio": support_ratio,
        "refute_ratio": refute_ratio,
        "nuance_ratio": nuance_ratio,
        "high_credibility_count": len(high_cred_sources),
        "uncovered_sub_claims": uncovered_subs,
        "refined_queries": refined_queries,
        "consensus_summary": consensus_summary,
    }
