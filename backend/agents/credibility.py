"""Source Credibility Agent: evaluates reliability and authority of discovered sources."""

from typing import Any, Dict, List

from services.llm_client import LLMClient

_AUTHORITATIVE_DOMAINS = {
    "epa.gov": 0.96,
    "iea.org": 0.95,
    "ipcc.ch": 0.97,
    "science.nasa.gov": 0.96,
    "nasa.gov": 0.96,
    "who.int": 0.95,
    "nature.com": 0.94,
    "science.org": 0.94,
    "theicct.org": 0.91,
    "ncbi.nlm.nih.gov": 0.93,
    "pubmed.ncbi.nlm.nih.gov": 0.93,
    "ieee.org": 0.92,
}


def _score_source_heuristic(src: Dict[str, Any]) -> Dict[str, Any]:
    domain = (src.get("domain") or "").lower()
    src_type = src.get("source_type", "news")
    pub_date = str(src.get("published_date") or "")

    score = 0.62
    reasons: List[str] = []

    if domain in _AUTHORITATIVE_DOMAINS:
        score = _AUTHORITATIVE_DOMAINS[domain]
        reasons.append(f"Recognized authoritative domain ({domain})")
    elif domain.endswith((".gov", ".edu", ".int")) or ".gov." in domain:
        score = 0.90
        reasons.append("Official government/academic institution domain")
    elif src_type == "research" or "doi.org" in domain or "openalex.org" in domain:
        score = 0.87
        reasons.append("Peer-reviewed or indexed scholarly research")
    elif src_type == "official":
        score = 0.88
        reasons.append("Official institutional publication")
    elif src_type == "encyclopedia":
        score = 0.74
        reasons.append("Secondary encyclopedic reference (requires primary source corroboration)")
    else:
        score = 0.64
        reasons.append("General web/news source")

    if any(yr in pub_date for yr in ("2026", "2025", "2024", "2023")):
        score = min(0.98, score + 0.02)
        reasons.append(f"Recent publication ({pub_date})")

    if score >= 0.85:
        tier = "Tier 1 - Authoritative"
    elif score >= 0.70:
        tier = "Tier 2 - Reliable"
    else:
        tier = "Tier 3 - Mixed / Secondary"

    return {
        **src,
        "credibility_score": round(score, 3),
        "credibility_tier": tier,
        "credibility_rationale": "; ".join(reasons),
    }


def run_credibility_evaluation(
    sources: List[Dict[str, Any]],
    llm: LLMClient,
    use_llm: bool = True,
) -> List[Dict[str, Any]]:
    """Assign credibility scores, tiers, and rationales to all discovered sources."""
    evaluated = [_score_source_heuristic(src) for src in sources]

    # Optionally refine top non-institutional web sources via LLM (capped at 2 calls to avoid rate-limit stalls)
    if use_llm and llm.is_generative_enabled:
        llm_checks = 0
        for idx, src in enumerate(evaluated):
            if llm_checks >= 2:
                break
            domain = (src.get("domain") or "").lower()
            if (
                domain in _AUTHORITATIVE_DOMAINS
                or domain.endswith((".gov", ".edu", ".int"))
                or "wikipedia.org" in domain
                or src.get("source_type") in {"research", "official"}
            ):
                continue
            llm_checks += 1
            resp = llm.generate_json(
                "You are the Source Credibility Agent. Score source reliability from 0.0 to 1.0 based on "
                "domain authority, scholarly rigor, and objectivity. Return JSON: "
                "{'credibility_score': float, 'credibility_rationale': str}.",
                f"Title: {src['title']}\nDomain: {src['domain']}\nType: {src['source_type']}\nSnippet: {src['snippet'][:300]}",
            )
            if resp and "credibility_score" in resp:
                try:
                    llm_score = max(0.1, min(0.98, float(resp["credibility_score"])))
                    blended = round(0.5 * src["credibility_score"] + 0.5 * llm_score, 3)
                    src["credibility_score"] = blended
                    if blended >= 0.85:
                        src["credibility_tier"] = "Tier 1 - Authoritative"
                    elif blended >= 0.70:
                        src["credibility_tier"] = "Tier 2 - Reliable"
                    else:
                        src["credibility_tier"] = "Tier 3 - Mixed / Secondary"
                    if resp.get("credibility_rationale"):
                        src["credibility_rationale"] = str(resp["credibility_rationale"]).strip()
                    evaluated[idx] = src
                except (TypeError, ValueError):
                    pass

    return evaluated
