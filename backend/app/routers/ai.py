from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas import (
    ReindexResponse,
    SimilarSearchRequest,
    SimilarSearchResponse,
    SimilarTicketSuggestion,
)
from app.services.embeddings import knowledge_base

router = APIRouter(prefix="/ai", tags=["ai"])


@router.post("/similar", response_model=SimilarSearchResponse)
async def find_similar_resolved_tickets(
    payload: SimilarSearchRequest,
    db: AsyncSession = Depends(get_db),
) -> SimilarSearchResponse:
    """Embed query text and return top-k similar resolved tickets with similarity scores."""
    cleaned_query = payload.query.strip()
    if len(cleaned_query) < 2:
        raise HTTPException(status_code=400, detail="Search query must not be blank")

    started = time.perf_counter()
    matches = await knowledge_base.search_similar(
        db=db,
        query=cleaned_query,
        top_k=payload.top_k,
        exclude_ticket_id=payload.ticket_id,
    )
    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)

    return SimilarSearchResponse(
        query=cleaned_query,
        embedding_provider=knowledge_base.provider_name,
        indexed_count=knowledge_base.indexed_count,
        latency_ms=elapsed_ms,
        suggestions=[SimilarTicketSuggestion(**item) for item in matches],
    )


@router.post("/reindex", response_model=ReindexResponse)
async def reindex_knowledge_base(db: AsyncSession = Depends(get_db)) -> ReindexResponse:
    """Rebuild dense vector embeddings for all resolved/closed tickets."""
    started = time.perf_counter()
    count = await knowledge_base.sync_resolved_tickets(db, force=True)
    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    return ReindexResponse(
        indexed_count=count,
        embedding_provider=knowledge_base.provider_name,
        latency_ms=elapsed_ms,
    )
