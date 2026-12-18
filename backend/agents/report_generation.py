"""Report Generation Agent: produces verdict, confidence, uncertainty, citations, and Markdown export."""

from typing import Any, Dict, List

from services.llm_client import LLMClient


def _compute_verdict_and_confidence(
    sources: List[Dict[str, Any]],
    evidence_items: List[Dict[str, Any]],
    contradictions: List[Dict[str, Any]],
    cross_ref: Dict[str, Any],
) -> Dict[str, Any]:
    if not sources or not evidence_items:
        return {
            "verdict": "INSUFFICIENT EVIDENCE",
            "confidence_score": 20.0,
            "uncertainty_score": 80.0,
        }

    sup = cross_ref.get("support_ratio", 0.0)
    ref = cross_ref.get("refute_ratio", 0.0)
    nua = cross_ref.get("nuance_ratio", 0.0)
    high_cred = cross_ref.get("high_credibility_count", 0)
    high_sev_conflicts = sum(1 for c in contradictions if c.get("severity") == "high")

    if sup >= 0.65 and ref < 0.15 and nua < 0.25 and high_sev_conflicts == 0:
        verdict = "TRUE"
    elif (sup + 0.6 * nua) >= 0.60 and ref < 0.20:
        verdict = "MOSTLY TRUE" if nua < 0.45 else "MIXED / NUANCED"
    elif ref >= 0.65 and sup < 0.15:
        verdict = "FALSE"
    elif ref >= 0.50 and sup < 0.30:
        verdict = "MOSTLY FALSE"
    elif sup > 0.15 or nua > 0.15 or ref > 0.15:
        verdict = "MIXED / NUANCED"
    else:
        verdict = "INSUFFICIENT EVIDENCE"

    avg_cred = sum(s.get("credibility_score", 0.5) for s in sources) / max(1, len(sources))
    evidence_factor = min(1.0, len(evidence_items) / 4.0)
    conflict_penalty = min(0.28, high_sev_conflicts * 0.12 + len(contradictions) * 0.03)
    margin = abs(sup - ref)

    raw_conf = 100.0 * (0.45 * avg_cred + 0.30 * evidence_factor + 0.25 * max(margin, nua * 0.7))
    confidence = round(max(15.0, min(96.0, raw_conf - conflict_penalty * 100.0)), 1)
    if high_cred >= 2 and verdict in {"TRUE", "MOSTLY TRUE", "FALSE"}:
        confidence = round(max(confidence, 74.0), 1)
    uncertainty = round(max(4.0, 100.0 - confidence), 1)

    return {
        "verdict": verdict,
        "confidence_score": confidence,
        "uncertainty_score": uncertainty,
    }


def _render_markdown(report: Dict[str, Any]) -> str:
    lines = [
        "# VERITAS Verification Report",
        "",
        f"**Claim:** {report['extracted_claim']}",
        f"**Verdict:** `{report['verdict']}`",
        f"**Confidence:** {report['confidence_score']}% | **Uncertainty:** {report['uncertainty_score']}%",
        "",
        "## Executive Summary",
        report["executive_summary"],
        "",
        "## Sub-Claims Evaluated",
    ]
    for sc in report.get("sub_claims", []):
        lines.append(f"- {sc}")

    lines.extend(["", "## Key Evidence Findings"])
    for ev in report.get("key_findings", []):
        lines.append(f"- **[{ev['stance'].upper()}]** ({ev['sub_claim']}) — {ev['excerpt']} *(Source: {ev['source_title']})*")

    lines.extend(["", "## Contradictions & Caveats"])
    if report.get("contradictions"):
        for c in report["contradictions"]:
            lines.append(f"- **[{c['severity'].upper()}]** {c['description']} — *Resolution:* {c['resolution_note']}")
    else:
        lines.append("- No major contradictions identified across reviewed sources.")

    lines.extend(["", "## Uncertainty Factors"])
    for uf in report.get("uncertainty_factors", []):
        lines.append(f"- {uf}")

    lines.extend(["", "## Citations"])
    for idx, cit in enumerate(report.get("citations", []), start=1):
        lines.append(
            f"{idx}. [{cit['title']}]({cit['url']}) — `{cit['credibility_tier']}` "
            f"(Score: {cit['credibility_score']:.2f})"
        )

    return "\n".join(lines)


