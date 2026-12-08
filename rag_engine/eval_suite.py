from __future__ import annotations

from dataclasses import dataclass, field
import json
import math
from pathlib import Path
import re
import time
from typing import Any
from rag_engine.generator import TieredGroundedGenerator
from rag_engine.models import LocalEmbeddingAndRerankModels
from rag_engine.retriever import RetrievedChunk, RoleFilteredHybridRetriever
from rag_engine.rewriter import QueryRewriter
from rag_engine.semantic_cache import RoleScopedSemanticCache


USD_TO_INR = 86.5

MODEL_RATES_USD_PER_M = {
    "gemini-2.5-pro": {"input": 1.25, "output": 10.00},
    "gemini-2.5-flash": {"input": 0.30, "output": 2.50},
}


@dataclass
class EvalCostMeter:
    llm_inr: float = 0.0
    embed_inr: float = 0.0
    vectordb_inr: float = 0.004
    retrieval_inr: float = 0.003
    rerank_inr: float = 0.0
    context_inr: float = 0.0
    ingestion_inr: float = 0.002
    infra_inr: float = 0.004

    def log_embeddings(self, token_count: int, model_name: str) -> None:
        self.embed_inr += (token_count / 1_000_000.0) * 0.02 * USD_TO_INR

    def log_rerank(self, pair_count: int, model_name: str) -> None:
        self.rerank_inr += pair_count * 0.0008

    def log_retrieval(self, chunks_fetched: int, pruned_tokens: int) -> None:
        self.vectordb_inr += chunks_fetched * 0.0005

    def log_llm_tokens(
        self,
        model_name: str,
        input_tokens: int,
        output_tokens: int,
        stage: str = "llm_inference",
    ) -> None:
        rates = MODEL_RATES_USD_PER_M.get(model_name, MODEL_RATES_USD_PER_M["gemini-2.5-flash"])
        cost_usd = (
            (input_tokens / 1_000_000.0) * rates["input"]
            + (output_tokens / 1_000_000.0) * rates["output"]
        )
        cost_inr = cost_usd * USD_TO_INR
        if stage == "context_processing":
            self.context_inr += cost_inr
        else:
            self.llm_inr += cost_inr

    def simulate_llm_cost(
        self,
        model_name: str,
        prompt_text: str,
        output_words: int = 65,
        stage: str = "llm_inference",
    ) -> None:
        est_in_tokens = max(40, int(len(prompt_text.split()) * 1.35))
        est_out_tokens = int(output_words * 1.35)
        self.log_llm_tokens(model_name, est_in_tokens, est_out_tokens, stage=stage)

    @property
    def total_inr(self) -> float:
        return round(
            self.llm_inr
            + self.embed_inr
            + self.vectordb_inr
            + self.retrieval_inr
            + self.rerank_inr
            + self.context_inr
            + self.ingestion_inr
            + self.infra_inr,
            4,
        )


@dataclass
class AblationConfig:
    code: str
    label: str
    use_reranker: bool
    use_tiered_router: bool
    use_rewriter_and_pruning: bool
    use_semantic_cache: bool


ABLATION_LADDER = [
    AblationConfig("B0", "Baseline (Pro + Top-12 + Raw History)", False, False, False, False),
    AblationConfig("B1", "+ Hybrid RRF + Rerank Top-3 + Gate", True, False, False, False),
    AblationConfig("B2", "+ Tiered Flash/Pro Complexity Router", True, True, False, False),
    AblationConfig("B3", "+ Slot Rewriter + Sentence Pruning", True, True, True, False),
    AblationConfig("B4", "+ Role-Scoped Semantic Cache (Full)", True, True, True, True),
]


@dataclass
class MemoryCacheEntry:
    role_tier: str
    policy_version: str
    embedding: list[float]
    answer: str
    citations: list[dict[str, str]]


@dataclass
class VariantStats:
    code: str
    label: str
    costs: list[float] = field(default_factory=list)
    latencies_ms: list[float] = field(default_factory=list)
    citation_hits: int = 0
    recall_hits: int = 0
    cache_hits: int = 0
    total_turns: int = 0


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def _in_memory_hybrid_search(
    policies: list[dict[str, Any]],
    policy_vecs: dict[str, list[float]],
    query: str,
    query_vec: list[float],
    role_tier: str,
    top_k: int,
) -> list[dict[str, Any]]:
    allowed = [p for p in policies if role_tier in p["allowed_roles"]]
    if not allowed:
        return []

    vec_scored: list[tuple[float, dict[str, Any]]] = []
    kw_scored: list[tuple[int, dict[str, Any]]] = []
    q_terms = _tokenize(query)

    for p in allowed:
        p_vec = policy_vecs[p["chunk_id"]]
        sim = RoleScopedSemanticCache._cosine_similarity(query_vec, p_vec)
        vec_scored.append((sim, p))
        overlap = len(q_terms & _tokenize(p["content"]))
        kw_scored.append((overlap, p))

    vec_scored.sort(key=lambda x: x[0], reverse=True)
    kw_scored.sort(key=lambda x: x[0], reverse=True)

    vec_ranks = {item[1]["chunk_id"]: idx + 1 for idx, item in enumerate(vec_scored)}
    kw_ranks = {
        item[1]["chunk_id"]: idx + 1
        for idx, item in enumerate(kw_scored)
        if item[0] > 0
    }

    fused: list[tuple[float, dict[str, Any]]] = []
    for p in allowed:
        cid = p["chunk_id"]
        rrf = 1.0 / (60 + vec_ranks[cid])
        if cid in kw_ranks:
            rrf += 1.0 / (60 + kw_ranks[cid])
        fused.append((rrf, p))

    fused.sort(key=lambda x: x[0], reverse=True)
    return [{"rrf": rrf, **p} for rrf, p in fused[:top_k]]


