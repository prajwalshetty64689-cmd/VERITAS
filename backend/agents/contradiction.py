"""Contradiction Agent: detects conflicting claims, trade-offs, and stance divergences."""

from typing import Any, Dict, List

from services.llm_client import LLMClient
from services.ml_nlp_engine import predict_nli


def run_contradiction_detection(
    extracted_claim: str,
    evidence_items: List[Dict[str, Any]],
    llm: LLMClient,
) -> List[Dict[str, Any]]:
    """Identify conflicts between supporting, refuting, and nuanced evidence items."""
    if len(evidence_items) < 2:
        return []

    if llm.is_generative_enabled:
        evidence_summary = "\n".join(
            f"- [{item['stance']}] {item['source_title']}: {item['excerpt'][:220]}"
            for item in evidence_items[:10]
        )
        llm_resp = llm.generate_json(
            "You are the Contradiction Agent. Compare the evidence items and identify genuine contradictions, "
            "methodological disagreements, or scope caveats. Return JSON with key 'contradictions' as a list of objects "
            "each containing 'source_a_title', 'source_b_title', 'description', 'severity' ('low'|'medium'|'high'), "
            "and 'resolution_note'. Return an empty list if sources are consistent.",
            f"Claim: {extracted_claim}\n\nEvidence:\n{evidence_summary}",
        )
        if llm_resp and isinstance(llm_resp.get("contradictions"), list):
            parsed: List[Dict[str, Any]] = []
            for item in llm_resp["contradictions"][:6]:
                if isinstance(item, dict) and item.get("description"):
                    sev = str(item.get("severity", "medium")).lower()
                    if sev not in {"low", "medium", "high"}:
                        sev = "medium"
                    parsed.append(
                        {
                            "source_a_title": str(item.get("source_a_title", "")),
                            "source_b_title": str(item.get("source_b_title", "")),
                            "description": str(item["description"]).strip(),
                            "severity": sev,
                            "resolution_note": str(item.get("resolution_note", "")).strip(),
                        }
                    )
            return parsed

    # Hybrid Neural NLI + Deterministic contradiction & caveat detection
    contradictions: List[Dict[str, Any]] = []
    supports = [e for e in evidence_items if e["stance"] == "supports"]
    refutes = [e for e in evidence_items if e["stance"] == "refutes"]
    nuanced = [e for e in evidence_items if e["stance"] == "nuanced"]

    if supports and refutes:
        for ref in refutes[:2]:
            sup = supports[0]
            nli_pair = predict_nli(sup["excerpt"], ref["excerpt"])
            nli_score = nli_pair.get("contradiction", 0.0)
            contradictions.append(
                {
                    "source_a_title": sup["source_title"],
                    "source_b_title": ref["source_title"],
                    "description": (
                        f"Direct stance divergence: '{sup['source_title']}' supports the claim, while "
                        f"'{ref['source_title']}' reports refuting findings "
                        f"(NLI contradiction confidence: {nli_score:.0%})."
                    ),
                    "severity": "high",
                    "resolution_note": "Evaluate source credibility tiers and methodological scope.",
                }
            )

    if supports and nuanced:
        sup = supports[0]
        nu = nuanced[0]
        nli_pair = predict_nli(sup["excerpt"], nu["excerpt"])
        nli_score = nli_pair.get("contradiction", 0.0)
        contradictions.append(
            {
                "source_a_title": sup["source_title"],
                "source_b_title": nu["source_title"],
                "description": (
                    f"Scope & lifecycle caveat: '{sup['source_title']}' emphasizes aggregate net benefits, "
                    f"whereas '{nu['source_title']}' highlights upstream/contextual trade-offs "
                    f"(NLI divergence: {nli_score:.0%})."
                ),
                "severity": "medium" if nli_score >= 0.45 else "low",
                "resolution_note": (
                    "Both findings are reconcilable when distinguishing full lifecycle averages from "
                    "localized supply-chain or regional energy-mix impacts."
                ),
            }
        )

    # Also scan pairs with pure Neural NLI even if heuristic stances looked similar
    if not contradictions and len(evidence_items) >= 2:
        first = evidence_items[0]
        for other in evidence_items[1:4]:
            nli_pair = predict_nli(first["excerpt"], other["excerpt"])
            if nli_pair.get("contradiction", 0.0) >= 0.55:
                contradictions.append(
                    {
                        "source_a_title": first["source_title"],
                        "source_b_title": other["source_title"],
                        "description": (
                            f"Neural NLI detected tension between '{first['source_title']}' and "
                            f"'{other['source_title']}' ({nli_pair['contradiction']:.0%} contradiction score)."
                        ),
                        "severity": "medium",
                        "resolution_note": "Cross-check methodological scope and publication context.",
                    }
                )
                break

    return contradictions
