"""Pydantic v2 request and response schemas for VERITAS API."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# --- Auth & Workspace ---


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    workspace_name: Optional[str] = Field(default=None, max_length=120)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: EmailStr
    full_name: str
    role: str
    workspace_id: str
    workspace_name: Optional[str] = None
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# --- Claim Verification ---


class VerifyClaimRequest(BaseModel):
    claim: str = Field(min_length=5, max_length=2000)
    max_iterations: int = Field(default=2, ge=1, le=3)
    deep_search: bool = Field(default=True)


class SourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    url: str
    title: str
    domain: str
    source_type: str
    snippet: str
    published_date: Optional[str] = None
    credibility_score: float
    credibility_tier: str
    credibility_rationale: str


class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    source_id: Optional[str] = None
    sub_claim: str
    excerpt: str
    stance: str
    relevance_score: float
    analysis_notes: str


class ContradictionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    source_a_title: str
    source_b_title: str
    description: str
    severity: str
    resolution_note: str


class AgentTraceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    step_order: int
    agent_name: str
    iteration: int
    status: str
    summary: str
    payload_json: Optional[Dict[str, Any]] = None
    duration_ms: int


class HumanFeedbackCreate(BaseModel):
    decision: Literal["approved", "needs_revision", "disputed"]
    reviewer_notes: str = Field(default="", max_length=2000)
    adjusted_verdict: Optional[str] = Field(default=None, max_length=48)


class HumanFeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    claim_id: str
    user_id: str
    decision: str
    reviewer_notes: str
    adjusted_verdict: Optional[str] = None
    created_at: datetime


class ClaimSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    raw_input: str
    extracted_claim: Optional[str] = None
    status: str
    verdict: Optional[str] = None
    confidence_score: Optional[float] = None
    uncertainty_score: Optional[float] = None
    iteration_count: int
    created_at: datetime


class ClaimDetailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    workspace_id: str
    user_id: str
    raw_input: str
    extracted_claim: Optional[str] = None
    sub_claims: List[str]
    verification_scope: Optional[str] = None
    status: str
    iteration_count: int
    verdict: Optional[str] = None
    confidence_score: Optional[float] = None
    uncertainty_score: Optional[float] = None
    report_json: Optional[Dict[str, Any]] = None
    report_markdown: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    sources: List[SourceOut] = []
    evidence_items: List[EvidenceOut] = []
    contradictions: List[ContradictionOut] = []
    traces: List[AgentTraceOut] = []
    feedback_items: List[HumanFeedbackOut] = []


# --- Multi-Agent AI Search & Chat ---


class VoiceAssessmentPayload(BaseModel):
    duration_sec: float = 0.0
    word_count: int = 0
    wpm: int = 0
    clarity_score: float = 0.0
    transcript_confidence: float = 0.0


class AskRequest(BaseModel):
    query: str = Field(default="", max_length=2000)
    conversation_id: Optional[str] = None
    deep_search: bool = True
    image_data_url: Optional[str] = None
    image_name: Optional[str] = None
    voice_assessment: Optional[VoiceAssessmentPayload] = None


class AgentCandidateOut(BaseModel):
    agent_id: str
    agent_name: str
    specialty: str
    answer: str
    citations_used: List[int] = []
    duration_ms: int
    score: float
    relevance_metric: float
    grounding_metric: float


class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str
    role: str
    content: str
    winner_agent_id: Optional[str] = None
    winner_agent_name: Optional[str] = None
    winner_score: Optional[float] = None
    selection_rationale: Optional[str] = None
    agent_responses: Optional[List[AgentCandidateOut]] = None
    sources: Optional[List[Dict[str, Any]]] = None
    visual_results: Optional[List[Dict[str, Any]]] = None
    attached_image_url: Optional[str] = None
    voice_assessment: Optional[Dict[str, Any]] = None
    duration_ms: int = 0
    created_at: datetime


class ConversationSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationDetailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    messages: List[ChatMessageOut] = []


class AskResponseOut(BaseModel):
    conversation_id: str
    title: str
    user_message: ChatMessageOut
    assistant_message: ChatMessageOut
