"""Multi-Agent AI Assistant & Research Council (Conversational Memory, Tools, Parallel Agents & Live SSE)."""

import ast
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import math
import operator
import re
import time
from typing import Any, Dict, Generator, List, Optional, Tuple

from agents.credibility import run_credibility_evaluation
from database.vector_store import cosine_similarity, generate_embedding, generate_embeddings_batch
from services.llm_client import LLMClient, inspect_image_metadata
from services.ml_nlp_engine import classify_query_intent_ml
from services.nlp_engine import synthesize_structured_answer
from services.ocr_engine import (
    extract_image_analysis_plan,
    extract_ocr_from_data_url,
    is_generic_image_prompt,
)
from services.search_client import SearchClient, SearchResult, build_focused_query, extract_core_terms
from services.video_engine import generate_video_asset, is_video_generation_request


_SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}
_SAFE_FUNCS = {
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log,
    "log10": math.log10,
    "abs": abs,
    "round": round,
}
_SAFE_CONSTS = {"pi": math.pi, "e": math.e}


def _eval_math_node(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_math_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name) and node.id in _SAFE_CONSTS:
        return _SAFE_CONSTS[node.id]
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_OPS:
        return _SAFE_OPS[type(node.op)](_eval_math_node(node.operand))
    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_OPS:
        return _SAFE_OPS[type(node.op)](_eval_math_node(node.left), _eval_math_node(node.right))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _SAFE_FUNCS:
        args = [_eval_math_node(a) for a in node.args]
        return float(_SAFE_FUNCS[node.func.id](*args))
    raise ValueError("Unsupported expression")


def _try_solve_math(query: str) -> Optional[str]:
    text = query.strip().lower()
    # Handle "15% of 200"
    pct_match = re.search(r"(\d+(?:\.\d+)?)\s*%\s*of\s*(\d+(?:\.\d+)?)", text)
    if pct_match:
        pct, base = float(pct_match.group(1)), float(pct_match.group(2))
        val = (pct / 100.0) * base
        formatted = int(val) if val.is_integer() else round(val, 6)
        return f"**Calculation:** `{pct}% of {base}` = **{formatted}**"

    cleaned = re.sub(r"\b(?:calculate|compute|evaluate|solve|what is|what's)\b", "", text).strip(" ?=.")
    cleaned = cleaned.replace("^", "**").replace("×", "*").replace("÷", "/")
    if not re.search(r"\d", cleaned) or not re.search(r"[+\-*/()%]|sqrt|sin|cos|tan|log", cleaned):
        return None
    if not re.fullmatch(r"[0-9a-zA-Z_+\-*/().%\s,]+", cleaned):
        return None
    try:
        tree = ast.parse(cleaned, mode="eval")
        val = _eval_math_node(tree)
        formatted = int(val) if float(val).is_integer() else round(val, 6)
        return f"**Calculation:** `{cleaned}` = **{formatted}**"
    except Exception:
        return None


def _extract_preferred_name(text: str) -> Optional[str]:
    patterns = [
        r"(?:address|call|refer to)\s+me\s+(?:as\s+)?(?:a\s+|an\s+)?([A-Za-z][A-Za-z0-9_'\-]{1,30})",
        r"(?:my name is|i am|i'm)\s+([A-Za-z][A-Za-z0-9_'\-]{1,30})",
    ]
    for pat in patterns:
        m = re.search(pat, text.strip(), flags=re.I)
        if m:
            candidate = m.group(1).strip(" .,!?\"'")
            if candidate.lower() not in {"a", "an", "the", "looking", "trying", "asking", "here", "ready", "fine", "good"}:
                return candidate[0].upper() + candidate[1:]
    return None


def _find_name_in_history(query: str, history: Optional[List[Dict[str, str]]]) -> Optional[str]:
    current = _extract_preferred_name(query)
    if current:
        return current
    for msg in reversed(history or []):
        if msg.get("role") == "user":
            found = _extract_preferred_name(msg.get("content", ""))
            if found:
                return found
    return None


