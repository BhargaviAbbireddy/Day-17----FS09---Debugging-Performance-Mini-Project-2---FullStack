from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Comment, Ticket
from app.schemas import CommentCreate, TicketCreate, TicketStatusUpdate


class TicketDomainError(Exception):
    """Raised when a ticket operation violates domain rules."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "open": {"in_progress", "resolved"},
    "in_progress": {"resolved", "open"},
    "resolved": {"closed", "in_progress"},
    "closed": set(),
}


async def list_tickets_optimized(
    db: AsyncSession,
    status: str | None = None,
    category: str | None = None,
) -> list[Ticket]:
    """Fetch tickets with eager-loaded comments (single batched query, zero N+1)."""
    stmt = (
        select(Ticket)
        .options(selectinload(Ticket.comments))
        .order_by(Ticket.id.desc())
    )
    if status:
        stmt = stmt.where(Ticket.status == status)
    if category:
        stmt = stmt.where(Ticket.category == category)
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def list_tickets_unoptimized_n_plus_one(
    db: AsyncSession,
    status: str | None = None,
    category: str | None = None,
) -> list[tuple[Ticket, list[Comment]]]:
    """Baseline N+1 query pattern kept for before/after performance profiling."""
    stmt = select(Ticket).order_by(Ticket.id.desc())
    if status:
        stmt = stmt.where(Ticket.status == status)
    if category:
        stmt = stmt.where(Ticket.category == category)
    tickets = list((await db.execute(stmt)).scalars().all())

    rows: list[tuple[Ticket, list[Comment]]] = []
    for ticket in tickets:
        # Intentional N+1 pattern: 1 extra round-trip per ticket
        c_stmt = select(Comment).where(Comment.ticket_id == ticket.id).order_by(Comment.id.asc())
        comments = list((await db.execute(c_stmt)).scalars().all())
        rows.append((ticket, comments))
    return rows


async def get_ticket_or_raise(db: AsyncSession, ticket_id: int) -> Ticket:
    stmt = (
        select(Ticket)
        .options(selectinload(Ticket.comments))
        .where(Ticket.id == ticket_id)
    )
    ticket = (await db.execute(stmt)).scalar_one_or_none()
    if ticket is None:
        raise TicketDomainError(f"Ticket {ticket_id} not found", status_code=404)
    return ticket


async def create_ticket(db: AsyncSession, payload: TicketCreate) -> Ticket:
    ticket = Ticket(
        title=payload.title.strip(),
        description=payload.description.strip(),
        category=payload.category.strip(),
        priority=payload.priority,
        status="open",
        requester_name=payload.requester_name.strip(),
    )
    db.add(ticket)
    await db.commit()
    return await get_ticket_or_raise(db, ticket.id)


async def update_ticket_status(
    db: AsyncSession, ticket_id: int, payload: TicketStatusUpdate
) -> Ticket:
    ticket = await get_ticket_or_raise(db, ticket_id)
    if payload.status not in ALLOWED_TRANSITIONS[ticket.status]:
        raise TicketDomainError(
            f"Invalid status transition from '{ticket.status}' to '{payload.status}'",
            status_code=400,
        )
    if payload.status == "resolved" and not (payload.resolution or ticket.resolution):
        raise TicketDomainError(
            "Resolution summary is required when marking a ticket as resolved",
            status_code=400,
        )
    ticket.status = payload.status
    if payload.resolution is not None:
        ticket.resolution = payload.resolution.strip()
    await db.commit()
    return await get_ticket_or_raise(db, ticket.id)


async def add_comment(db: AsyncSession, ticket_id: int, payload: CommentCreate) -> Comment:
    ticket = await get_ticket_or_raise(db, ticket_id)
    comment = Comment(
        ticket_id=ticket.id,
        author=payload.author.strip(),
        body=payload.body.strip(),
    )
    db.add(comment)
    await db.commit()
    await db.refresh(comment)
    return comment
