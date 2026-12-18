"""End-to-end API and multi-agent pipeline tests for VERITAS."""

import os
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Use isolated test SQLite DB and offline heuristic/corpus mode for deterministic tests
os.environ["DATABASE_URL"] = f"sqlite:///{BACKEND_DIR / 'test_veritas.db'}"
os.environ["LLM_PROVIDER"] = "heuristic"
os.environ["SEARCH_PROVIDER"] = "web_free"

from fastapi.testclient import TestClient  # noqa: E402
import pytest  # noqa: E402

from database.session import Base, engine, init_db  # noqa: E402
from main import app  # noqa: E402


@pytest.fixture(autouse=True)
def clean_database():
    Base.metadata.drop_all(bind=engine)
    init_db()
    yield
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
    db_file = BACKEND_DIR / "test_veritas.db"
    if db_file.exists():
        db_file.unlink()


def test_health_endpoint():
    with TestClient(app) as client:
        resp = client.get("/api/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert body["llm_provider"] in {"heuristic", "free-multi-agent"}


def test_auth_verify_feedback_export_and_workspace_isolation(monkeypatch):
    # Prevent live network calls during unit test so offline curated corpus is exercised deterministically
    from services.search_client import SearchClient

    monkeypatch.setattr(SearchClient, "_search_openalex", lambda self, q, max_results=3: [])
    monkeypatch.setattr(SearchClient, "_search_wikipedia", lambda self, q, max_results=3: [])
    monkeypatch.setattr(SearchClient, "_resolve_wiki_query", lambda self, q: (None, []))
    monkeypatch.setattr(SearchClient, "_fetch_wikipedia_details", lambda self, titles, q: [])
    monkeypatch.setattr(SearchClient, "_search_duckduckgo_lite", lambda self, q, max_results=5: [])
    monkeypatch.setattr(SearchClient, "_search_arxiv", lambda self, q, max_results=2: [])

    with TestClient(app) as client:
        # 1. Register analyst in Workspace A
        reg = client.post(
            "/api/auth/register",
            json={
                "email": "alice@veritas.ai",
                "password": "securepassword123",
                "full_name": "Alice Analyst",
                "workspace_name": "Climate Lab",
            },
        )
        assert reg.status_code == 201
        token_a = reg.json()["access_token"]
        headers_a = {"Authorization": f"Bearer {token_a}"}

        # 2. Verify sample EV claim
        verify = client.post(
            "/api/claims/verify",
            headers=headers_a,
            json={
                "claim": "Is electric vehicle technology better for the environment?",
                "max_iterations": 2,
                "deep_search": True,
            },
        )
        assert verify.status_code == 201
        report = verify.json()
        claim_id = report["id"]

        assert report["verdict"] in {"TRUE", "MOSTLY TRUE", "MIXED / NUANCED"}
        assert report["confidence_score"] > 50
        assert len(report["sources"]) >= 3
        assert len(report["evidence_items"]) >= 3
        trace_agents = {t["agent_name"] for t in report["traces"]}
        assert {
            "Orchestrator Agent",
            "Claim Extraction Agent",
            "Source Discovery Agent",
            "Evidence Analysis Agent",
            "Contradiction Agent",
            "Source Credibility Agent",
            "Cross-Reference Agent",
            "Report Generation Agent",
        }.issubset(trace_agents)

        # 3. Submit Human Review & Feedback
        fb = client.post(
            f"/api/claims/{claim_id}/feedback",
            headers=headers_a,
            json={
                "decision": "approved",
                "reviewer_notes": "Lifecycle caveats properly surfaced alongside EPA/IEA evidence.",
            },
        )
        assert fb.status_code == 201
        assert fb.json()["decision"] == "approved"

        # 4. Export Markdown report
        md_resp = client.get(f"/api/claims/{claim_id}/report/export?format=markdown", headers=headers_a)
        assert md_resp.status_code == 200
        assert "# VERITAS Verification Report" in md_resp.text

        # 5. Workspace B isolation check
        reg_b = client.post(
            "/api/auth/register",
            json={
                "email": "bob@other.org",
                "password": "securepassword123",
                "full_name": "Bob Other",
                "workspace_name": "Other Org",
            },
        )
        assert reg_b.status_code == 201
        headers_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

        forbidden_get = client.get(f"/api/claims/{claim_id}", headers=headers_b)
        assert forbidden_get.status_code == 404


def test_orchestrator_refinement_loop(monkeypatch):
    """When initial discovery yields fewer than 3 sources, orchestrator loops back for more evidence."""
    from orchestrator.graph import run_verification_pipeline
    from services.search_client import SearchClient, SearchResult

    call_count = {"n": 0}

    def fake_search(self, query: str, max_results: int = 6):
        call_count["n"] += 1
        if call_count["n"] <= 2:
            return [
                SearchResult(
                    url="https://example.org/one",
                    title="Initial Brief Source",
                    domain="example.org",
                    source_type="news",
                    snippet="Electric vehicles have zero tailpipe emissions.",
                )
            ]
        return [
            SearchResult(
                url="https://www.epa.gov/greenvehicles/ev-study",
                title="EPA EV Lifecycle Study",
                domain="epa.gov",
                source_type="official",
                snippet="Electric vehicles reduce lifecycle greenhouse gas emissions significantly.",
                published_date="2024",
            ),
            SearchResult(
                url="https://www.iea.org/reports/ev-outlook",
                title="IEA Global EV Outlook",
                domain="iea.org",
                source_type="official",
                snippet="EVs cut CO2 emissions across major regional power grids.",
                published_date="2024",
            ),
        ]

    monkeypatch.setattr(SearchClient, "search", fake_search)

    result = run_verification_pipeline(
        claim_text="Is electric vehicle technology better for the environment?",
        max_iterations=2,
        deep_search=True,
    )
    assert result["iteration"] == 2
    assert len(result["sources"]) >= 3
    assert any(t["iteration"] == 2 for t in result["traces"])


def test_parallel_multi_agent_ask_council(monkeypatch):
    """4 parallel agents answer simultaneously and Referee picks the best referral."""
    from services.search_client import SearchClient, SearchResult

    def fake_search(self, query: str, max_results: int = 8):
        return [
            SearchResult(
                url="https://en.wikipedia.org/wiki/Quantum_computing",
                title="Wikipedia – Quantum computing",
                domain="en.wikipedia.org",
                source_type="encyclopedia",
                snippet=(
                    "A quantum computer uses quantum-mechanical phenomena such as superposition and entanglement "
                    "to perform computation. Qubits can represent combinations of zero and one simultaneously."
                ),
                image_url="https://upload.wikimedia.org/wikipedia/commons/thumb/6/6b/Quantum_computer.jpg/640px-Quantum_computer.jpg",
                query_match_score=0.92,
            ),
            SearchResult(
                url="https://arxiv.org/abs/2401.00001",
                title="arXiv – Fault-Tolerant Quantum Error Correction",
                domain="arxiv.org",
                source_type="research",
                snippet=(
                    "Recent advances in surface codes and neutral-atom arrays demonstrate substantial reductions "
                    "in logical error rates across multi-qubit processors."
                ),
                published_date="2024",
                query_match_score=0.78,
            ),
        ]

    monkeypatch.setattr(SearchClient, "search", fake_search)

    with TestClient(app) as client:
        reg = client.post(
            "/api/auth/register",
            json={
                "email": "council@veritas.ai",
                "password": "securepassword123",
                "full_name": "Council Tester",
                "workspace_name": "AI Search Lab",
            },
        )
        assert reg.status_code == 201
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        ask_res = client.post(
            "/api/ask",
            headers=headers,
            json={
                "query": "How do quantum computers work?",
                "deep_search": True,
                "image_data_url": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
                "image_name": "qubit_diagram.png",
                "voice_assessment": {
                    "duration_sec": 3.4,
                    "word_count": 6,
                    "wpm": 106,
                    "clarity_score": 94.0,
                    "transcript_confidence": 0.94,
                },
            },
        )
        assert ask_res.status_code == 201
        data = ask_res.json()
        assistant = data["assistant_message"]
        user_msg = data["user_message"]

        assert user_msg["attached_image_url"].startswith("data:image/png")
        assert user_msg["voice_assessment"]["wpm"] == 106
        assert assistant["winner_agent_name"]
        assert assistant["winner_score"] > 50
        assert len(assistant["agent_responses"]) == 4
        assert len(assistant["sources"]) == 2
        assert len(assistant["visual_results"]) == 1
        assert len(assistant["content"]) > 40

        # Follow-up in same conversation
        follow_res = client.post(
            "/api/ask",
            headers=headers,
            json={
                "query": "Give error correction details",
                "conversation_id": data["conversation_id"],
            },
        )
        assert follow_res.status_code == 201
        conv_res = client.get(f"/api/ask/conversations/{data['conversation_id']}", headers=headers)
        assert conv_res.status_code == 200
        assert len(conv_res.json()["messages"]) == 4

        # 6. Verify conversational memory ("address me as prajwal"), math tool, and streaming
        mem_res = client.post(
            "/api/ask",
            headers=headers,
            json={"query": "can you address me as a prajwal"},
        )
        assert mem_res.status_code == 201
        mem_data = mem_res.json()
        assert "Prajwal" in mem_data["assistant_message"]["content"]
        assert mem_data["assistant_message"]["sources"] == []

        recall_res = client.post(
            "/api/ask",
            headers=headers,
            json={"query": "what is my name?", "conversation_id": mem_data["conversation_id"]},
        )
        assert recall_res.status_code == 201
        assert "Prajwal" in recall_res.json()["assistant_message"]["content"]

        math_res = client.post(
            "/api/ask",
            headers=headers,
            json={"query": "calculate 25 * 48 + 100", "conversation_id": mem_data["conversation_id"]},
        )
        assert math_res.status_code == 201
        assert "1300" in math_res.json()["assistant_message"]["content"]

        # 7. Verify real-time SSE streaming endpoint (/api/ask/stream)
        with client.stream(
            "POST",
            "/api/ask/stream",
            headers=headers,
            json={"query": "Explain quantum error correction", "deep_search": True},
        ) as stream_resp:
            assert stream_resp.status_code == 200
            raw_stream = "".join(stream_resp.iter_text())
            assert '"type": "plan"' in raw_stream
            assert '"type": "tool_result"' in raw_stream
            assert '"type": "agent_done"' in raw_stream
            assert '"type": "referee_done"' in raw_stream
            assert '"type": "saved"' in raw_stream


def test_image_ocr_analysis_and_no_history_bleed(monkeypatch):
    """Attaching an image extracts OCR topics cleanly and never bleeds prior unrelated chat topics."""
    from agents import multi_agent_council
    from services.search_client import SearchClient, SearchResult

    searched_queries = []

    def fake_search(self, query: str, max_results: int = 8):
        searched_queries.append(query)
        return [
            SearchResult(
                url="https://en.wikipedia.org/wiki/R_(programming_language)",
                title="Wikipedia – R (programming language)",
                domain="en.wikipedia.org",
                source_type="encyclopedia",
                snippet=(
                    "R is a programming language for statistical computing and data visualization. "
                    "Data frames store tabular data in R while vectors and matrices represent 1D and 2D arrays."
                ),
                query_match_score=0.9,
            )
        ]

    monkeypatch.setattr(SearchClient, "search", fake_search)
    monkeypatch.setattr(
        multi_agent_council,
        "extract_ocr_from_data_url",
        lambda _url: {
            "text": "Course Title: Data Analytics and R Programming\nExplain 5 V's of Big Data.\nWhat is a data frame in R?",
            "lines": [
                "Course Title: Data Analytics and R Programming",
                "Explain 5 V's of Big Data.",
                "What is a data frame in R?",
            ],
            "engine": "windows-ocr",
        },
    )

    result = multi_agent_council.run_parallel_multi_agent_search(
        query="",
        history=[{"role": "user", "content": "Is electric vehicle technology better for the environment?"}],
        image_data_url="data:image/jpeg;base64,/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////wgALCAABAAEBAREA/8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPxA=",
        image_name="1.jpeg",
    )

    assert all("electric vehicle" not in q.lower() for q in searched_queries)
    assert "Data Analytics and R Programming" in result["best_answer"]
    assert "electric vehicle" not in result["best_answer"].lower()


def test_local_ml_and_nlp_models():
    """Verify SentenceTransformer embeddings, DeBERTa NLI, Scikit-Learn classifier, and NLTK VADER work live."""
    from database.vector_store import cosine_similarity, generate_embedding
    from services.ml_nlp_engine import analyze_nlp_signals, classify_query_intent_ml, predict_nli

    with TestClient(app) as client:
        health = client.get("/api/health").json()
        stack = health.get("ml_nlp_stack") or {}
        libs = set(stack.get("active_libraries") or [])
        assert {"PyTorch", "SentenceTransformers", "Scikit-Learn", "NLTK"}.issubset(libs)

    # True semantic synonym test (zero shared keywords except meaning)
    v_claim = generate_embedding("Automobiles powered by batteries cut carbon emissions")
    v_match = generate_embedding("Electric cars lower greenhouse gas pollution")
    v_unrelated = generate_embedding("Freshly baked chocolate cake pastry recipe")
    assert len(v_claim) == 384
    assert cosine_similarity(v_claim, v_match) > cosine_similarity(v_claim, v_unrelated)

    ml_cmp = classify_query_intent_ml("Compare PostgreSQL vs MongoDB for analytics")
    assert ml_cmp["intent"] == "comparative_analysis"
    assert ml_cmp["model"] == "sklearn-tfidf-logreg"

    nli_res = predict_nli(
        "The patient recovered completely after receiving antibiotic treatment.",
        "The patient was cured with antibiotics.",
    )
    assert nli_res["model"] != "heuristic-fallback"
    assert abs((nli_res["contradiction"] + nli_res["entailment"] + nli_res["neutral"]) - 1.0) < 0.02

    nlp_sig = analyze_nlp_signals("Scientific measurements overwhelmingly confirm strong improvements in battery efficiency.")
    assert nlp_sig["sentiment_compound"] > 0.1
    assert len(nlp_sig["top_terms"]) >= 3


def test_video_generation_endpoint(monkeypatch):
    """Verify video generation routes cleanly, renders H.264 MP4, and serves via /api/ask/videos/."""
    from services.search_client import SearchClient, SearchResult
    from services import video_engine

    monkeypatch.setattr(
        SearchClient,
        "search",
        lambda self, q, max_results=5: [
            SearchResult(
                url="https://en.wikipedia.org/wiki/Solar_energy",
                title="Wikipedia – Solar energy",
                domain="en.wikipedia.org",
                source_type="encyclopedia",
                snippet="Solar energy is radiant light and heat from the Sun harnessed using photovoltaics and thermal systems.",
                query_match_score=0.91,
            )
        ],
    )
    monkeypatch.setattr(video_engine, "_search_wikimedia_image", lambda kw: None)

    with TestClient(app) as client:
        reg = client.post(
            "/api/auth/register",
            json={
                "email": "video@veritas.ai",
                "password": "securepassword123",
                "full_name": "Video Tester",
                "workspace_name": "Video Studio Lab",
            },
        )
        assert reg.status_code == 201
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        ask_res = client.post(
            "/api/ask",
            headers=headers,
            json={"query": "Generate a video about solar energy", "deep_search": True},
        )
        assert ask_res.status_code == 201
        assistant = ask_res.json()["assistant_message"]
        videos = [v for v in (assistant.get("visual_results") or []) if v.get("media_type") == "video"]
        assert len(videos) == 1
        vid = videos[0]
        assert vid["url"].startswith("/api/ask/videos/veritas_")
        assert len(vid.get("scenes") or []) == 4

        vid_resp = client.get(vid["url"])
        assert vid_resp.status_code == 200
        assert vid_resp.headers["content-type"] == "video/mp4"
        assert len(vid_resp.content) > 1000

        # Cleanup generated test mp4 file
        fname = vid["url"].split("/")[-1]
        fpath = video_engine.VIDEO_OUTPUT_DIR / fname
        if fpath.exists():
            fpath.unlink()
