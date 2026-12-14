from __future__ import annotations

import hashlib
import json
import math
import os
import re
from dataclasses import dataclass
from typing import Sequence

import httpx
import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Ticket, TicketEmbedding

TOKEN_RE = re.compile(r"[a-z0-9_+-]{2,}")

# Semantic concept clusters mapping synonyms/paraphrases into shared latent axes
CONCEPT_GROUPS: dict[str, tuple[str, ...]] = {
    "vpn_network": (
        "vpn", "wireguard", "cisco", "anyconnect", "tunnel", "remote", "corporate",
        "network", "handshake", "certificate", "cert", "dns", "split", "gateway",
        "wifi", "wi-fi", "ethernet", "proxy", "firewall", "disconnect", "dropping",
    ),
    "auth_sso": (
        "sso", "saml", "oauth", "oidc", "jwt", "token", "login", "signin", "sign-in",
        "auth", "authentication", "unauthorized", "401", "403", "mfa", "totp",
        "authenticator", "password", "lockout", "locked", "okta", "session", "expired",
    ),
    "hardware_laptop": (
        "laptop", "macbook", "thinkpad", "battery", "drain", "overheat", "overheating",
        "thermal", "fan", "loud", "charger", "usb-c", "usbc", "dock", "docking",
        "monitor", "display", "hdmi", "screen", "flicker", "keyboard", "trackpad",
    ),
    "db_performance": (
        "database", "db", "postgres", "postgresql", "sqlite", "query", "sql", "n+1",
        "slow", "latency", "timeout", "504", "pool", "connection", "deadlock", "index",
        "migration", "alembic", "p95", "profiling", "cache", "async", "blocking",
    ),
    "email_collab": (
        "email", "smtp", "outlook", "gmail", "mail", "inbox", "spam", "bounce",
        "notification", "calendar", "invite", "slack", "teams", "webhook", "digest",
    ),
    "billing_license": (
        "license", "licence", "seat", "quota", "billing", "invoice", "subscription",
        "renewal", "upgrade", "jetbrains", "figma", "adobe", "cursor", "provision",
    ),
    "cicd_docker": (
        "docker", "container", "compose", "github", "actions", "ci", "cd", "pipeline",
        "build", "deploy", "oom", "memory", "crash", "exit", "137", "image", "port",
    ),
}

CONCEPT_DIMS = 64
LEXICAL_DIMS = 256
CHAR_DIMS = 64
TOTAL_DIMS = CONCEPT_DIMS + LEXICAL_DIMS + CHAR_DIMS  # 384-dim vector


def _stable_bucket(key: str, buckets: int) -> tuple[int, float]:
    digest = hashlib.blake2b(key.encode("utf-8"), digest_size=8).digest()
    val = int.from_bytes(digest, "little")
    idx = val % buckets
    sign = 1.0 if ((val >> 16) & 1) == 0 else -1.0
    return idx, sign


def ticket_document_text(ticket: Ticket) -> str:
    """Format a resolved ticket into the canonical text used for embedding."""
    resolution = ticket.resolution or ""
    return (
        f"Title: {ticket.title}\n"
        f"Category: {ticket.category}\n"
        f"Description: {ticket.description}\n"
        f"Resolution: {resolution}"
    )


def compute_content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class LocalSemanticEmbedder:
    """Deterministic 384-dim hybrid semantic + subword embedder for offline parity."""

    provider_name = "local-hybrid-384d"

    def embed_text(self, text: str) -> np.ndarray:
        vec = np.zeros(TOTAL_DIMS, dtype=np.float32)
        lowered = text.lower()
        tokens = TOKEN_RE.findall(lowered)

        # 1. Semantic concept group activations (first CONCEPT_DIMS)
        concept_names = list(CONCEPT_GROUPS.keys())
        token_set = set(tokens)
        for group_idx, group_name in enumerate(concept_names):
            keywords = CONCEPT_GROUPS[group_name]
            hits = sum(1 for kw in keywords if kw in token_set or kw in lowered)
            if hits > 0:
                weight = math.log1p(hits) * 2.2
                # Spread across 4 deterministic dims per concept cluster
                for sub in range(4):
                    dim = (group_idx * 4 + sub) % CONCEPT_DIMS
                    vec[dim] += weight

        # 2. Unigram and bigram lexical features
        for pos, tok in enumerate(tokens):
            idx, sign = _stable_bucket(f"w:{tok}", LEXICAL_DIMS)
            # Slightly emphasize title/earlier tokens
            boost = 1.35 if pos < 12 else 1.0
            vec[CONCEPT_DIMS + idx] += sign * boost

        for i in range(len(tokens) - 1):
            bg = f"{tokens[i]}_{tokens[i + 1]}"
            idx, sign = _stable_bucket(f"bg:{bg}", LEXICAL_DIMS)
            vec[CONCEPT_DIMS + idx] += sign * 0.9

        # 3. Character 4-gram subword robustness (handles typos & error codes)
        compact = re.sub(r"\s+", " ", lowered).strip()
        for i in range(max(0, len(compact) - 3)):
            gram = compact[i : i + 4]
            idx, sign = _stable_bucket(f"ch:{gram}", CHAR_DIMS)
            vec[CONCEPT_DIMS + LEXICAL_DIMS + idx] += sign * 0.4

        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec /= norm
        return vec


