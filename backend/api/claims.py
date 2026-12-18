"""Claim verification, trace inspection, report export, and human review endpoints."""

import json
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session, joinedload

from auth.deps import get_current_user
from database.models import (
    AgentTrace,
    ContradictionItem,
    EvidenceItem,
    HumanFeedback,
    SourceRecord,
    User,
    VerificationClaim,
)
from database.schemas import (
    ClaimDetailOut,
    ClaimSummaryOut,
    HumanFeedbackCreate,
    HumanFeedbackOut,
    VerifyClaimRequest,
)
from database.session import get_db
from database.vector_store import generate_embedding
from orchestrator.graph import run_verification_pipeline, stream_verification_pipeline

router = APIRouter(prefix="/api/claims", tags=["Claims & Verification"])


def _get_workspace_claim(db: Session, claim_id: str, workspace_id: str) -> VerificationClaim:
    claim = (
        db.query(VerificationClaim)
        .options(
            joinedload(VerificationClaim.sources),
            joinedload(VerificationClaim.evidence_items),
            joinedload(VerificationClaim.contradictions),
            joinedload(VerificationClaim.traces),
            joinedload(VerificationClaim.feedback_items),
        )
        .filter(VerificationClaim.id == claim_id, VerificationClaim.workspace_id == workspace_id)
        .first()
    )
    if claim is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Verification claim not found")
    claim.traces.sort(key=lambda t: t.step_order)
    return claim


def _persist_claim_result(
    db: Session,
    current_user: User,
    payload: VerifyClaimRequest,
    result: dict,
) -> ClaimDetailOut:
    claim = VerificationClaim(
        workspace_id=current_user.workspace_id,
        user_id=current_user.id,
        raw_input=payload.claim.strip(),
        extracted_claim=result.get("extracted_claim"),
        sub_claims=result.get("sub_claims") or [],
        verification_scope=result.get("verification_scope"),
        status="completed",
        iteration_count=result.get("iteration", 1),
        verdict=result.get("verdict"),
        confidence_score=result.get("confidence_score"),
        uncertainty_score=result.get("uncertainty_score"),
        report_json=result.get("report_json"),
        report_markdown=result.get("report_markdown"),
        claim_embedding=generate_embedding(result.get("extracted_claim") or payload.claim),
    )
    db.add(claim)
    db.flush()

    source_id_by_url = {}
    for src in result.get("sources", []):
        src_row = SourceRecord(
            claim_id=claim.id,
            url=src["url"],
            title=src["title"],
            domain=src["domain"],
            source_type=src.get("source_type", "web"),
            snippet=src.get("snippet", ""),
            published_date=src.get("published_date"),
            credibility_score=src.get("credibility_score", 0.5),
            credibility_tier=src.get("credibility_tier", "Tier 2 - Reliable"),
            credibility_rationale=src.get("credibility_rationale", ""),
            embedding=src.get("embedding"),
        )
        db.add(src_row)
        db.flush()
        source_id_by_url[src["url"]] = src_row.id

    for ev in result.get("evidence_items", []):
        db.add(
            EvidenceItem(
                claim_id=claim.id,
                source_id=source_id_by_url.get(ev.get("source_url", "")),
                sub_claim=ev.get("sub_claim", ""),
                excerpt=ev.get("excerpt", ""),
                stance=ev.get("stance", "neutral"),
                relevance_score=ev.get("relevance_score", 0.5),
                analysis_notes=ev.get("analysis_notes", ""),
                embedding=ev.get("embedding"),
            )
        )

    for c in result.get("contradictions", []):
        db.add(
            ContradictionItem(
                claim_id=claim.id,
                source_a_title=c.get("source_a_title", ""),
                source_b_title=c.get("source_b_title", ""),
                description=c.get("description", ""),
                severity=c.get("severity", "medium"),
                resolution_note=c.get("resolution_note", ""),
            )
        )

    for tr in result.get("traces", []):
        db.add(
            AgentTrace(
                claim_id=claim.id,
                step_order=tr["step_order"],
                agent_name=tr["agent_name"],
                iteration=tr.get("iteration", 1),
                status=tr.get("status", "completed"),
                summary=tr.get("summary", ""),
                payload_json=tr.get("payload_json"),
                duration_ms=tr.get("duration_ms", 0),
            )
        )

    db.commit()
    return _get_workspace_claim(db, claim.id, current_user.workspace_id)


