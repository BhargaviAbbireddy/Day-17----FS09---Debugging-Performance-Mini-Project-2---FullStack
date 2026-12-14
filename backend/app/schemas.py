from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


TicketPriority = Literal["low", "medium", "high", "critical"]
TicketStatus = Literal["open", "in_progress", "resolved", "closed"]


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=80)
    password: str = Field(..., min_length=4, max_length=128)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    role: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserRead


class CommentCreate(BaseModel):
    author: str = Field(..., min_length=1, max_length=80)
    body: str = Field(..., min_length=1, max_length=1000)


class CommentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_id: int
    author: str
    body: str
    created_at: datetime


class TicketCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=5, max_length=4000)
    category: str = Field(..., min_length=2, max_length=60)
    priority: TicketPriority = "medium"
    requester_name: str = Field(default="employee", min_length=1, max_length=80)


class TicketStatusUpdate(BaseModel):
    status: TicketStatus
    resolution: str | None = Field(default=None, max_length=4000)


class TicketRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str
    category: str
    priority: str
    status: str
    requester_name: str
    resolution: str | None
    created_at: datetime
    updated_at: datetime
    comment_count: int = 0
    comments: list[CommentRead] = Field(default_factory=list)


class SimilarSearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=2000)
    ticket_id: int | None = None
    top_k: int = Field(default=3, ge=1, le=10)


class SimilarTicketSuggestion(BaseModel):
    ticket_id: int
    title: str
    category: str
    status: str
    resolution: str
    similarity_score: float = Field(..., ge=0.0, le=1.0)


class SimilarSearchResponse(BaseModel):
    query: str
    embedding_provider: str
    indexed_count: int
    latency_ms: float
    suggestions: list[SimilarTicketSuggestion]


class ReindexResponse(BaseModel):
    indexed_count: int
    embedding_provider: str
    latency_ms: float
