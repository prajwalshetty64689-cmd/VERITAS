"""LangGraph workflow orchestrating all 7 VERITAS fact-verification agents."""

import time
from typing import Any, Dict, List, Optional, TypedDict

from agents.claim_extraction import run_claim_extraction
from agents.contradiction import run_contradiction_detection
from agents.credibility import run_credibility_evaluation
from agents.cross_reference import run_cross_reference
from agents.evidence_analysis import run_evidence_analysis
from agents.report_generation import run_report_generation
from agents.source_discovery import run_source_discovery
from services.llm_client import LLMClient
from services.search_client import SearchClient

try:
    from langgraph.graph import END, StateGraph

    LANGGRAPH_AVAILABLE = True
except ImportError:  # pragma: no cover
    LANGGRAPH_AVAILABLE = False
    END = "__end__"
    StateGraph = None


class VeritasState(TypedDict, total=False):
    raw_input: str
    deep_search: bool
    max_iterations: int
    iteration: int

    extracted_claim: str
    sub_claims: List[str]
    verification_scope: str
    search_queries: List[str]

    sources: List[Dict[str, Any]]
    evidence_items: List[Dict[str, Any]]
    contradictions: List[Dict[str, Any]]
    cross_reference: Dict[str, Any]
    is_sufficient: bool

    verdict: str
    confidence_score: float
    uncertainty_score: float
    report_json: Dict[str, Any]
    report_markdown: str

    traces: List[Dict[str, Any]]