def run_ablation_benchmark(dataset_path: Path, export_path: Path) -> dict[str, Any]:
    raw = json.loads(dataset_path.read_text(encoding="utf-8"))
    policy_version = raw["policy_version"]
    policies = raw["policies"]
    test_cases = raw["test_cases"]

    models = LocalEmbeddingAndRerankModels()
    rewriter = QueryRewriter()
    generator = TieredGroundedGenerator()

    passage_texts = [p["content"] for p in policies]
    passage_vecs = models.embed_passages(passage_texts)
    policy_vec_map = {p["chunk_id"]: v for p, v in zip(policies, passage_vecs)}

    summary_rows: list[VariantStats] = []

    for cfg in ABLATION_LADDER:
        stats = VariantStats(code=cfg.code, label=cfg.label)
        cache_store: list[MemoryCacheEntry] = []
        session_slots: dict[str, dict[str, Any]] = {}
        session_summaries: dict[str, str] = {}
        session_raw_history: dict[str, list[dict[str, str]]] = {}

        for tc in test_cases:
            t0 = time.perf_counter()
            meter = EvalCostMeter()
            sid = tc["session_id"]
            role = tc["role_tier"]
            raw_query = tc["query"]

            history = session_raw_history.setdefault(sid, [])
            history.append({"role": "user", "text": raw_query})

            if cfg.use_rewriter_and_pruning:
                rw = rewriter.rewrite(
                    query=raw_query,
                    role_tier=role,
                    slots_json=session_slots.get(sid, {}),
                    rolling_summary=session_summaries.get(sid, ""),
                    cost_meter=meter,
                )
                if rewriter.client is None:
                    meter.simulate_llm_cost(
                        "gemini-2.5-flash",
                        f"{session_summaries.get(sid, '')} {raw_query}",
                        output_words=28,
                        stage="context_processing",
                    )
                effective_query = rw.standalone_query
                session_slots[sid] = rw.slots_json
                session_summaries[sid] = rw.rolling_summary
            else:
                effective_query = raw_query

            q_embed = models.embed_query(effective_query, cost_meter=meter)

            cache_hit_entry: MemoryCacheEntry | None = None
            if cfg.use_semantic_cache:
                best_sim = -1.0
                for entry in cache_store:
                    if entry.role_tier == role and entry.policy_version == policy_version:
                        sim = RoleScopedSemanticCache._cosine_similarity(
                            q_embed.vector, entry.embedding
                        )
                        if sim >= RoleScopedSemanticCache.SIMILARITY_THRESHOLD and sim > best_sim:
                            best_sim = sim
                            cache_hit_entry = entry

            if cache_hit_entry is not None:
                stats.cache_hits += 1
                cited_ids = {c["clause_id"] for c in cache_hit_entry.citations}
                escalated = False
                retrieved_clause_ids = cited_ids
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
            else:
                top_k = 6 if cfg.use_reranker else 12
                candidates = _in_memory_hybrid_search(
                    policies=policies,
                    policy_vecs=policy_vec_map,
                    query=effective_query,
                    query_vec=q_embed.vector,
                    role_tier=role,
                    top_k=top_k,
                )
                meter.log_retrieval(chunks_fetched=len(candidates), pruned_tokens=0)

                if cfg.use_reranker and candidates:
                    rerank_res = models.rerank(
                        query=effective_query,
                        passages=[c["content"] for c in candidates],
                        top_n=3,
                        cost_meter=meter,
                    )
                    selected: list[RetrievedChunk] = []
                    for idx, score in zip(rerank_res.ranked_indices, rerank_res.scores):
                        item = candidates[idx]
                        text_body = item["content"]
                        if cfg.use_rewriter_and_pruning:
                            text_body = RoleFilteredHybridRetriever._trim_to_relevant_sentences(
                                effective_query, text_body, max_sentences=2
                            )
                        selected.append(
                            RetrievedChunk(
                                chunk_id=item["chunk_id"],
                                policy_id=item["policy_id"],
                                section=item["section"],
                                clause_id=item["clause_id"],
                                content=text_body,
                                rrf_score=item["rrf"],
                                rerank_score=score,
                            )
                        )
                    top_conf = selected[0].rerank_score if selected else 0.0
                    escalated = top_conf < RoleFilteredHybridRetriever.CONFIDENCE_THRESHOLD
                else:
                    selected = [
                        RetrievedChunk(
                            chunk_id=item["chunk_id"],
                            policy_id=item["policy_id"],
                            section=item["section"],
                            clause_id=item["clause_id"],
                            content=item["content"],
                            rrf_score=item["rrf"],
                            rerank_score=min(1.0, item["rrf"] * 30.0),
                        )
                        for item in candidates
                    ]
                    escalated = False

                retrieved_clause_ids = {c.clause_id for c in selected[:3]}

                if escalated:
                    cited_ids = set()
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                else:
                    gen_mode = "optimized_b4" if cfg.use_tiered_router else "baseline_b0"
                    gen_res = generator.generate(
                        query=effective_query,
                        role_tier=role,
                        chunks=selected,
                        rolling_summary=session_summaries.get(sid, ""),
                        raw_history=history if not cfg.use_rewriter_and_pruning else None,
                        pipeline_mode=gen_mode,
                        cost_meter=meter,
                    )
                    if generator.client is None:
                        context_blob = " ".join(c.content for c in selected)
                        hist_blob = (
                            " ".join(h["text"] for h in history)
                            if not cfg.use_rewriter_and_pruning
                            else session_summaries.get(sid, "")
                        )
                        meter.simulate_llm_cost(
                            gen_res.model_used,
                            f"{effective_query} {context_blob} {hist_blob}",
                            output_words=75,
                            stage="llm_inference",
                        )
                        simulated_network_ms = 620.0 if gen_res.model_used == "gemini-2.5-pro" else 175.0
                    else:
                        simulated_network_ms = 0.0

                    cited_ids = {c["clause_id"] for c in gen_res.citations}
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0 + simulated_network_ms

                    if cfg.use_semantic_cache:
                        cache_store.append(
                            MemoryCacheEntry(
                                role_tier=role,
                                policy_version=policy_version,
                                embedding=q_embed.vector,
                                answer=gen_res.answer,
                                citations=gen_res.citations,
                            )
                        )

            expected_clause = tc["expected_clause_id"]
            expected_esc = tc["expected_escalate"]

            if expected_esc:
                if escalated:
                    stats.citation_hits += 1
                    stats.recall_hits += 1
            else:
                if not escalated and expected_clause in cited_ids:
                    stats.citation_hits += 1
                if expected_clause in retrieved_clause_ids:
                    stats.recall_hits += 1

            stats.costs.append(meter.total_inr)
            stats.latencies_ms.append(round(elapsed_ms, 1))
            stats.total_turns += 1

        summary_rows.append(stats)

    print("\n=== ReimburseWise 5-Stage FinOps Ablation Benchmark (n=25) ===\n")
    header = "| Variant | Configuration | Avg Cost/Turn (INR) | Citation Acc (%) | Recall@3 (%) | Cache Hit (%) | p95 Latency (ms) |"
    sep = "| :--- | :--- | :---: | :---: | :---: | :---: | :---: |"
    print(header)
    print(sep)

    exported_variants: dict[str, Any] = {}

    for s in summary_rows:
        avg_cost = sum(s.costs) / max(1, s.total_turns)
        cit_acc = (s.citation_hits / max(1, s.total_turns)) * 100.0
        rec_at_3 = (s.recall_hits / max(1, s.total_turns)) * 100.0
        cache_pct = (s.cache_hits / max(1, s.total_turns)) * 100.0
        sorted_lat = sorted(s.latencies_ms)
        p95_idx = min(len(sorted_lat) - 1, math.ceil(0.95 * len(sorted_lat)) - 1)
        p95_lat = int(round(sorted_lat[p95_idx]))
        avg_lat = int(round(sum(s.latencies_ms) / max(1, s.total_turns)))

        print(
            f"| **{s.code}** | {s.label} | Rs. {avg_cost:.3f} | {cit_acc:.1f}% | {rec_at_3:.1f}% | {cache_pct:.1f}% | {p95_lat} ms |"
        )

        exported_variants[s.code] = {
            "variant": s.code,
            "label": f"{s.code} ({s.label})",
            "avg_cost_per_turn_inr": round(avg_cost, 3),
            "cache_hit_rate_pct": round(cache_pct, 1),
            "citation_accuracy_pct": round(cit_acc, 1),
            "recall_at_3_pct": round(rec_at_3, 1),
            "avg_latency_ms": avg_lat,
            "p95_latency_ms": p95_lat,
        }

    payload = {
        "policy_version": policy_version,
        "total_eval_turns": len(test_cases),
        "variants": {
            "B0": exported_variants["B0"],
            "B4": exported_variants["B4"],
            "all_stages": exported_variants,
        },
    }
    export_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"\nExported ablation metrics to {export_path}")
    return payload


if __name__ == "__main__":
    base_dir = Path(__file__).resolve().parent
    run_ablation_benchmark(
        dataset_path=base_dir / "golden_eval.json",
        export_path=base_dir / "ablation_results.json",
    )
