"""Advanced Built-in NLP Synthesis Engine (BM25 + LexRank Centrality + MMR Diversity)."""

import math
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from database.vector_store import cosine_similarity, generate_embeddings_batch
from services.search_client import extract_core_terms

_NOISE_PHRASES = (
    "i examine",
    "we examine",
    "this paper",
    "in this study",
    "in this article",
    "this is a list of",
    "below is a detailed list",
    "enjoy the videos and music",
    "cookies help us",
    "skip to main content",
)


def split_clean_sentences(text: str) -> List[str]:
    cleaned = re.sub(r"\s+", " ", (text or "")).strip()
    if not cleaned:
        return []
    parts = re.split(r"(?<=[.!?])\s+", cleaned)
    out: List[str] = []
    for p in parts:
        s = p.strip()
        if len(s) < 28 or len(s) > 520:
            continue
        sl = s.lower()
        if any(noise in sl for noise in _NOISE_PHRASES):
            continue
        out.append(s)
    return out


def humanize_sentence(sent: str) -> str:
    m = re.match(r"^Current incumbent of ([^:]+):\s*(.+?)\.?$", sent, flags=re.I)
    if m:
        role, person = m.group(1).strip(), m.group(2).strip(" .'")
        return f"{person} is the current {role}."
    m2 = re.match(
        r"^(Capital|Founder|Founders|CEO|President|Prime Minister|Leader) of ([^:]+):\s*(.+?)\.?$",
        sent,
        flags=re.I,
    )
    if m2:
        field, subject, val = m2.group(1).strip(), m2.group(2).strip(), m2.group(3).strip(" .'")
        return f"The {field.lower()} of {subject} is {val}."
    return sent


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]{2,}", (text or "").lower())


