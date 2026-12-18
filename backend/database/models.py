"""ORM models for VERITAS SaaS workspaces, claims, sources, evidence, and feedback."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    TypeDecorator,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config import get_settings
from database.session import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return str(uuid.uuid4())


class EmbeddingColumn(TypeDecorator):
    """Stores embeddings as native pgvector on PostgreSQL or JSON float list on SQLite."""

    impl = JSON
    cache_ok = True

    def __init__(self, dim: int = 384) -> None:
        super().__init__()
        self.dim = dim

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            try:
                from pgvector.sqlalchemy import Vector

                return dialect.type_descriptor(Vector(self.dim))
            except ImportError:
                return dialect.type_descriptor(JSON())
        return dialect.type_descriptor(JSON())

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return [float(x) for x in value]

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return [float(x) for x in value]


EMBEDDING_DIM = get_settings().embedding_dim


class Workspace(Base):
    __tablename__ = "workspaces"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    users: Mapped[List["User"]] = relationship(back_populates="workspace", cascade="all, delete-orphan")
    claims: Mapped[List["VerificationClaim"]] = relationship(back_populates="workspace", cascade="all, delete-orphan")


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="analyst")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    workspace: Mapped["Workspace"] = relationship(back_populates="users")
    claims: Mapped[List["VerificationClaim"]] = relationship(back_populates="user")


class VerificationClaim(Base):
    __tablename__ = "claims"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)

    raw_input: Mapped[str] = mapped_column(Text, nullable=False)
    extracted_claim: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sub_claims: Mapped[List[str]] = mapped_column(JSON, default=list)
    verification_scope: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    status: Mapped[str] = mapped_column(String(32), default="completed", index=True)
    iteration_count: Mapped[int] = mapped_column(Integer, default=1)
    verdict: Mapped[Optional[str]] = mapped_column(String(48), nullable=True)
    confidence_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    uncertainty_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    report_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    report_markdown: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    claim_embedding: Mapped[Optional[List[float]]] = mapped_column(EmbeddingColumn(EMBEDDING_DIM), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    workspace: Mapped["Workspace"] = relationship(back_populates="claims")
    user: Mapped["User"] = relationship(back_populates="claims")
    sources: Mapped[List["SourceRecord"]] = relationship(back_populates="claim", cascade="all, delete-orphan")
    evidence_items: Mapped[List["EvidenceItem"]] = relationship(back_populates="claim", cascade="all, delete-orphan")
    contradictions: Mapped[List["ContradictionItem"]] = relationship(back_populates="claim", cascade="all, delete-orphan")
    traces: Mapped[List["AgentTrace"]] = relationship(back_populates="claim", cascade="all, delete-orphan")
    feedback_items: Mapped[List["HumanFeedback"]] = relationship(back_populates="claim", cascade="all, delete-orphan")


class SourceRecord(Base):
    __tablename__ = "sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), index=True)

    url: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    domain: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), default="web")
    snippet: Mapped[str] = mapped_column(Text, default="")
    published_date: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    credibility_score: Mapped[float] = mapped_column(Float, default=0.5)
    credibility_tier: Mapped[str] = mapped_column(String(64), default="Tier 2 - Reliable")
    credibility_rationale: Mapped[str] = mapped_column(Text, default="")
    embedding: Mapped[Optional[List[float]]] = mapped_column(EmbeddingColumn(EMBEDDING_DIM), nullable=True)

    claim: Mapped["VerificationClaim"] = relationship(back_populates="sources")


class EvidenceItem(Base):
    __tablename__ = "evidence_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), index=True)
    source_id: Mapped[Optional[str]] = mapped_column(ForeignKey("sources.id", ondelete="SET NULL"), nullable=True)

    sub_claim: Mapped[str] = mapped_column(Text, nullable=False)
    excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    stance: Mapped[str] = mapped_column(String(32), default="neutral")
    relevance_score: Mapped[float] = mapped_column(Float, default=0.5)
    analysis_notes: Mapped[str] = mapped_column(Text, default="")
    embedding: Mapped[Optional[List[float]]] = mapped_column(EmbeddingColumn(EMBEDDING_DIM), nullable=True)

    claim: Mapped["VerificationClaim"] = relationship(back_populates="evidence_items")


class ContradictionItem(Base):
    __tablename__ = "contradictions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), index=True)

    source_a_title: Mapped[str] = mapped_column(Text, default="")
    source_b_title: Mapped[str] = mapped_column(Text, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(24), default="medium")
    resolution_note: Mapped[str] = mapped_column(Text, default="")

    claim: Mapped["VerificationClaim"] = relationship(back_populates="contradictions")


class AgentTrace(Base):
    __tablename__ = "agent_traces"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), index=True)

    step_order: Mapped[int] = mapped_column(Integer, nullable=False)
    agent_name: Mapped[str] = mapped_column(String(64), nullable=False)
    iteration: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(24), default="completed")
    summary: Mapped[str] = mapped_column(Text, default="")
    payload_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    claim: Mapped["VerificationClaim"] = relationship(back_populates="traces")


class HumanFeedback(Base):
    __tablename__ = "human_feedback"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))

    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    reviewer_notes: Mapped[str] = mapped_column(Text, default="")
    adjusted_verdict: Mapped[Optional[str]] = mapped_column(String(48), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    claim: Mapped["VerificationClaim"] = relationship(back_populates="feedback_items")


class ConversationSession(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    messages: Mapped[List["ChatMessage"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="ChatMessage.created_at"
    )


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)

    winner_agent_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    winner_agent_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    winner_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    selection_rationale: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    agent_responses: Mapped[Optional[List[Dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    sources: Mapped[Optional[List[Dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    visual_results: Mapped[Optional[List[Dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    attached_image_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    voice_assessment: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    conversation: Mapped["ConversationSession"] = relationship(back_populates="messages")
