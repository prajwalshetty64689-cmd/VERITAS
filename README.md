# VERITAS – Multi-Agent AI-Powered Fact Verification System

VERITAS verifies user-submitted claims using a **LangGraph** multi-agent pipeline backed by **FastAPI**, **React + TypeScript**, **PostgreSQL + pgvector**, **JWT authentication**, and **Gemini / OpenAI** + **Web & Academic Search APIs**.

## Architecture

1. **Claim Extraction Agent** (`backend/agents/claim_extraction.py`) — Normalizes the user input into a verifiable claim, atomic sub-claims, and initial search queries.
2. **Source Discovery Agent** (`backend/agents/source_discovery.py`) — Queries Tavily / Serper or free scholarly & encyclopedic APIs (OpenAlex, Wikipedia) and embeds discovered sources.
3. **Evidence Analysis Agent** (`backend/agents/evidence_analysis.py`) — Computes vector cosine similarity and classifies evidence stance (`supports`, `refutes`, `nuanced`, `neutral`).
4. **Contradiction Agent** (`backend/agents/contradiction.py`) — Detects conflicting findings and lifecycle/scope caveats across sources.
5. **Source Credibility Agent** (`backend/agents/credibility.py`) — Scores source authority (`.gov`, `.edu`, peer-reviewed research, etc.) into Tier 1–3 credibility ratings.
6. **Cross-Reference Agent** (`backend/agents/cross_reference.py`) — Synthesizes credibility-weighted consensus and triggers an orchestrator loop when evidence is insufficient.
7. **Report Generation Agent** (`backend/agents/report_generation.py`) — Produces the final verdict, calibrated confidence & uncertainty scores, citations, and downloadable Markdown/JSON reports.

## Project Structure

```text
VERITAS/
├── .vscode/                  # VS Code launch, tasks, and Python/TS settings
├── backend/
│   ├── agents/               # 7 specialized verification agents
│   ├── api/                  # FastAPI endpoints (auth, claims, health)
│   ├── auth/                 # JWT security & workspace dependencies
│   ├── database/             # SQLAlchemy models, pgvector helpers, init.sql
│   ├── orchestrator/         # LangGraph StateGraph workflow
│   ├── services/             # Gemini/OpenAI LLM & Search gateways
│   ├── tests/                # Pytest end-to-end verification tests
│   ├── main.py
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/       # UI components (pipeline, report, review, history)
│   │   ├── pages/            # AuthPage & DashboardPage
│   │   ├── services/         # Typed API client
│   │   ├── types/            # TypeScript models
│   │   └── App.tsx
│   └── package.json
├── docker-compose.yml        # PostgreSQL + pgvector + Backend + Frontend
└── .env.example
```

## Quick Start in VS Code

### 1. Configure Environment
Copy `.env.example` to `.env` and optionally add your `GEMINI_API_KEY` or `OPENAI_API_KEY` and `TAVILY_API_KEY` / `SERPER_API_KEY`.
- **Zero-config local dev:** If no database URL or API keys are set, VERITAS automatically uses local SQLite (`veritas_dev.db`), deterministic embeddings, free OpenAlex/Wikipedia search (with offline fallback), and heuristic reasoning so you can run and test immediately.
- **PostgreSQL + pgvector:** Start Postgres via Docker (`docker compose up -d postgres`) and set `DATABASE_URL=postgresql+psycopg://veritas:veritas_secret@localhost:5432/veritas` in `.env`.

### 2. Backend Setup (Python 3.11+)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

Run backend tests:
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests -v
```

### 3. Frontend Setup (Node.js 18+)
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` in your browser, create a workspace, and test a claim such as:
> *"Is electric vehicle technology better for the environment?"*

### 4. One-Click VS Code Debug (`F5`)
Open the `VERITAS` folder in VS Code and press **F5** using **VERITAS: Full Stack (Backend + Frontend)** in `.vscode/launch.json`.