def _classify_conversational_or_tool(
    query: str,
    history: Optional[List[Dict[str, str]]],
    has_image: bool,
) -> Tuple[str, Optional[str]]:
    """Detect non-search intents (identity/memory, greetings, math, datetime) before touching web search."""
    q = query.strip()
    ql = q.lower().strip(" ?!.")
    preferred_name = _find_name_in_history(q, history)
    name_prefix = f"{preferred_name}, " if preferred_name else ""

    # 1. User sets their preferred name
    new_name = _extract_preferred_name(q)
    if new_name and len(ql.split()) <= 10:
        return (
            "identity_memory",
            f"Of course, **{new_name}**! I'll address you as **{new_name}** from now on. What would you like to work on or explore today?",
        )

    # 2. User asks what their name is
    if re.search(r"\b(what is my name|what's my name|who am i|do you remember my name)\b", ql):
        if preferred_name:
            return ("identity_memory", f"You asked me to address you as **{preferred_name}**.")
        return (
            "identity_memory",
            "You haven't shared your name in this conversation yet. Tell me what you'd like me to call you (e.g., *\"Call me Prajwal\"*), and I'll remember it!",
        )

    # 3. Greetings & conversational small-talk
    if ql in {
        "hi", "hello", "hey", "hii", "helo", "good morning", "good afternoon", "good evening",
        "how are you", "how are u", "whats up", "what's up", "sup", "yo",
        "thanks", "thank you", "thx", "ok", "okay", "cool", "nice", "bye", "goodbye",
    }:
        if ql in {"thanks", "thank you", "thx"}:
            return ("chitchat", f"You're welcome{', ' + preferred_name if preferred_name else ''}! Let me know if you'd like to research, verify, or analyze anything else.")
        if ql in {"bye", "goodbye"}:
            return ("chitchat", f"Goodbye{', ' + preferred_name if preferred_name else ''}! Come back anytime.")
        if "how are" in ql:
            return ("chitchat", f"Doing great{', ' + preferred_name if preferred_name else ''}! All VERITAS agents are online and ready. What would you like to ask, verify, or build?")
        return (
            "chitchat",
            f"Hello {name_prefix}I'm **VERITAS**, your multi-agent AI assistant. You can ask me anything, attach images, use voice input, calculate math, or verify factual claims!",
        )

    # 4. Assistant capabilities question
    if re.search(r"\b(who are you|what are you|what can you do|help me)\b", ql) and len(ql.split()) <= 7:
        return (
            "assistant_info",
            f"Hello {name_prefix}I am **VERITAS** — a multi-agent AI assistant and fact-verification system.\n\n"
            "- **Conversational AI & Memory:** Remembers context and preferences across your thread.\n"
            "- **Live Multi-Source Search:** Searches Wikipedia, OpenAlex, arXiv, and the web in parallel.\n"
            "- **4-Agent Council + Referee:** Multiple agents answer simultaneously and score the best response.\n"
            "- **Image & Voice:** Attach/paste images or use Voice Input & Read-Aloud.\n"
            "- **Full OpenAI/Gemini Mode:** Connect a free Gemini or Groq API key (or local Ollama) under **System & APIs** for unrestricted code generation, writing, and complex reasoning.",
        )

    # 5. Live date & time
    if re.search(r"\b(what time is it|current time|what is the date|today'?s date|what day is it)\b", ql):
        now = datetime.now()
        return (
            "datetime_tool",
            f"{name_prefix}The current local date and time is **{now.strftime('%A, %B %d, %Y at %I:%M %p')}**.",
        )

    # 6. Exact math / arithmetic
    if not has_image:
        math_ans = _try_solve_math(q)
        if math_ans:
            return ("math_tool", f"{name_prefix}{math_ans}" if preferred_name else math_ans)

    return ("research_or_llm", None)


def _split_sentences(text: str) -> List[str]:
    cleaned = re.sub(r"\s+", " ", (text or "")).strip()
    if not cleaned:
        return []
    parts = re.split(r"(?<=[.!?])\s+", cleaned)
    return [p.strip() for p in parts if len(p.strip()) >= 24]


def _humanize_sentence(sent: str) -> str:
    m = re.match(r"^Current incumbent of ([^:]+):\s*(.+?)\.?$", sent, flags=re.I)
    if m:
        role, person = m.group(1).strip(), m.group(2).strip(" .'")
        return f"{person} is the current {role}."
    m2 = re.match(r"^(Capital|Founder|Founders|CEO|President|Prime Minister|Leader) of ([^:]+):\s*(.+?)\.?$", sent, flags=re.I)
    if m2:
        field, subject, val = m2.group(1).strip(), m2.group(2).strip(), m2.group(3).strip(" .'")
        return f"The {field.lower()} of {subject} is {val}."
    return sent


def _needs_web_search(query: str) -> bool:
    """For open-ended creative/coding tasks when a neural LLM is enabled, skip web search unless factual."""
    ql = query.lower()
    creative_or_code = (
        "write a ", "write me ", "generate code", "python script", "react component",
        "debug ", "fix this code", "poem", "story", "essay", "email", "summarize this",
        "translate ", "rewrite ", "brainstorm ",
    )
    if any(k in ql for k in creative_or_code):
        return False
    return True