class OpenAIEmbeddingAdapter:
    """Optional OpenAI embedding adapter activated only when OPENAI_API_KEY is set."""

    provider_name = "openai-text-embedding-3-small"

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key
        self._fallback = LocalSemanticEmbedder()

    async def embed_text(self, text: str) -> tuple[np.ndarray, str]:
        url = "https://api.openai.com/v1/embeddings"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        payload = {"model": "text-embedding-3-small", "input": text}
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                raw = resp.json()["data"][0]["embedding"]
                arr = np.asarray(raw, dtype=np.float32)
                norm = float(np.linalg.norm(arr))
                if norm > 0:
                    arr /= norm
                return arr, self.provider_name
        except Exception:
            return self._fallback.embed_text(text), self._fallback.provider_name


@dataclass(frozen=True)
class IndexedTicketRecord:
    ticket_id: int
    title: str
    category: str
    status: str
    resolution: str


class VectorKnowledgeBase:
    """Persistent SQLite-backed vector index with in-memory NumPy matrix search."""

    def __init__(self) -> None:
        self._local_embedder = LocalSemanticEmbedder()
        self._records: list[IndexedTicketRecord] = []
        self._matrix: np.ndarray | None = None
        self._provider: str = self._local_embedder.provider_name

    @property
    def provider_name(self) -> str:
        return self._provider

    @property
    def indexed_count(self) -> int:
        return len(self._records)

    async def _embed(self, text: str) -> tuple[np.ndarray, str]:
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if api_key:
            adapter = OpenAIEmbeddingAdapter(api_key)
            return await adapter.embed_text(text)
        return self._local_embedder.embed_text(text), self._local_embedder.provider_name

    async def sync_resolved_tickets(self, db: AsyncSession, force: bool = False) -> int:
        """Ensure all resolved/closed tickets with resolutions are embedded and cached."""
        ticket_rows = (
            await db.execute(
                select(Ticket)
                .where(Ticket.status.in_(("resolved", "closed")))
                .order_by(Ticket.id.asc())
            )
        ).scalars().all()

        existing_rows = (await db.execute(select(TicketEmbedding))).scalars().all()
        existing_map = {row.ticket_id: row for row in existing_rows}

        records: list[IndexedTicketRecord] = []
        vectors: list[np.ndarray] = []
        dirty = False

        for ticket in ticket_rows:
            if not ticket.resolution:
                continue
            doc_text = ticket_document_text(ticket)
            content_hash = compute_content_hash(doc_text)
            cached = existing_map.get(ticket.id)

            if (
                not force
                and cached is not None
                and cached.content_hash == content_hash
            ):
                vec = np.asarray(json.loads(cached.embedding_json), dtype=np.float32)
                provider = cached.provider
            else:
                vec, provider = await self._embed(doc_text)
                vec_json = json.dumps([round(float(x), 6) for x in vec.tolist()])
                if cached is None:
                    db.add(
                        TicketEmbedding(
                            ticket_id=ticket.id,
                            content_hash=content_hash,
                            embedding_json=vec_json,
                            provider=provider,
                        )
                    )
                else:
                    cached.content_hash = content_hash
                    cached.embedding_json = vec_json
                    cached.provider = provider
                dirty = True

            self._provider = provider
            records.append(
                IndexedTicketRecord(
                    ticket_id=ticket.id,
                    title=ticket.title,
                    category=ticket.category,
                    status=ticket.status,
                    resolution=ticket.resolution,
                )
            )
            vectors.append(vec)

        if dirty:
            await db.commit()

        self._records = records
        self._matrix = np.vstack(vectors) if vectors else None
        return len(self._records)

    async def search_similar(
        self,
        db: AsyncSession,
        query: str,
        top_k: int = 3,
        exclude_ticket_id: int | None = None,
    ) -> list[dict[str, object]]:
        """Return top-k resolved tickets ranked by cosine similarity."""
        if self._matrix is None or len(self._records) == 0:
            await self.sync_resolved_tickets(db, force=False)

        if self._matrix is None or len(self._records) == 0:
            return []

        q_vec, _ = await self._embed(query)
        if q_vec.shape[0] != self._matrix.shape[1]:
            await self.sync_resolved_tickets(db, force=True)
            if self._matrix is None:
                return []

        # Batched matrix multiplication gives exact cosine similarity on unit vectors
        raw_scores: Sequence[float] = (self._matrix @ q_vec).tolist()
        ranked: list[tuple[float, IndexedTicketRecord]] = []
        for score, record in zip(raw_scores, self._records):
            if exclude_ticket_id is not None and record.ticket_id == exclude_ticket_id:
                continue
            clamped = max(0.0, min(1.0, float(score)))
            ranked.append((clamped, record))

        ranked.sort(key=lambda item: item[0], reverse=True)
        results: list[dict[str, object]] = []
        for score, record in ranked[:top_k]:
            results.append(
                {
                    "ticket_id": record.ticket_id,
                    "title": record.title,
                    "category": record.category,
                    "status": record.status,
                    "resolution": record.resolution,
                    "similarity_score": round(score, 4),
                }
            )
        return results


knowledge_base = VectorKnowledgeBase()
