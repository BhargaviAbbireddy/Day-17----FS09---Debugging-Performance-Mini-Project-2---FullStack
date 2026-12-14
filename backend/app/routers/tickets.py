from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Ticket
from app.schemas import (
    CommentCreate,
    CommentRead,
    SimilarSearchResponse,
    SimilarTicketSuggestion,
    TicketCreate,
    TicketRead,
    TicketStatusUpdate,
)
from app.services import ticket_service
from app.services.embeddings import knowledge_base

router = APIRouter(prefix="/tickets", tags=["tickets"])


def _serialize_ticket(ticket: Ticket) -> TicketRead:
    comments = [CommentRead.model_validate(c) for c in ticket.comments]
    return TicketRead(
        id=ticket.id,
        title=ticket.title,
        description=ticket.description,
        category=ticket.category,
        priority=ticket.priority,
        status=ticket.status,
        requester_name=ticket.requester_name,
        resolution=ticket.resolution,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
        comment_count=len(comments),
        comments=comments,
    )


@router.get("", response_model=list[TicketRead])
async def list_tickets(
    status: str | None = Query(default=None),
    category: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> list[TicketRead]:
    """List tickets asynchronously with eager-loaded comments (no N+1 queries)."""
    tickets = await ticket_service.list_tickets_optimized(db, status=status, category=category)
    return [_serialize_ticket(t) for t in tickets]


@router.get("/baseline-n-plus-one", response_model=list[TicketRead])
async def list_tickets_baseline_slow(
    status: str | None = Query(default=None),
    category: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> list[TicketRead]:
    """Unoptimized N+1 query route preserved strictly for Day 17 before/after profiling."""
    rows = await ticket_service.list_tickets_unoptimized_n_plus_one(
        db, status=status, category=category
    )
    output: list[TicketRead] = []
    for ticket, comments in rows:
        comment_models = [CommentRead.model_validate(c) for c in comments]
        output.append(
            TicketRead(
                id=ticket.id,
                title=ticket.title,
                description=ticket.description,
                category=ticket.category,
                priority=ticket.priority,
                status=ticket.status,
                requester_name=ticket.requester_name,
                resolution=ticket.resolution,
                created_at=ticket.created_at,
                updated_at=ticket.updated_at,
                comment_count=len(comment_models),
                comments=comment_models,
            )
        )
    return output


@router.get("/{ticket_id}", response_model=TicketRead)
async def get_ticket(ticket_id: int, db: AsyncSession = Depends(get_db)) -> TicketRead:
    try:
        ticket = await ticket_service.get_ticket_or_raise(db, ticket_id)
    except ticket_service.TicketDomainError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return _serialize_ticket(ticket)


@router.post("", response_model=TicketRead, status_code=201)
async def create_ticket(
    payload: TicketCreate, db: AsyncSession = Depends(get_db)
) -> TicketRead:
    ticket = await ticket_service.create_ticket(db, payload)
    return _serialize_ticket(ticket)


@router.patch("/{ticket_id}/status", response_model=TicketRead)
async def update_status(
    ticket_id: int, payload: TicketStatusUpdate, db: AsyncSession = Depends(get_db)
) -> TicketRead:
    try:
        ticket = await ticket_service.update_ticket_status(db, ticket_id, payload)
    except ticket_service.TicketDomainError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    if ticket.status in {"resolved", "closed"}:
        await knowledge_base.sync_resolved_tickets(db, force=False)
    return _serialize_ticket(ticket)


@router.post("/{ticket_id}/comments", response_model=CommentRead, status_code=201)
async def create_comment(
    ticket_id: int, payload: CommentCreate, db: AsyncSession = Depends(get_db)
) -> CommentRead:
    try:
        comment = await ticket_service.add_comment(db, ticket_id, payload)
    except ticket_service.TicketDomainError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return CommentRead.model_validate(comment)


@router.get("/{ticket_id}/similar", response_model=SimilarSearchResponse)
async def suggest_similar_for_ticket(
    ticket_id: int,
    top_k: int = Query(default=3, ge=1, le=10),
    db: AsyncSession = Depends(get_db),
) -> SimilarSearchResponse:
    """Suggest top-k similar resolved tickets for the selected ticket."""
    started = time.perf_counter()
    try:
        ticket = await ticket_service.get_ticket_or_raise(db, ticket_id)
    except ticket_service.TicketDomainError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    query_text = f"{ticket.title}. {ticket.description} ({ticket.category})"
    matches = await knowledge_base.search_similar(
        db=db,
        query=query_text,
        top_k=top_k,
        exclude_ticket_id=ticket.id,
    )
    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    return SimilarSearchResponse(
        query=query_text,
        embedding_provider=knowledge_base.provider_name,
        indexed_count=knowledge_base.indexed_count,
        latency_ms=elapsed_ms,
        suggestions=[SimilarTicketSuggestion(**item) for item in matches],
    )