def _classify_intent(query: str, has_image: bool) -> Dict[str, Any]:
    if not _needs_web_search(query) and not (has_image and len(query.split()) <= 6):
        return {"intent": "generative_task", "confidence": 0.96, "model": "task-router"}
    return classify_query_intent_ml(query, has_image=has_image)


def _rank_sentences(
    query: str,
    sources: List[Dict[str, Any]],
    preferred_types: Optional[set] = None,
    limit: int = 5,
) -> List[Tuple[str, int, float]]:
    q_vec = generate_embedding(query)
    core_terms = extract_core_terms(query)
    candidates: List[Tuple[str, int, float]] = []

    for idx, src in enumerate(sources, start=1):
        src_type = src.get("source_type", "news")
        if preferred_types and src_type not in preferred_types:
            continue

        match_score = src.get("query_match_score", 0.3)
        cred_bonus = src.get("credibility_score", 0.5) * 0.12
        type_bonus = 0.14 if src_type in {"encyclopedia", "official", "news"} else -0.04
        rank_bonus = max(0.0, (4 - idx) * 0.06)

        sentences = _split_sentences(src.get("snippet", ""))
        for s_pos, raw_sent in enumerate(sentences):
            sent = _humanize_sentence(raw_sent)
            s_vec = generate_embedding(sent)
            sim = max(0.0, cosine_similarity(q_vec, s_vec))
            sent_l = sent.lower()
            term_hits = sum(1 for term in core_terms if term in sent_l) / max(1, len(core_terms))
            lead_bonus = 0.08 if s_pos == 0 else 0.0
            meta_penalty = (
                -0.28
                if any(
                    phrase in sent_l
                    for phrase in (
                        "i examine",
                        "we examine",
                        "this paper",
                        "in this study",
                        "in this article",
                        "this is a list of",
                        "below is a detailed list",
                    )
                )
                else 0.0
            )
            score = (
                term_hits * 0.42
                + sim * 0.28
                + match_score * 0.25
                + cred_bonus
                + type_bonus
                + rank_bonus
                + lead_bonus
                + meta_penalty
            )
            candidates.append((sent, idx, score))

    candidates.sort(key=lambda item: item[2], reverse=True)
    selected: List[Tuple[str, int, float]] = []
    seen_prefixes = set()
    for sent, cite_idx, score in candidates:
        prefix = sent[:44].lower()
        if prefix in seen_prefixes:
            continue
        seen_prefixes.add(prefix)
        selected.append((sent, cite_idx, score))
        if len(selected) >= limit:
            break
    return selected


def _format_source_context(sources: List[Dict[str, Any]]) -> str:
    lines = []
    for idx, src in enumerate(sources, start=1):
        lines.append(
            f"[{idx}] {src['title']} ({src['domain']}, {src['source_type']}, "
            f"match={src.get('query_match_score', 0.5):.2f}, cred={src.get('credibility_score', 0.6):.2f}): "
            f"{src['snippet'][:550]}"
        )
    return "\n".join(lines)


