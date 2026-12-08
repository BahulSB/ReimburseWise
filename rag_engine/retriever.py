from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Protocol
from sqlalchemy import text
from sqlalchemy.engine import Connection
from rag_engine.models import LocalEmbeddingAndRerankModels


class RetrieverCostMeterProtocol(Protocol):
    def log_embeddings(self, token_count: int, model_name: str) -> None: ...
    def log_rerank(self, pair_count: int, model_name: str) -> None: ...
    def log_retrieval(self, chunks_fetched: int, pruned_tokens: int) -> None: ...


@dataclass
class RetrievedChunk:
    chunk_id: str
    policy_id: str
    section: str
    clause_id: str
    content: str
    rrf_score: float
    rerank_score: float


@dataclass
class RetrievalOutcome:
    chunks: list[RetrievedChunk]
    top_confidence: float
    escalate_to_hr: bool


class RoleFilteredHybridRetriever:
    CONFIDENCE_THRESHOLD = 0.35
    RRF_K = 60

    def __init__(self, models: LocalEmbeddingAndRerankModels) -> None:
        self.models = models

    @staticmethod
    def _trim_to_relevant_sentences(query: str, passage: str, max_sentences: int = 2) -> str:
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", passage.strip()) if s.strip()]
        if len(sentences) <= max_sentences:
            return passage.strip()
        q_terms = set(re.findall(r"[a-z0-9]+", query.lower()))
        scored: list[tuple[int, int, str]] = []
        for idx, sent in enumerate(sentences):
            s_terms = set(re.findall(r"[a-z0-9]+", sent.lower()))
            overlap = len(q_terms & s_terms)
            scored.append((overlap, -idx, sent))
        scored.sort(reverse=True)
        chosen = sorted(scored[:max_sentences], key=lambda item: -item[1])
        return " ".join(item[2] for item in chosen)

    def retrieve(
        self,
        conn: Connection,
        query: str,
        query_embedding: list[float],
        role_tier: str,
        pipeline_mode: str = "optimized_b4",
        cost_meter: RetrieverCostMeterProtocol | None = None,
    ) -> RetrievalOutcome:
        is_baseline = pipeline_mode == "baseline_b0"
        candidate_k = 12 if is_baseline else 6
        vec_literal = "[" + ",".join(f"{x:.8f}" for x in query_embedding) + "]"

        sql = text(
            """
            WITH vec_candidates AS (
                SELECT
                    id,
                    policy_id,
                    section,
                    clause_id,
                    content,
                    ROW_NUMBER() OVER (ORDER BY embedding <=> CAST(:q_vec AS vector)) AS vec_rank
                FROM policy_chunks
                WHERE :role_tier = ANY(allowed_roles)
                ORDER BY embedding <=> CAST(:q_vec AS vector)
                LIMIT :pool_k
            ),
            kw_candidates AS (
                SELECT
                    id,
                    policy_id,
                    section,
                    clause_id,
                    content,
                    ROW_NUMBER() OVER (
                        ORDER BY ts_rank_cd(
                            to_tsvector('english', content),
                            plainto_tsquery('english', :q_text)
                        ) DESC
                    ) AS kw_rank
                FROM policy_chunks
                WHERE :role_tier = ANY(allowed_roles)
                  AND to_tsvector('english', content) @@ plainto_tsquery('english', :q_text)
                LIMIT :pool_k
            ),
            fused AS (
                SELECT
                    COALESCE(v.id, k.id) AS id,
                    COALESCE(v.policy_id, k.policy_id) AS policy_id,
                    COALESCE(v.section, k.section) AS section,
                    COALESCE(v.clause_id, k.clause_id) AS clause_id,
                    COALESCE(v.content, k.content) AS content,
                    COALESCE(1.0 / (:rrf_k + v.vec_rank), 0.0) +
                    COALESCE(1.0 / (:rrf_k + k.kw_rank), 0.0) AS rrf_score
                FROM vec_candidates v
                FULL OUTER JOIN kw_candidates k ON v.id = k.id
            )
            SELECT id, policy_id, section, clause_id, content, rrf_score
            FROM fused
            ORDER BY rrf_score DESC
            LIMIT :candidate_k
            """
        )

        rows = conn.execute(
            sql,
            {
                "q_vec": vec_literal,
                "q_text": query,
                "role_tier": role_tier,
                "pool_k": candidate_k * 2,
                "rrf_k": self.RRF_K,
                "candidate_k": candidate_k,
            },
        ).fetchall()

        if not rows:
            if cost_meter is not None:
                cost_meter.log_retrieval(chunks_fetched=0, pruned_tokens=0)
            return RetrievalOutcome(chunks=[], top_confidence=0.0, escalate_to_hr=True)

        if is_baseline:
            chunks = [
                RetrievedChunk(
                    chunk_id=str(r.id),
                    policy_id=str(r.policy_id),
                    section=str(r.section),
                    clause_id=str(r.clause_id),
                    content=str(r.content),
                    rrf_score=float(r.rrf_score),
                    rerank_score=min(1.0, float(r.rrf_score) * 30.0),
                )
                for r in rows
            ]
            if cost_meter is not None:
                cost_meter.log_retrieval(chunks_fetched=len(chunks), pruned_tokens=0)
            top_conf = chunks[0].rerank_score if chunks else 0.0
            return RetrievalOutcome(
                chunks=chunks,
                top_confidence=top_conf,
                escalate_to_hr=top_conf < self.CONFIDENCE_THRESHOLD,
            )

        passages = [str(r.content) for r in rows]
        rerank_res = self.models.rerank(
            query=query,
            passages=passages,
            top_n=3,
            cost_meter=cost_meter,
        )

        selected_chunks: list[RetrievedChunk] = []
        pruned_tokens = 0

        for idx, score in zip(rerank_res.ranked_indices, rerank_res.scores):
            row = rows[idx]
            raw_content = str(row.content)
            trimmed_content = self._trim_to_relevant_sentences(query, raw_content, max_sentences=2)
            pruned_tokens += max(0, len(raw_content.split()) - len(trimmed_content.split()))
            selected_chunks.append(
                RetrievedChunk(
                    chunk_id=str(row.id),
                    policy_id=str(row.policy_id),
                    section=str(row.section),
                    clause_id=str(row.clause_id),
                    content=trimmed_content,
                    rrf_score=float(row.rrf_score),
                    rerank_score=score,
                )
            )

        if cost_meter is not None:
            cost_meter.log_retrieval(chunks_fetched=len(rows), pruned_tokens=pruned_tokens)

        top_confidence = selected_chunks[0].rerank_score if selected_chunks else 0.0
        escalate = top_confidence < self.CONFIDENCE_THRESHOLD

        return RetrievalOutcome(
            chunks=selected_chunks,
            top_confidence=top_confidence,
            escalate_to_hr=escalate,
        )