def rank_sentences_bm25_mmr(
    query: str,
    sources: List[Dict[str, Any]],
    preferred_types: Set[str] | None = None,
    top_k: int = 6,
    mmr_lambda: float = 0.72,
) -> List[Tuple[str, int, float]]:
    """Rank sentences using BM25 + Neural SentenceTransformer Embeddings + LexRank + MMR."""
    query_terms = extract_core_terms(query)

    docs: List[Dict[str, Any]] = []
    for src_idx, src in enumerate(sources, start=1):
        src_type = src.get("source_type", "news")
        if preferred_types and src_type not in preferred_types:
            continue
        sents = split_clean_sentences(src.get("snippet", ""))
        for s_pos, raw in enumerate(sents):
            sent = humanize_sentence(raw)
            tokens = _tokenize(sent)
            if not tokens:
                continue
            docs.append(
                {
                    "text": sent,
                    "cite": src_idx,
                    "tokens": tokens,
                    "vec": [],
                    "src_match": src.get("query_match_score", 0.35),
                    "src_cred": src.get("credibility_score", 0.55),
                    "src_type": src_type,
                    "is_lead": s_pos == 0,
                }
            )

    if not docs:
        return []

    encoded = generate_embeddings_batch([query] + [d["text"] for d in docs])
    q_vec = encoded[0]
    for i, d in enumerate(docs):
        d["vec"] = encoded[i + 1]

    # 1. BM25 Okapi Scoring
    n_docs = len(docs)
    avg_dl = sum(len(d["tokens"]) for d in docs) / max(1, n_docs)
    df: Dict[str, int] = {}
    for d in docs:
        for t in set(d["tokens"]):
            df[t] = df.get(t, 0) + 1

    k1 = 1.5
    b = 0.75
    bm25_scores: List[float] = []
    for d in docs:
        dl = len(d["tokens"])
        tf_map: Dict[str, int] = {}
        for t in d["tokens"]:
            tf_map[t] = tf_map.get(t, 0) + 1
        score = 0.0
        for qt in query_terms:
            tf = tf_map.get(qt, 0)
            if tf == 0:
                continue
            idf = math.log(1.0 + (n_docs - df.get(qt, 0) + 0.5) / (df.get(qt, 0) + 0.5))
            denom = tf + k1 * (1.0 - b + b * (dl / max(1.0, avg_dl)))
            score += idf * ((tf * (k1 + 1.0)) / max(1e-6, denom))
        bm25_scores.append(score)

    max_bm25 = max(bm25_scores) if bm25_scores else 1.0
    max_bm25 = max(max_bm25, 1e-6)

    # 2. LexRank Consensus Centrality across sentences
    centrality: List[float] = [0.0] * n_docs
    for i in range(n_docs):
        sim_sum = 0.0
        for j in range(n_docs):
            if i == j:
                continue
            sim = max(0.0, cosine_similarity(docs[i]["vec"], docs[j]["vec"]))
            if sim > 0.22:
                sim_sum += sim
        centrality[i] = sim_sum / max(1, n_docs - 1)

    # 3. Combined Relevance Score
    base_scores: List[float] = []
    for i, d in enumerate(docs):
        bm25_norm = bm25_scores[i] / max_bm25
        vec_sim = max(0.0, cosine_similarity(q_vec, d["vec"]))
        type_boost = 0.12 if d["src_type"] in {"encyclopedia", "official", "news"} else -0.02
        lead_boost = 0.07 if d["is_lead"] else 0.0
        combined = (
            0.38 * bm25_norm
            + 0.24 * vec_sim
            + 0.16 * d["src_match"]
            + 0.12 * d["src_cred"]
            + 0.10 * centrality[i]
            + type_boost
            + lead_boost
        )
        base_scores.append(combined)

    # 4. Maximal Marginal Relevance (MMR) Selection for non-redundant synthesis
    selected_indices: List[int] = []
    remaining = set(range(n_docs))

    while remaining and len(selected_indices) < top_k:
        best_idx = -1
        best_mmr = -1e9
        for idx in remaining:
            rel = base_scores[idx]
            max_sim_to_selected = 0.0
            for sel_idx in selected_indices:
                s = max(0.0, cosine_similarity(docs[idx]["vec"], docs[sel_idx]["vec"]))
                if s > max_sim_to_selected:
                    max_sim_to_selected = s
            mmr = mmr_lambda * rel - (1.0 - mmr_lambda) * max_sim_to_selected
            if mmr > best_mmr:
                best_mmr = mmr
                best_idx = idx
        if best_idx == -1:
            break
        selected_indices.append(best_idx)
        remaining.remove(best_idx)

    return [(docs[i]["text"], docs[i]["cite"], round(base_scores[i], 3)) for i in selected_indices]


def _format_ocr_overview(ocr_context: Optional[Dict[str, Any]], max_items: int = 8) -> str:
    if not ocr_context:
        return ""
    title_hint = (ocr_context.get("title_hint") or "").strip()
    questions = ocr_context.get("questions") or []
    raw_lines = [l.strip() for l in (ocr_context.get("lines") or []) if l.strip()]

    parts: List[str] = ["**Extracted Content from Attached Image:**"]
    if title_hint:
        parts.append(f"- **Detected Subject / Title:** {title_hint}")
    if questions:
        for idx, q in enumerate(questions[:max_items], start=1):
            parts.append(f"- **Item {idx}:** {q}")
    elif raw_lines:
        preview = " | ".join(raw_lines[:6])
        parts.append(f"- **OCR Text Preview:** {preview[:450]}")
    else:
        return ""
    return "\n".join(parts)