def _append_trace(
    state: VeritasState,
    agent_name: str,
    summary: str,
    started_at: float,
    payload: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    traces = list(state.get("traces", []))
    traces.append(
        {
            "step_order": len(traces) + 1,
            "agent_name": agent_name,
            "iteration": state.get("iteration", 1),
            "status": "completed",
            "summary": summary,
            "payload_json": payload or {},
            "duration_ms": int((time.perf_counter() - started_at) * 1000),
        }
    )
    return traces


def build_veritas_graph(llm: Optional[LLMClient] = None, search: Optional[SearchClient] = None):
    """Construct and compile the LangGraph StateGraph for VERITAS."""
    llm_client = llm or LLMClient()
    search_client = search or SearchClient()

    def orchestrator_node(state: VeritasState) -> Dict[str, Any]:
        t0 = time.perf_counter()
        next_iter = state.get("iteration", 0) + 1
        refined = (state.get("cross_reference") or {}).get("refined_queries") or []
        queries = refined if next_iter > 1 and refined else state.get("search_queries", [])
        summary = (
            f"Iteration {next_iter}/{state.get('max_iterations', 2)}: "
            + ("Starting claim extraction & verification pipeline." if next_iter == 1 else f"Expanding search with {len(queries)} refined queries.")
        )
        updated = {**state, "iteration": next_iter, "search_queries": queries}
        return {
            "iteration": next_iter,
            "search_queries": queries,
            "traces": _append_trace(updated, "Orchestrator Agent", summary, t0, {"queries": queries}),
        }

    def claim_extraction_node(state: VeritasState) -> Dict[str, Any]:
        t0 = time.perf_counter()
        result = run_claim_extraction(state["raw_input"], llm_client)
        summary = f"Extracted core claim and {len(result['sub_claims'])} sub-claim(s)."
        return {
            "extracted_claim": result["extracted_claim"],
            "sub_claims": result["sub_claims"],
            "verification_scope": result["verification_scope"],
            "search_queries": result["search_queries"],
            "traces": _append_trace(
                state,
                "Claim Extraction Agent",
                summary,
                t0,
                {"sub_claims": result["sub_claims"], "queries": result["search_queries"]},
            ),
        }

    def source_discovery_node(state: VeritasState) -> Dict[str, Any]:
        t0 = time.perf_counter()
        result = run_source_discovery(
            queries=state.get("search_queries") or [state["raw_input"]],
            existing_sources=state.get("sources") or [],
            search_client=search_client,
            deep_search=state.get("deep_search", True),
        )
        summary = f"Discovered {result['new_sources_count']} new source(s) (total: {len(result['sources'])})."
        return {
            "sources": result["sources"],
            "traces": _append_trace(
                state,
                "Source Discovery Agent",
                summary,
                t0,
                {"new_sources": result["new_sources_count"], "total_sources": len(result["sources"])},
            ),
        }

    def evidence_analysis_node(state: VeritasState) -> Dict[str, Any]:
        t0 = time.perf_counter()
        evidence = run_evidence_analysis(
            extracted_claim=state.get("extracted_claim", state["raw_input"]),
            sub_claims=state.get("sub_claims") or [state["raw_input"]],
            sources=state.get("sources") or [],
            llm=llm_client,
        )
        summary = f"Analyzed {len(evidence)} evidence item(s) across sub-claims."
        return {
            "evidence_items": evidence,
            "traces": _append_trace(state, "Evidence Analysis Agent", summary, t0, {"evidence_count": len(evidence)}),
        }

    def contradiction_node(state: VeritasState) -> Dict[str, Any]:
        t0 = time.perf_counter()
        contradictions = run_contradiction_detection(
            extracted_claim=state.get("extracted_claim", state["raw_input"]),
            evidence_items=state.get("evidence_items") or [],
            llm=llm_client,
        )
        summary = f"Detected {len(contradictions)} contradiction(s) or contextual caveat(s)."
        return {
            "contradictions": contradictions,
            "traces": _append_trace(
                state, "Contradiction Agent", summary, t0, {"contradiction_count": len(contradictions)}
            ),
        }

    def credibility_node(state: VeritasState) -> Dict[str, Any]:
        t0 = time.perf_counter()
        scored_sources = run_credibility_evaluation(state.get("sources") or [], llm_client)
        tier1 = sum(1 for s in scored_sources if str(s.get("credibility_tier", "")).startswith("Tier 1"))
        summary = f"Evaluated credibility for {len(scored_sources)} source(s) ({tier1} Tier-1 authoritative)."
        return {
            "sources": scored_sources,
            "traces": _append_trace(state, "Source Credibility Agent", summary, t0, {"tier1_count": tier1}),
        }

    def cross_reference_node(state: VeritasState) -> Dict[str, Any]:
        t0 = time.perf_counter()
        xr = run_cross_reference(
            extracted_claim=state.get("extracted_claim", state["raw_input"]),
            sub_claims=state.get("sub_claims") or [state["raw_input"]],
            sources=state.get("sources") or [],
            evidence_items=state.get("evidence_items") or [],
            contradictions=state.get("contradictions") or [],
            iteration=state.get("iteration", 1),
            max_iterations=state.get("max_iterations", 2),
        )
        return {
            "cross_reference": xr,
            "is_sufficient": xr["is_sufficient"],
            "traces": _append_trace(state, "Cross-Reference Agent", xr["consensus_summary"], t0, xr),
        }

    def report_generation_node(state: VeritasState) -> Dict[str, Any]:
        t0 = time.perf_counter()
        report = run_report_generation(
            raw_input=state["raw_input"],
            extracted_claim=state.get("extracted_claim", state["raw_input"]),
            sub_claims=state.get("sub_claims") or [],
            sources=state.get("sources") or [],
            evidence_items=state.get("evidence_items") or [],
            contradictions=state.get("contradictions") or [],
            cross_ref=state.get("cross_reference") or {},
            llm=llm_client,
        )
        summary = (
            f"Generated final report: Verdict={report['verdict']} "
            f"(Confidence={report['confidence_score']}%, Uncertainty={report['uncertainty_score']}%)."
        )
        return {
            "verdict": report["verdict"],
            "confidence_score": report["confidence_score"],
            "uncertainty_score": report["uncertainty_score"],
            "report_json": report["report_json"],
            "report_markdown": report["report_markdown"],
            "traces": _append_trace(state, "Report Generation Agent", summary, t0, {"verdict": report["verdict"]}),
        }

    def route_after_orchestrator(state: VeritasState) -> str:
        return "claim_extraction" if state.get("iteration", 1) == 1 else "source_discovery"

    def route_after_cross_reference(state: VeritasState) -> str:
        if state.get("is_sufficient") or state.get("iteration", 1) >= state.get("max_iterations", 2):
            return "report_generation"
        return "orchestrator"

    if LANGGRAPH_AVAILABLE and StateGraph is not None:
        workflow = StateGraph(VeritasState)
        workflow.add_node("orchestrator", orchestrator_node)
        workflow.add_node("claim_extraction", claim_extraction_node)
        workflow.add_node("source_discovery", source_discovery_node)
        workflow.add_node("evidence_analysis", evidence_analysis_node)
        workflow.add_node("contradiction", contradiction_node)
        workflow.add_node("credibility", credibility_node)
        workflow.add_node("cross_reference", cross_reference_node)
        workflow.add_node("report_generation", report_generation_node)

        workflow.set_entry_point("orchestrator")
        workflow.add_conditional_edges(
            "orchestrator",
            route_after_orchestrator,
            {
                "claim_extraction": "claim_extraction",
                "source_discovery": "source_discovery",
            },
        )
        workflow.add_edge("claim_extraction", "source_discovery")
        workflow.add_edge("source_discovery", "evidence_analysis")
        workflow.add_edge("evidence_analysis", "contradiction")
        workflow.add_edge("contradiction", "credibility")
        workflow.add_edge("credibility", "cross_reference")
        workflow.add_conditional_edges(
            "cross_reference",
            route_after_cross_reference,
            {
                "orchestrator": "orchestrator",
                "report_generation": "report_generation",
            },
        )
        workflow.add_edge("report_generation", END)
        return workflow.compile()

    # Fallback executor if langgraph isn't installed in a minimal runtime
    class _FallbackRunner:
        def invoke(self, initial_state: VeritasState) -> VeritasState:
            state: VeritasState = dict(initial_state)
            while True:
                state.update(orchestrator_node(state))
                if route_after_orchestrator(state) == "claim_extraction":
                    state.update(claim_extraction_node(state))
                state.update(source_discovery_node(state))
                state.update(evidence_analysis_node(state))
                state.update(contradiction_node(state))
                state.update(credibility_node(state))
                state.update(cross_reference_node(state))
                if route_after_cross_reference(state) == "report_generation":
                    break
            state.update(report_generation_node(state))
            return state

    return _FallbackRunner()


def run_verification_pipeline(
    claim_text: str,
    max_iterations: int = 2,
    deep_search: bool = True,
    llm: Optional[LLMClient] = None,
    search: Optional[SearchClient] = None,
) -> VeritasState:
    """Execute the full VERITAS multi-agent verification workflow for a claim."""
    graph = build_veritas_graph(llm=llm, search=search)
    initial_state: VeritasState = {
        "raw_input": claim_text,
        "max_iterations": max_iterations,
        "deep_search": deep_search,
        "iteration": 0,
        "sources": [],
        "evidence_items": [],
        "contradictions": [],
        "traces": [],
    }
    return graph.invoke(initial_state)


def stream_verification_pipeline(
    claim_text: str,
    max_iterations: int = 2,
    deep_search: bool = True,
    llm: Optional[LLMClient] = None,
    search: Optional[SearchClient] = None,
):
    """Stream each LangGraph node execution update in real time, ending with final state."""
    graph = build_veritas_graph(llm=llm, search=search)
    initial_state: VeritasState = {
        "raw_input": claim_text,
        "max_iterations": max_iterations,
        "deep_search": deep_search,
        "iteration": 0,
        "sources": [],
        "evidence_items": [],
        "contradictions": [],
        "traces": [],
    }
    if hasattr(graph, "stream"):
        merged_state: VeritasState = dict(initial_state)
        for update in graph.stream(initial_state, stream_mode="updates"):
            if isinstance(update, dict):
                for node_name, node_delta in update.items():
                    if isinstance(node_delta, dict):
                        merged_state.update(node_delta)
                        traces = node_delta.get("traces") or []
                        latest_trace = traces[-1] if traces else None
                        yield {
                            "type": "node_update",
                            "node": node_name,
                            "trace": latest_trace,
                        }
        yield {"type": "complete", "state": merged_state}
    else:
        final_state = graph.invoke(initial_state)
        for tr in final_state.get("traces", []):
            yield {"type": "node_update", "node": tr["agent_name"], "trace": tr}
        yield {"type": "complete", "state": final_state}
