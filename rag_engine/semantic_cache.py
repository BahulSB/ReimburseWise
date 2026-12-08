from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import math
from typing import Any
from sqlalchemy import text
from sqlalchemy.engine import Connection


@dataclass
class SemanticCacheHit:
    cache_id: int
    answer: str
    citations: list[dict[str, Any]]
    similarity: float
    route_taken: str = "semantic_cache_hit"
    c_llm: float = 0.0


class RoleScopedSemanticCache:
    SIMILARITY_THRESHOLD = 0.94
    TTL_HOURS = 24

    def __init__(self, threshold: float = SIMILARITY_THRESHOLD) -> None:
        self.threshold = threshold

    @staticmethod
    def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
        if len(vec_a) != len(vec_b) or not vec_a:
            return 0.0
        dot = sum(a * b for a, b in zip(vec_a, vec_b))
        norm_a = math.sqrt(sum(a * a for a in vec_a))
        norm_b = math.sqrt(sum(b * b for b in vec_b))
        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0
        return dot / (norm_a * norm_b)

    @staticmethod
    def _parse_vector(raw_vec: Any) -> list[float]:
        if isinstance(raw_vec, list):
            return [float(x) for x in raw_vec]
        if isinstance(raw_vec, str):
            stripped = raw_vec.strip().lstrip("[").rstrip("]")
            if not stripped:
                return []
            return [float(x) for x in stripped.split(",")]
        return list(raw_vec)

    def lookup(
        self,
        conn: Connection,
        query_embedding: list[float],
        role_tier: str,
        active_policy_hash: str,
    ) -> SemanticCacheHit | None:
        sql = text(
            """
            SELECT id, query_embedding, answer, citations_json
            FROM semantic_cache
            WHERE role_tier = :role_tier
              AND policy_version_hash = :active_hash
              AND expires_at > NOW()
            """
        )
        rows = conn.execute(
            sql,
            {
                "role_tier": role_tier,
                "active_hash": active_policy_hash,
            },
        ).fetchall()

        best_hit: SemanticCacheHit | None = None
        best_sim = -1.0

        for row in rows:
            candidate_vec = self._parse_vector(row.query_embedding)
            sim = self._cosine_similarity(query_embedding, candidate_vec)
            if sim >= self.threshold and sim > best_sim:
                best_sim = sim
                citations = (
                    row.citations_json
                    if isinstance(row.citations_json, list)
                    else json.loads(row.citations_json or "[]")
                )
                best_hit = SemanticCacheHit(
                    cache_id=int(row.id),
                    answer=str(row.answer),
                    citations=citations,
                    similarity=sim,
                )

        return best_hit

    def store(
        self,
        conn: Connection,
        query_text: str,
        query_embedding: list[float],
        answer: str,
        citations: list[dict[str, Any]],
        role_tier: str,
        active_policy_hash: str,
    ) -> None:
        expires_at = datetime.now(timezone.utc) + timedelta(hours=self.TTL_HOURS)
        vec_literal = "[" + ",".join(f"{x:.8f}" for x in query_embedding) + "]"
        sql = text(
            """
            INSERT INTO semantic_cache (
                role_tier,
                policy_version_hash,
                query_text,
                query_embedding,
                answer,
                citations_json,
                expires_at
            )
            VALUES (
                :role_tier,
                :active_hash,
                :query_text,
                CAST(:query_embedding AS vector),
                :answer,
                CAST(:citations_json AS jsonb),
                :expires_at
            )
            """
        )
        conn.execute(
            sql,
            {
                "role_tier": role_tier,
                "active_hash": active_policy_hash,
                "query_text": query_text,
                "query_embedding": vec_literal,
                "answer": answer,
                "citations_json": json.dumps(citations),
                "expires_at": expires_at,
            },
        )