def run_report_generation(
    raw_input: str,
    extracted_claim: str,
    sub_claims: List[str],
    sources: List[Dict[str, Any]],
    evidence_items: List[Dict[str, Any]],
    contradictions: List[Dict[str, Any]],
    cross_ref: Dict[str, Any],
    llm: LLMClient,
) -> Dict[str, Any]:
    """Generate final verification report JSON and Markdown with verdict, confidence, and citations."""
    metrics = _compute_verdict_and_confidence(sources, evidence_items, contradictions, cross_ref)

    executive_summary = (
        f"VERITAS evaluated '{extracted_claim}' using {len(sources)} source(s) and {len(evidence_items)} "
        f"extracted evidence item(s). {cross_ref.get('consensus_summary', '')} "
        f"Overall assessment: {metrics['verdict']} ({metrics['confidence_score']}% confidence)."
    )

    uncertainty_factors: List[str] = []
    if cross_ref.get("uncovered_sub_claims"):
        uncertainty_factors.append(
            f"{len(cross_ref['uncovered_sub_claims'])} sub-claim(s) had limited direct coverage."
        )
    if contradictions:
        uncertainty_factors.append(
            f"{len(contradictions)} scope caveat(s) or conflicting finding(s) require contextual interpretation."
        )
    if len(sources) < 4:
        uncertainty_factors.append("Relatively small source sample; broader literature search could refine precision.")
    if not uncertainty_factors:
        uncertainty_factors.append("Minor residual uncertainty due to evolving real-world data and regional variance.")

    if llm.is_generative_enabled:
        evidence_brief = "\n".join(
            f"- [{e['stance']}] {e['source_title']}: {e['excerpt'][:180]}" for e in evidence_items[:6]
        )
        llm_resp = llm.generate_json(
            "You are the Report Generation Agent in VERITAS. Write a crisp, objective executive summary "
            "and list 2-3 specific uncertainty factors based strictly on the provided evidence. "
            "Return JSON: {'executive_summary': str, 'uncertainty_factors': [str]}.",
            f"Original query: {raw_input}\nClaim: {extracted_claim}\n"
            f"Provisional verdict: {metrics['verdict']} ({metrics['confidence_score']}%)\n"
            f"Cross-reference: {cross_ref.get('consensus_summary')}\nEvidence:\n{evidence_brief}",
        )
        if llm_resp:
            if llm_resp.get("executive_summary"):
                executive_summary = str(llm_resp["executive_summary"]).strip()
            if isinstance(llm_resp.get("uncertainty_factors"), list) and llm_resp["uncertainty_factors"]:
                uncertainty_factors = [str(u).strip() for u in llm_resp["uncertainty_factors"] if str(u).strip()][:4]

    citations = [
        {
            "title": s["title"],
            "url": s["url"],
            "domain": s["domain"],
            "source_type": s["source_type"],
            "credibility_score": s.get("credibility_score", 0.5),
            "credibility_tier": s.get("credibility_tier", "Tier 2 - Reliable"),
            "published_date": s.get("published_date"),
        }
        for s in sorted(sources, key=lambda item: item.get("credibility_score", 0.0), reverse=True)
    ]

    key_findings = [
        {
            "sub_claim": e["sub_claim"],
            "stance": e["stance"],
            "relevance_score": e["relevance_score"],
            "excerpt": e["excerpt"],
            "source_title": e["source_title"],
            "source_url": e["source_url"],
        }
        for e in evidence_items[:8]
    ]

    report_json = {
        "raw_input": raw_input,
        "extracted_claim": extracted_claim,
        "verdict": metrics["verdict"],
        "confidence_score": metrics["confidence_score"],
        "uncertainty_score": metrics["uncertainty_score"],
        "executive_summary": executive_summary,
        "sub_claims": sub_claims,
        "key_findings": key_findings,
        "contradictions": contradictions,
        "uncertainty_factors": uncertainty_factors,
        "cross_reference_metrics": {
            "support_ratio": cross_ref.get("support_ratio", 0.0),
            "nuance_ratio": cross_ref.get("nuance_ratio", 0.0),
            "refute_ratio": cross_ref.get("refute_ratio", 0.0),
            "high_credibility_sources": cross_ref.get("high_credibility_count", 0),
        },
        "citations": citations,
    }

    return {
        "verdict": metrics["verdict"],
        "confidence_score": metrics["confidence_score"],
        "uncertainty_score": metrics["uncertainty_score"],
        "report_json": report_json,
        "report_markdown": _render_markdown(report_json),
    }
