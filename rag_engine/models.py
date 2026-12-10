from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, Sequence
import numpy as np
from sentence_transformers import CrossEncoder, SentenceTransformer


class CostMeterProtocol(Protocol):
    def log_embeddings(self, token_count: int, model_name: str) -> None: ...
    def log_rerank(self, pair_count: int, model_name: str) -> None: ...


@dataclass
class EmbeddingResult:
    vector: list[float]
    token_count: int


@dataclass
class RerankResult:
    ranked_indices: list[int]
    scores: list[float]
    pair_count: int


class LocalEmbeddingAndRerankModels:
    EMBED_MODEL_NAME = "BAAI/bge-small-en-v1.5"
    RERANK_MODEL_NAME = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    def __init__(self, device: str | None = None) -> None:
        self.embedder = SentenceTransformer(self.EMBED_MODEL_NAME, device=device)
        self.reranker = CrossEncoder(self.RERANK_MODEL_NAME, device=device)

    def _count_tokens(self, texts: Sequence[str]) -> int:
        tokenizer = self.embedder.tokenizer
        total = 0
        for text in texts:
            encoded = tokenizer(text, truncation=False, add_special_tokens=True)
            total += len(encoded["input_ids"])
        return total

    def embed_query(
        self,
        query: str,
        cost_meter: CostMeterProtocol | None = None,
    ) -> EmbeddingResult:
        prefixed = f"Represent this sentence for searching relevant passages: {query}"
        token_count = self._count_tokens([prefixed])
        vec = self.embedder.encode(
            prefixed,
            normalize_embeddings=True,
            convert_to_numpy=True,
        )
        if cost_meter is not None:
            cost_meter.log_embeddings(token_count=token_count, model_name=self.EMBED_MODEL_NAME)
        return EmbeddingResult(vector=vec.astype(np.float32).tolist(), token_count=token_count)

    def embed_passages(
        self,
        passages: Sequence[str],
        cost_meter: CostMeterProtocol | None = None,
    ) -> list[list[float]]:
        if not passages:
            return []
        token_count = self._count_tokens(passages)
        vecs = self.embedder.encode(
            list(passages),
            normalize_embeddings=True,
            convert_to_numpy=True,
        )
        if cost_meter is not None:
            cost_meter.log_embeddings(token_count=token_count, model_name=self.EMBED_MODEL_NAME)
        return [v.astype(np.float32).tolist() for v in vecs]

    def rerank(
        self,
        query: str,
        passages: Sequence[str],
        top_n: int = 3,
        cost_meter: CostMeterProtocol | None = None,
    ) -> RerankResult:
        if not passages:
            return RerankResult(ranked_indices=[], scores=[], pair_count=0)
        pairs = [(query, p) for p in passages]
        pair_count = len(pairs)
        raw_scores = self.reranker.predict(pairs, convert_to_numpy=True)
        probs = 1.0 / (1.0 + np.exp(-raw_scores))
        order = np.argsort(-probs)[:top_n]
        ranked_indices = [int(i) for i in order]
        scores = [float(probs[i]) for i in order]
        if cost_meter is not None:
            cost_meter.log_rerank(pair_count=pair_count, model_name=self.RERANK_MODEL_NAME)
        return RerankResult(
            ranked_indices=ranked_indices,
            scores=scores,
            pair_count=pair_count,
        )
