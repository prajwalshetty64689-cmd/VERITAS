"""Evidence Analysis Agent: evaluates source relevance and stance against each sub-claim."""

import re
from typing import Any, Dict, List

from database.vector_store import cosine_similarity, generate_embedding
from services.llm_client import LLMClient
from services.ml_nlp_engine import analyze_nlp_signals, predict_nli

_REFUTE_CUES = {
    "false",
    "debunked",
    "myth",
    "no evidence",
    "contrary",
    "worse",
    "refutes",
    "contradicts",
    "not true",
    "higher emissions overall",
}
_NUANCE_CUES = {
    "however",
    "though",
    "trade-off",
    "trade-offs",
    "depends",
    "challenge",
    "challenges",
    "mitigate",
    "impact",
    "mining",
    "coal",
    "carbon debt",
    "varies",
}
_SUPPORT_CUES = {
    "reduce",
    "reduces",
    "fewer",
    "lower",
    "confirm",
    "confirms",
    "beneficial",
    "typically generate significantly fewer",
    "unequivocally",
    "supports",
    "better",
    "offset",
}


def _classify_stance_heuristic(snippet: str) -> str:
    lower = snippet.lower()
    has_refute = any(cue in lower for cue in _REFUTE_CUES)
    has_nuance = any(cue in lower for cue in _NUANCE_CUES)
    has_support = any(cue in lower for cue in _SUPPORT_CUES)

    if has_refute and not has_support:
        return "refutes"
    if has_support and has_nuance:
        return "nuanced"
    if has_support:
        return "supports"
    if has_nuance:
        return "nuanced"
    return "neutral"


def _token_overlap(text_a: str, text_b: str) -> float:
    toks_a = set(re.findall(r"[a-z0-9]{3,}", text_a.lower()))
    toks_b = set(re.findall(r"[a-z0-9]{3,}", text_b.lower()))
    if not toks_a or not toks_b:
        return 0.0
    return len(toks_a & toks_b) / max(1, min(len(toks_a), len(toks_b)))


def run_evidence_analysis(
    extracted_claim: str,
    sub_claims: List[str],
    sources: List[Dict[str, Any]],
    llm: LLMClient,
) -> List[Dict[str, Any]]:
    """Analyze each source against sub-claims using vector similarity and LLM/heuristic reasoning."""
    if not sources:
        return []

    sub_embeddings = [(sc, generate_embedding(sc)) for sc in sub_claims]
    evidence_items: List[Dict[str, Any]] = []

    for src in sources:
        snippet = (src.get("snippet") or "").strip()
        if not snippet:
            continue
        src_embed = src.get("embedding") or generate_embedding(f"{src.get('title', '')}. {snippet}")

        # Pick best matching sub-claim via vector cosine similarity + lexical overlap
        best_sub = sub_claims[0] if sub_claims else extracted_claim
        best_rel = 0.0
        for sc, sc_vec in sub_embeddings:
            sim = max(0.0, cosine_similarity(src_embed, sc_vec))
            lex = _token_overlap(f"{src.get('title', '')} {snippet}", sc)
            score = round(min(0.99, 0.55 * sim + 0.45 * lex + 0.25), 3)
            if score > best_rel:
                best_rel = score
                best_sub = sc

        stance = _classify_stance_heuristic(snippet)
        nli_sub = predict_nli(snippet, best_sub)
        nli_main = predict_nli(snippet, extracted_claim)
        nlp_meta = analyze_nlp_signals(snippet)

        entail = max(nli_sub["entailment"], nli_main["entailment"])
        contra = max(nli_sub["contradiction"], nli_main["contradiction"])
        has_nuance_cues = any(cue in snippet.lower() for cue in _NUANCE_CUES)

        if (contra >= 0.55 and not has_nuance_cues) or (contra >= 0.35 and contra > entail * 3.5 and stance == "neutral" and not has_nuance_cues):
            stance = "refutes"
        elif entail >= 0.38 or (entail > contra * 2.5 and entail >= 0.08 and stance == "neutral"):
            stance = "nuanced" if has_nuance_cues else "supports"

        nli_tag = (
            f"DeBERTa NLI (entail={entail:.0%}, contra={contra:.0%})"
            if nli_main.get("model") != "heuristic-fallback"
            else "Heuristic + Semantic"
        )
        notes = (
            f"{nli_tag} • VADER={nlp_meta['sentiment_label']} • "
            f"Vector match={best_rel:.2f}."
        )

        # Upgrade analysis using LLM if configured
        if llm.is_generative_enabled:
            llm_resp = llm.generate_json(
                "You are the Evidence Analysis Agent. Evaluate how the source snippet relates to the claim/sub-claim. "
                "Return JSON with keys: 'stance' ('supports' | 'refutes' | 'nuanced' | 'neutral'), "
                "'relevance_score' (float 0.0-1.0), and 'analysis_notes' (1 concise sentence).",
                f"Main claim: {extracted_claim}\nSub-claim: {best_sub}\n"
                f"Source ({src.get('title')}): {snippet}",
            )
            if llm_resp:
                candidate_stance = str(llm_resp.get("stance", stance)).lower()
                if candidate_stance in {"supports", "refutes", "nuanced", "neutral"}:
                    stance = candidate_stance
                try:
                    best_rel = max(0.0, min(1.0, float(llm_resp.get("relevance_score", best_rel))))
                except (TypeError, ValueError):
                    pass
                if llm_resp.get("analysis_notes"):
                    notes = str(llm_resp["analysis_notes"]).strip()

        evidence_items.append(
            {
                "source_url": src["url"],
                "source_title": src["title"],
                "sub_claim": best_sub,
                "excerpt": snippet[:450],
                "stance": stance,
                "relevance_score": round(best_rel, 3),
                "analysis_notes": notes,
                "embedding": generate_embedding(snippet),
            }
        )

    evidence_items.sort(key=lambda e: e["relevance_score"], reverse=True)
    return evidence_items