def synthesize_structured_answer(
    query: str,
    agent_id: str,
    sources: List[Dict[str, Any]],
    preferred_name: str | None = None,
    image_note: str = "",
    ocr_context: Optional[Dict[str, Any]] = None,
) -> str:
    """Produce a rich, multi-part, non-repetitive answer tailored to query intent, OCR content, and agent role."""
    ql = query.lower()
    is_compare = any(k in ql for k in ("vs", "versus", "compare", "difference", "better"))
    is_how_why = ql.startswith(("how ", "why ", "explain "))
    ocr_block = _format_ocr_overview(ocr_context, max_items=8 if agent_id == "synthesizer_agent" else 5)
    ocr_prefix = f"{ocr_block}\n\n" if ocr_block else ""

    if agent_id == "scholar_agent":
        ranked = rank_sentences_bm25_mmr(query, sources, preferred_types={"research", "official"}, top_k=5)
        if not ranked:
            ranked = rank_sentences_bm25_mmr(query, sources, preferred_types=None, top_k=4)
        if not ranked and not ocr_prefix:
            return "No scholarly or institutional evidence matched the query threshold." + image_note
        points = "\n".join(f"- {s} [{c}]" for s, c, _ in ranked)
        evidence_section = (
            f"**Technical & Research Analysis**\n\n{points}\n\n"
            f"*Synthesized across {len(sources)} ranked source(s) using BM25 + semantic centrality.*"
            if points
            else "Extracted document topics above; no additional academic papers matched."
        )
        return f"{ocr_prefix}{evidence_section}{image_note}"

    if agent_id == "knowledge_agent":
        ranked = rank_sentences_bm25_mmr(query, sources, preferred_types={"encyclopedia", "news", "official"}, top_k=5)
        if not ranked:
            ranked = rank_sentences_bm25_mmr(query, sources, preferred_types=None, top_k=5)
        if not ranked and not ocr_prefix:
            return f"No encyclopedic or web records matched '{query}'." + image_note
        lead_para = " ".join(f"{s} [{c}]" for s, c, _ in ranked[:3])
        extra = "\n".join(f"- {s} [{c}]" for s, c, _ in ranked[3:])
        body = f"**Detailed Overview**\n\n{lead_para}" if lead_para else "**Image Text Summary Completed**"
        if extra:
            body += f"\n\n**Additional Context**\n{extra}"
        return f"{ocr_prefix}{body}{image_note}"

    if agent_id == "analyst_agent":
        ranked = rank_sentences_bm25_mmr(query, sources, preferred_types=None, top_k=4)
        tier1 = sum(1 for s in sources if s.get("credibility_score", 0.0) >= 0.85)
        avg_cred = sum(s.get("credibility_score", 0.5) for s in sources) / max(1, len(sources))
        bullets = "\n".join(f"- {s} [{c}]" for s, c, _ in ranked)
        return (
            f"{ocr_prefix}**Cross-Source Verification & Nuance**\n\n"
            f"{bullets if bullets else 'Verified text directly from uploaded image OCR.'}\n\n"
            f"**Reliability Metrics:** {len(sources)} source(s) audited "
            f"({tier1} Tier-1 authoritative • mean trust {avg_cred:.0%})." + image_note
        )

    # Executive Synthesizer Agent
    ranked = rank_sentences_bm25_mmr(query, sources, preferred_types=None, top_k=5)
    if not ranked and not ocr_prefix:
        return (
            f"{preferred_name + ', ' if preferred_name else ''}I couldn't find verified live sources for '{query}'. "
            "Connect a free Gemini or Groq key in **System & APIs** for open-ended neural generation."
            + image_note
        )

    prefix = f"{preferred_name}, " if preferred_name else ""
    summary_para = " ".join(f"{s} [{c}]" for s, c, _ in ranked[:2]) if ranked else ""
    supporting = ranked[2:]

    heading = "**Key Takeaways:**"
    if ocr_prefix:
        heading = "**Topic Reference & Supporting Answers:**"
    elif is_compare:
        heading = "**Key Differences & Trade-offs:**"
    elif is_how_why:
        heading = "**How It Works / Core Factors:**"

    if ocr_prefix:
        body_parts = [ocr_block]
        if summary_para:
            body_parts.append(f"**Direct Reference Overview:**\n{summary_para}")
        if supporting:
            bullets = "\n".join(f"- {s} [{c}]" for s, c, _ in supporting)
            body_parts.append(f"{heading}\n{bullets}")
        return f"{prefix}" + "\n\n".join(body_parts) + image_note

    if supporting:
        bullets = "\n".join(f"- {s} [{c}]" for s, c, _ in supporting)
        return f"{prefix}{summary_para}\n\n{heading}\n{bullets}" + image_note
    return f"{prefix}{summary_para}" + image_note