@router.post("/verify", response_model=ClaimDetailOut, status_code=status.HTTP_201_CREATED)
def verify_claim(
    payload: VerifyClaimRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = run_verification_pipeline(
        claim_text=payload.claim,
        max_iterations=payload.max_iterations,
        deep_search=payload.deep_search,
    )
    return _persist_claim_result(db, current_user, payload, result)


@router.post("/verify/stream")
def verify_claim_stream(
    payload: VerifyClaimRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    def event_generator():
        final_state = None
        for ev in stream_verification_pipeline(
            claim_text=payload.claim,
            max_iterations=payload.max_iterations,
            deep_search=payload.deep_search,
        ):
            if ev.get("type") == "complete":
                final_state = ev["state"]
                continue
            yield f"data: {json.dumps(ev)}\n\n"

        if final_state is not None:
            saved = _persist_claim_result(db, current_user, payload, final_state)
            detail_dict = ClaimDetailOut.model_validate(saved).model_dump(mode="json")
            yield f"data: {json.dumps({'type': 'saved', 'claim': detail_dict})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("", response_model=List[ClaimSummaryOut])
def list_claims(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    limit: int = Query(default=25, ge=1, le=100),
):
    return (
        db.query(VerificationClaim)
        .filter(VerificationClaim.workspace_id == current_user.workspace_id)
        .order_by(VerificationClaim.created_at.desc())
        .limit(limit)
        .all()
    )


@router.get("/{claim_id}", response_model=ClaimDetailOut)
def get_claim(
    claim_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _get_workspace_claim(db, claim_id, current_user.workspace_id)


@router.post("/{claim_id}/feedback", response_model=HumanFeedbackOut, status_code=status.HTTP_201_CREATED)
def submit_human_feedback(
    claim_id: str,
    payload: HumanFeedbackCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    claim = _get_workspace_claim(db, claim_id, current_user.workspace_id)
    fb = HumanFeedback(
        claim_id=claim.id,
        user_id=current_user.id,
        decision=payload.decision,
        reviewer_notes=payload.reviewer_notes.strip(),
        adjusted_verdict=payload.adjusted_verdict.strip() if payload.adjusted_verdict else None,
    )
    db.add(fb)
    if payload.adjusted_verdict:
        claim.verdict = payload.adjusted_verdict.strip()
        if claim.report_json:
            updated_report = dict(claim.report_json)
            updated_report["verdict"] = claim.verdict
            claim.report_json = updated_report
    claim.status = f"reviewed:{payload.decision}"
    db.commit()
    db.refresh(fb)
    return fb


@router.get("/{claim_id}/report/export")
def export_report(
    claim_id: str,
    format: str = Query(default="markdown", pattern="^(markdown|json)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    claim = _get_workspace_claim(db, claim_id, current_user.workspace_id)
    if format == "json":
        content = json.dumps(claim.report_json or {}, indent=2)
        return Response(
            content=content,
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="veritas-report-{claim.id[:8]}.json"'},
        )
    content = claim.report_markdown or f"# VERITAS Report\n\nClaim: {claim.raw_input}\nVerdict: {claim.verdict}\n"
    return Response(
        content=content,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="veritas-report-{claim.id[:8]}.md"'},
    )


@router.delete("/{claim_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_claim(
    claim_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    claim = _get_workspace_claim(db, claim_id, current_user.workspace_id)
    db.delete(claim)
    db.commit()
    return None