def _run_single_agent(
    agent_id: str,
    agent_name: str,
    specialty: str,
    system_prompt: str,
    query: str,
    history_brief: str,
    preferred_name: Optional[str],
    sources: List[Dict[str, Any]],
    preferred_types: set,
    image_meta: Optional[Dict[str, Any]],
    image_data_url: Optional[str],
    llm: LLMClient,
    ocr_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    answer_text: Optional[str] = None
    name_instruction = f"Address the user as '{preferred_name}' when natural.\n" if preferred_name else ""
    ocr_text_block = ""
    if ocr_context and ocr_context.get("text"):
        ocr_text_block = f"Extracted text from attached image (OCR):\n{ocr_context['text'][:2600]}\n\n"

    if llm.is_generative_enabled:
        source_ctx = _format_source_context(sources[:8]) if sources else "No external web sources needed."
        user_prompt = (
            f"{name_instruction}"
            f"{history_brief}"
            f"User message: {query}\n\n"
            f"{ocr_text_block}"
            f"Retrieved context:\n{source_ctx}\n\n"
            "Answer naturally, thoroughly, and helpfully like an advanced AI assistant. "
            "If using retrieved sources, cite them inline as [1], [2]."
        )
        answer_text = llm.generate_text(
            system_prompt,
            user_prompt,
            temperature=0.35,
            image_data_url=image_data_url,
        )

    if not answer_text:
        image_note = ""
        if image_meta:
            dims = (
                f"{image_meta['width']}x{image_meta['height']}px"
                if image_meta.get("width") and image_meta.get("height")
                else "dimensions unknown"
            )
            ocr_badge = (
                f" • Local OCR read {len(ocr_context.get('lines') or [])} line(s)"
                if ocr_context and ocr_context.get("text")
                else " • Local OCR found no readable text"
            )
            image_note = (
                f"\n\n**Attached Visual Context:** `{image_meta['name']}` "
                f"({image_meta['mime']}, {dims}, {image_meta['size_kb']} KB{ocr_badge})."
            )

        if not _needs_web_search(query) and not sources and not ocr_context:
            answer_text = (
                f"{preferred_name + ', ' if preferred_name else ''}this open-ended generative/coding request "
                "requires a live LLM engine. Open **System & APIs** in the left menu and add a free "
                "**Google Gemini** (`aistudio.google.com`) or **Groq** (`console.groq.com`) key (or run `setup-local-llm.ps1` for offline Ollama) "
                "to enable full ChatGPT-style generation across all 4 agents!" + image_note
            )
        else:
            answer_text = synthesize_structured_answer(
                query=query,
                agent_id=agent_id,
                sources=sources,
                preferred_name=preferred_name,
                image_note=image_note,
                ocr_context=ocr_context,
            )

    duration_ms = int((time.perf_counter() - t0) * 1000)
    citations_used = sorted({int(m) for m in re.findall(r"\[(\d+)\]", answer_text) if 1 <= int(m) <= len(sources)})

    return {
        "agent_id": agent_id,
        "agent_name": agent_name,
        "specialty": specialty,
        "answer": answer_text.strip(),
        "citations_used": citations_used,
        "duration_ms": duration_ms,
    }


def _score_and_select_best(
    query: str,
    candidates: List[Dict[str, Any]],
    sources: List[Dict[str, Any]],
    llm: LLMClient,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    q_vec = generate_embedding(query)
    core_terms = extract_core_terms(query)
    scored: List[Dict[str, Any]] = []

    for cand in candidates:
        ans = cand["answer"]
        ans_l = ans.lower()
        ans_vec = generate_embedding(ans)
        relevance = max(0.0, cosine_similarity(q_vec, ans_vec))
        term_coverage = sum(1 for t in core_terms if t in ans_l) / max(1, len(core_terms))

        cite_count = len(cand["citations_used"])
        cited_cred = (
            sum(sources[idx - 1].get("credibility_score", 0.6) for idx in cand["citations_used"]) / cite_count
            if cite_count > 0
            else 0.65
        )
        cited_match = (
            sum(sources[idx - 1].get("query_match_score", 0.4) for idx in cand["citations_used"]) / cite_count
            if cite_count > 0
            else 0.60
        )
        direct_bonus = 0.06 if cand["agent_id"] == "synthesizer_agent" else 0.0

        total_score = round(
            min(
                98.5,
                max(
                    45.0,
                    (
                        0.30 * term_coverage
                        + 0.25 * cited_match
                        + 0.20 * cited_cred
                        + 0.15 * relevance
                        + 0.10 * min(1.0, cite_count / 3.0 if sources else 1.0)
                        + direct_bonus
                    )
                    * 100.0,
                ),
            ),
            1,
        )
        scored.append(
            {
                **cand,
                "score": total_score,
                "relevance_metric": round(max(relevance, term_coverage) * 100, 1),
                "grounding_metric": round(((cited_cred + cited_match) * 0.5) * 100, 1),
            }
        )

    scored.sort(key=lambda item: item["score"], reverse=True)
    winner = scored[0]
    best_answer = winner["answer"]
    rationale = (
        f"Selected {winner['agent_name']} ({winner['score']}/100) for {winner['relevance_metric']}% "
        f"query alignment and {winner['grounding_metric']}% grounding."
    )

    score_gap = (scored[0]["score"] - scored[1]["score"]) if len(scored) >= 2 else 99.0
    if llm.is_generative_enabled and len(scored) >= 2 and score_gap < 2.5:
        judge_resp = llm.generate_json(
            "You are the Referee Agent. Pick the single best, clearest, most accurate answer among the candidates. "
            "Return JSON: {'winner_agent_id': str, 'rationale': str}.",
            f"Query: {query}\n\n"
            + "\n\n".join(f"ID={c['agent_id']} ({c['agent_name']}): {c['answer'][:600]}" for c in scored),
        )
        if judge_resp and judge_resp.get("winner_agent_id"):
            matched = next((c for c in scored if c["agent_id"] == judge_resp["winner_agent_id"]), None)
            if matched:
                winner = matched
                best_answer = winner["answer"]
            if judge_resp.get("rationale"):
                rationale = str(judge_resp["rationale"]).strip()

    return scored, {
        "winner_agent_id": winner["agent_id"],
        "winner_agent_name": winner["agent_name"],
        "winner_score": winner["score"],
        "best_answer": best_answer,
        "selection_rationale": rationale,
    }


def stream_parallel_multi_agent_search(
    query: str,
    history: Optional[List[Dict[str, str]]] = None,
    deep_search: bool = True,
    image_data_url: Optional[str] = None,
    image_name: Optional[str] = None,
    llm: Optional[LLMClient] = None,
    search: Optional[SearchClient] = None,
) -> Generator[Dict[str, Any], None, None]:
    """Stream real-time agentic planning, conversational/tool handling, parallel agents, and Referee selection."""
    t_start = time.perf_counter()
    llm_client = llm or LLMClient()
    search_client = search or SearchClient(timeout=4.0)

    preferred_name = _find_name_in_history(query, history)
    image_meta = inspect_image_metadata(image_data_url, image_name) if image_data_url else None
    ocr_context: Optional[Dict[str, Any]] = None
    if image_data_url:
        ocr_res = extract_ocr_from_data_url(image_data_url)
        if ocr_res.get("text"):
            ocr_plan = extract_image_analysis_plan(ocr_res["lines"], query)
            ocr_context = {**ocr_res, **ocr_plan}

    effective_query = query.strip()
    if not effective_query and image_name:
        effective_query = re.sub(r"\.[a-zA-Z0-9]+$", "", image_name).replace("_", " ").replace("-", " ")

    # Fast conversational/memory/math/datetime routing BEFORE web search
    conv_intent, direct_reply = _classify_conversational_or_tool(effective_query, history, bool(image_data_url))

    # If user attached a non-text image (e.g. photo with 0 OCR words) without a generic text query & without Vision LLM:
    if (
        image_data_url
        and not ocr_context
        and is_generic_image_prompt(effective_query)
        and not llm_client.is_generative_enabled
    ):
        dims = (
            f"{image_meta['width']}x{image_meta['height']}px"
            if image_meta and image_meta.get("width") and image_meta.get("height")
            else "dimensions unknown"
        )
        direct_reply = (
            f"{preferred_name + ', ' if preferred_name else ''}I inspected **`{image_meta['name']}`** "
            f"({image_meta['mime']}, {dims}, {image_meta['size_kb']} KB), and local OCR detected no readable text in this image.\n\n"
            "- If the image contains a scene, object, or diagram without text, add a Vision-capable provider under **System & APIs** "
            "(free **Google Gemini** at `aistudio.google.com` or local **Ollama** `llama3.2-vision` / `llava`).\n"
            "- Or type a brief question describing what you'd like VERITAS to research about the picture!"
        )
        conv_intent = "visual_inspection"

    if direct_reply is not None and (not llm_client.is_generative_enabled or conv_intent == "visual_inspection"):
        yield {
            "type": "plan",
            "agent": "Orchestrator Agent",
            "intent": conv_intent,
            "focused_query": effective_query,
            "provider_mode": llm_client.provider,
            "message": f"Handled via built-in '{conv_intent}' agent (skipped unnecessary web search).",
        }
        cand = {
            "agent_id": "conversational_agent",
            "agent_name": "Conversational & Memory Agent",
            "specialty": "Dialogue context, user memory & tool execution",
            "answer": direct_reply,
            "citations_used": [],
            "duration_ms": 2,
            "score": 96.0,
            "relevance_metric": 98.0,
            "grounding_metric": 95.0,
        }
        yield {"type": "agents_started", "agents": [{"agent_id": cand["agent_id"], "agent_name": cand["agent_name"], "specialty": cand["specialty"]}]}
        yield {"type": "agent_done", "candidate": cand}
        yield {
            "type": "referee_done",
            "winner_agent_id": cand["agent_id"],
            "winner_agent_name": cand["agent_name"],
            "winner_score": 96.0,
            "selection_rationale": f"Routed directly to {cand['agent_name']} for '{conv_intent}' intent.",
            "agent_responses": [cand],
        }
        for i in range(0, len(direct_reply.split(" ")), 6):
            words = direct_reply.split(" ")
            piece = " ".join(words[i : i + 6]) + (" " if i + 6 < len(words) else "")
            yield {"type": "answer_chunk", "delta": piece}
        yield {
            "type": "complete",
            "result": {
                "query": query,
                "effective_search_query": effective_query,
                "intent": conv_intent,
                "provider_mode": llm_client.provider,
                "search_mode": "direct_tool",
                "total_duration_ms": int((time.perf_counter() - t_start) * 1000),
                "winner_agent_id": cand["agent_id"],
                "winner_agent_name": cand["agent_name"],
                "winner_score": 96.0,
                "best_answer": direct_reply,
                "selection_rationale": f"Routed directly to {cand['agent_name']} for '{conv_intent}' intent.",
                "agent_responses": [cand],
                "sources": [],
                "visual_results": [],
            },
        }
        return

    history_brief = ""
    if history:
        recent = history[-6:]
        formatted_hist = "\n".join(f"{m['role'].upper()}: {m['content'][:260]}" for m in recent)
        history_brief = f"Conversation history:\n{formatted_hist}\n\n"
        # NEVER bleed previous unrelated topic (e.g. earlier EV chat) into a newly attached image prompt!
        if (
            not image_data_url
            and not is_generic_image_prompt(effective_query)
            and len(effective_query.split()) <= 4
            and conv_intent == "research_or_llm"
        ):
            last_user = next((m["content"] for m in reversed(recent) if m["role"] == "user"), "")
            if last_user and not is_generic_image_prompt(last_user):
                effective_query = f"{last_user} {effective_query}"

    if ocr_context and is_generic_image_prompt(effective_query):
        effective_query = ocr_context.get("combined_topic") or ocr_context.get("title_hint") or effective_query

    # Video Generation Pipeline (Gemini-directed storyboard + live visuals + H.264 MP4)
    if is_video_generation_request(effective_query):
        yield {
            "type": "plan",
            "agent": "Video Director Agent",
            "intent": "video_generation",
            "focused_query": build_focused_query(effective_query),
            "provider_mode": llm_client.provider,
            "message": f"Routing to Gemini AI Video Studio. Gathering visuals and scripting scenes for '{effective_query[:60]}'...",
        }
        t_search = time.perf_counter()
        raw_hits = search_client.search(effective_query, max_results=5)
        search_ms = int((time.perf_counter() - t_search) * 1000)
        hit_embeddings = generate_embeddings_batch([f"{hit.title}. {hit.snippet}" for hit in raw_hits])
        scored_sources = run_credibility_evaluation(
            [
                {
                    "url": hit.url,
                    "title": hit.title,
                    "domain": hit.domain,
                    "source_type": hit.source_type,
                    "snippet": hit.snippet,
                    "published_date": hit.published_date,
                    "image_url": hit.image_url,
                    "query_match_score": hit.query_match_score,
                    "embedding": hit_embeddings[idx] if idx < len(hit_embeddings) else [],
                }
                for idx, hit in enumerate(raw_hits)
            ],
            llm_client,
            use_llm=False,
        )
        yield {
            "type": "tool_result",
            "agent": "Visual Asset & Video Renderer",
            "tool": search_client.provider,
            "source_count": len(scored_sources),
            "visual_count": 1,
            "duration_ms": search_ms,
            "top_domains": list(dict.fromkeys(s["domain"] for s in scored_sources[:4])),
            "message": f"Collected {len(scored_sources)} grounding source(s). Rendering 720p H.264 MP4 video...",
        }
        yield {
            "type": "agents_started",
            "agents": [
                {
                    "agent_id": "video_director_agent",
                    "agent_name": "Gemini AI Video Director",
                    "specialty": "4-Scene Storyboard, Voiceover & H.264 MP4 Synthesis",
                }
            ],
        }
        t_vid = time.perf_counter()
        video_asset = generate_video_asset(
            query=effective_query,
            sources=scored_sources,
            llm=llm_client,
            image_data_url=image_data_url,
            ocr_context=ocr_context,
        )
        vid_ms = int((time.perf_counter() - t_vid) * 1000)
        scene_lines = "\n".join(
            f"- **{sc['heading']}**: {sc['caption']}" for sc in video_asset.get("scenes", [])
        )
        answer_text = (
            f"{preferred_name + ', ' if preferred_name else ''}generated a **{video_asset['duration_sec']}-second HD ({video_asset['resolution']}) MP4 video**: "
            f"**{video_asset['title']}**\n\n"
            f"**Storyboard & Visual Scenes:**\n{scene_lines}\n\n"
            f"**Voiceover Narration Script:** {video_asset['narration_script']}\n\n"
            f"*Engine: {video_asset['engine']} (rendered in {vid_ms / 1000:.1f}s). Click **Narrate Video** on the player below to hear synchronized speech or **Download MP4** to save.*"
        )
        cand = {
            "agent_id": "video_director_agent",
            "agent_name": "Gemini AI Video Director",
            "specialty": "4-Scene Storyboard, Voiceover & H.264 MP4 Synthesis",
            "answer": answer_text,
            "citations_used": [1] if scored_sources else [],
            "duration_ms": vid_ms,
            "score": 97.5,
            "relevance_metric": 98.0,
            "grounding_metric": 96.0,
        }
        yield {"type": "agent_done", "candidate": cand}
        yield {
            "type": "referee_done",
            "winner_agent_id": cand["agent_id"],
            "winner_agent_name": cand["agent_name"],
            "winner_score": 97.5,
            "selection_rationale": f"Generated 720p MP4 video ({video_asset['duration_sec']}s) via {video_asset['engine']}.",
            "agent_responses": [cand],
        }
        words = answer_text.split(" ")
        for i in range(0, len(words), 6):
            piece = " ".join(words[i : i + 6]) + (" " if i + 6 < len(words) else "")
            yield {"type": "answer_chunk", "delta": piece}

        img_extras = [
            {"url": s["image_url"], "title": s["title"], "source_url": s["url"], "media_type": "image"}
            for s in scored_sources
            if s.get("image_url")
        ][:3]
        public_sources = [{k: v for k, v in s.items() if k != "embedding"} for s in scored_sources]
        yield {
            "type": "complete",
            "result": {
                "query": query,
                "effective_search_query": effective_query,
                "intent": "video_generation",
                "provider_mode": llm_client.provider,
                "search_mode": search_client.provider,
                "total_duration_ms": int((time.perf_counter() - t_start) * 1000),
                "winner_agent_id": cand["agent_id"],
                "winner_agent_name": cand["agent_name"],
                "winner_score": 97.5,
                "best_answer": answer_text,
                "selection_rationale": f"Generated 720p MP4 video ({video_asset['duration_sec']}s) via {video_asset['engine']}.",
                "agent_responses": [cand],
                "sources": public_sources,
                "visual_results": [video_asset, *img_extras],
            },
        }
        return

    ml_intent_info = _classify_intent(effective_query, bool(image_data_url))
    intent = ml_intent_info["intent"]
    should_search = (conv_intent == "research_or_llm") and (_needs_web_search(effective_query) or not llm_client.is_generative_enabled)
    focused_terms = build_focused_query(effective_query)

    yield {
        "type": "plan",
        "agent": "Orchestrator Agent",
        "intent": intent if conv_intent == "research_or_llm" else conv_intent,
        "ml_intent_confidence": ml_intent_info["confidence"],
        "ml_model": ml_intent_info["model"],
        "focused_query": focused_terms,
        "provider_mode": llm_client.provider,
        "message": (
            f"OCR extracted {len(ocr_context['lines'])} line(s) from image. Searching '{focused_terms}'."
            if ocr_context and should_search
            else (
                f"ML Classifier ({ml_intent_info['model']}, {ml_intent_info['confidence']:.0%}) -> '{intent}'. Dispatching retrieval for '{focused_terms}'."
                if should_search
                else f"ML Classifier -> '{intent if conv_intent == 'research_or_llm' else conv_intent}'. Dispatching 4 generative agents directly."
            )
        ),
    }

    scored_sources: List[Dict[str, Any]] = []
    visual_results: List[Dict[str, Any]] = []

    if should_search:
        t_search = time.perf_counter()
        raw_hits: List[SearchResult] = []
        if ocr_context and ocr_context.get("search_queries"):
            ocr_queries = ocr_context["search_queries"][:3]
            with ThreadPoolExecutor(max_workers=len(ocr_queries)) as s_pool:
                futs = [s_pool.submit(search_client.search, q_item, 4) for q_item in ocr_queries]
                seen_urls = set()
                for fut in futs:
                    try:
                        for hit in fut.result():
                            u_key = hit.url.strip().lower()
                            if u_key not in seen_urls:
                                seen_urls.add(u_key)
                                raw_hits.append(hit)
                    except Exception:
                        pass
            raw_hits = raw_hits[:10]
        else:
            raw_hits = search_client.search(effective_query, max_results=10 if deep_search else 6)
        search_ms = int((time.perf_counter() - t_search) * 1000)

        hit_embeddings = generate_embeddings_batch([f"{hit.title}. {hit.snippet}" for hit in raw_hits])
        sources_dicts = [
            {
                "url": hit.url,
                "title": hit.title,
                "domain": hit.domain,
                "source_type": hit.source_type,
                "snippet": hit.snippet,
                "published_date": hit.published_date,
                "image_url": hit.image_url,
                "query_match_score": hit.query_match_score,
                "embedding": hit_embeddings[idx] if idx < len(hit_embeddings) else [],
            }
            for idx, hit in enumerate(raw_hits)
        ]
        scored_sources = run_credibility_evaluation(sources_dicts, llm_client, use_llm=False)

        q_vec = generate_embedding(effective_query)
        scored_sources.sort(
            key=lambda s: (
                s.get("query_match_score", 0.0) * 0.55
                + max(0.0, cosine_similarity(q_vec, s.get("embedding"))) * 0.25
                + s.get("credibility_score", 0.5) * 0.20
            ),
            reverse=True,
        )

        visual_results = [
            {"url": s["image_url"], "title": s["title"], "source_url": s["url"]}
            for s in scored_sources
            if s.get("image_url")
        ][:4]

        yield {
            "type": "tool_result",
            "agent": "Source Discovery & Credibility Agents",
            "tool": search_client.provider,
            "source_count": len(scored_sources),
            "visual_count": len(visual_results),
            "duration_ms": search_ms,
            "top_domains": list(dict.fromkeys(s["domain"] for s in scored_sources[:5])),
            "message": f"Retrieved & scored {len(scored_sources)} source(s) across {', '.join(dict.fromkeys(s['domain'] for s in scored_sources[:3])) or 'fallback corpus'}.",
        }

    agent_specs = [
        (
            "synthesizer_agent",
            "Executive Synthesizer Agent",
            "Direct answer + clear structured response",
            "You are the Executive Synthesizer Agent. Give a direct, natural, accurate response first followed by clear supporting points.",
            {"encyclopedia", "official", "news", "research"},
        ),
        (
            "knowledge_agent",
            "Web & Concept Agent",
            "Comprehensive explanation & reasoning",
            "You are the Web & Concept Agent. Explain clearly and conversationally like ChatGPT, grounding factual claims in citations when sources exist.",
            {"encyclopedia", "news", "official"},
        ),
        (
            "scholar_agent",
            "Technical & Research Agent",
            "Deep analysis, code & scholarly rigor",
            "You are the Technical & Research Agent. Provide deep technical, coding, or scholarly analysis with precision.",
            {"research", "official"},
        ),
        (
            "analyst_agent",
            "Critical Reviewer Agent",
            "Verification, edge cases & reliability checks",
            "You are the Critical Reviewer Agent. Check assumptions, surface nuances or edge cases, and validate accuracy.",
            {"official", "encyclopedia", "research", "news"},
        ),
    ]

    yield {
        "type": "agents_started",
        "agents": [
            {"agent_id": aid, "agent_name": aname, "specialty": spec}
            for aid, aname, spec, _, _ in agent_specs
        ],
    }

    candidates: List[Dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        future_map = {
            pool.submit(
                _run_single_agent,
                aid,
                aname,
                spec,
                sys_prompt,
                effective_query,
                history_brief,
                preferred_name,
                scored_sources,
                pref_types,
                image_meta,
                image_data_url,
                llm_client,
                ocr_context,
            ): aid
            for aid, aname, spec, sys_prompt, pref_types in agent_specs
        }
        for future in as_completed(future_map):
            cand = future.result()
            candidates.append(cand)
            yield {"type": "agent_done", "candidate": cand}

    ranked_candidates, referee = _score_and_select_best(effective_query, candidates, scored_sources, llm_client)
    yield {
        "type": "referee_done",
        "winner_agent_id": referee["winner_agent_id"],
        "winner_agent_name": referee["winner_agent_name"],
        "winner_score": referee["winner_score"],
        "selection_rationale": referee["selection_rationale"],
        "agent_responses": ranked_candidates,
    }

    words = referee["best_answer"].split(" ")
    chunk_size = 5
    for i in range(0, len(words), chunk_size):
        piece = " ".join(words[i : i + chunk_size])
        if i + chunk_size < len(words):
            piece += " "
        yield {"type": "answer_chunk", "delta": piece}

    total_ms = int((time.perf_counter() - t_start) * 1000)
    public_sources = [{k: v for k, v in s.items() if k != "embedding"} for s in scored_sources]

    yield {
        "type": "complete",
        "result": {
            "query": query,
            "effective_search_query": effective_query,
            "intent": intent,
            "provider_mode": llm_client.provider,
            "search_mode": search_client.provider if should_search else "direct_llm",
            "total_duration_ms": total_ms,
            "winner_agent_id": referee["winner_agent_id"],
            "winner_agent_name": referee["winner_agent_name"],
            "winner_score": referee["winner_score"],
            "best_answer": referee["best_answer"],
            "selection_rationale": referee["selection_rationale"],
            "agent_responses": ranked_candidates,
            "sources": public_sources,
            "visual_results": visual_results,
        },
    }


def run_parallel_multi_agent_search(
    query: str,
    history: Optional[List[Dict[str, str]]] = None,
    deep_search: bool = True,
    image_data_url: Optional[str] = None,
    image_name: Optional[str] = None,
    llm: Optional[LLMClient] = None,
    search: Optional[SearchClient] = None,
) -> Dict[str, Any]:
    """Non-streaming wrapper executing the full multi-agent council."""
    final_result: Dict[str, Any] = {}
    for event in stream_parallel_multi_agent_search(
        query=query,
        history=history,
        deep_search=deep_search,
        image_data_url=image_data_url,
        image_name=image_name,
        llm=llm,
        search=search,
    ):
        if event.get("type") == "complete":
            final_result = event["result"]
    return final_result
