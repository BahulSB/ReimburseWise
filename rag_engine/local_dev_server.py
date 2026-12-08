from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Any
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from rag_engine import (
    LocalEmbeddingAndRerankModels,
    QueryRewriter,
    RoleFilteredHybridRetriever,
    RoleScopedSemanticCache,
    TieredGroundedGenerator,
)
from rag_engine.eval_suite import EvalCostMeter, _in_memory_hybrid_search
from rag_engine.retriever import RetrievedChunk

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).resolve().parent
DATASET = json.loads((BASE_DIR / "golden_eval.json").read_text(encoding="utf-8"))
MODELS = LocalEmbeddingAndRerankModels()
REWRITER = QueryRewriter()
GENERATOR = TieredGroundedGenerator()
POLICY_VECS = {
    p["chunk_id"]: v
    for p, v in zip(
        DATASET["policies"],
        MODELS.embed_passages([p["content"] for p in DATASET["policies"]]),
    )
}
SESSIONS: dict[str, dict[str, Any]] = {}
CACHE: list[dict[str, Any]] = []


class ChatReq(BaseModel):
    session_id: str = "local-session"
    role_tier: str = "Full-Time"
    message: str
    pipeline_mode: str = "optimized_b4"


@app.post("/api/chat")
def chat(req: ChatReq) -> dict[str, Any]:
    t0 = time.perf_counter()
    meter = EvalCostMeter()
    sess = SESSIONS.setdefault(req.session_id, {"slots": {}, "summary": ""})

    rw = REWRITER.rewrite(req.message, req.role_tier, sess["slots"], sess["summary"], meter)
    sess["slots"] = rw.slots_json
    sess["summary"] = rw.rolling_summary

    q_vec = MODELS.embed_query(rw.standalone_query, meter).vector

    if req.pipeline_mode == "optimized_b4":
        for item in CACHE:
            if item["role_tier"] == req.role_tier:
                sim = RoleScopedSemanticCache._cosine_similarity(q_vec, item["vec"])
                if sim >= 0.89:
                    ms = int((time.perf_counter() - t0) * 1000)
                    return {
                        "answer": item["answer"],
                        "citations": item["citations"],
                        "route_taken": "semantic_cache_hit",
                        "model_used": "cache",
                        "escalate_to_hr": False,
                        "standalone_query": rw.standalone_query,
                        "slots_json": rw.slots_json,
                        "rolling_summary": rw.rolling_summary,
                        "latency_ms": ms,
                        "cost_breakdown": {
                            "c_llm": 0.0,
                            "c_embed": round(meter.embed_inr, 4),
                            "c_vectordb": 0.001,
                            "c_retrieval": 0.001,
                            "c_rerank": 0.0,
                            "c_context": 0.0,
                            "c_ingestion": 0.0,
                            "c_infra": 0.002,
                            "total_inr": round(meter.embed_inr + 0.004, 4),
                        },
                    }

    top_k = 12 if req.pipeline_mode == "baseline_b0" else 6
    cands = _in_memory_hybrid_search(
        DATASET["policies"], POLICY_VECS, rw.standalone_query, q_vec, req.role_tier, top_k
    )
    rr = MODELS.rerank(rw.standalone_query, [c["content"] for c in cands], top_n=3, cost_meter=meter)
    selected = [
        RetrievedChunk(
            chunk_id=cands[i]["chunk_id"],
            policy_id=cands[i]["policy_id"],
            section=cands[i]["section"],
            clause_id=cands[i]["clause_id"],
            content=cands[i]["content"],
            rrf_score=cands[i]["rrf"],
            rerank_score=sc,
        )
        for i, sc in zip(rr.ranked_indices, rr.scores)
    ]
    top_conf = selected[0].rerank_score if selected else 0.0
    if top_conf < RoleFilteredHybridRetriever.CONFIDENCE_THRESHOLD:
        ms = int((time.perf_counter() - t0) * 1000)
        return {
            "answer": f"No approved policy covers this request for {req.role_tier} employees (confidence {top_conf:.2f} < 0.35). Escalating to HR Finance.",
            "citations": [],
            "route_taken": "hr_escalation",
            "model_used": "none",
            "escalate_to_hr": True,
            "standalone_query": rw.standalone_query,
            "slots_json": rw.slots_json,
            "rolling_summary": rw.rolling_summary,
            "latency_ms": ms,
            "cost_breakdown": {
                "c_llm": 0.0,
                "c_embed": round(meter.embed_inr, 4),
                "c_vectordb": round(meter.vectordb_inr, 4),
                "c_retrieval": round(meter.retrieval_inr, 4),
                "c_rerank": round(meter.rerank_inr, 4),
                "c_context": round(meter.context_inr, 4),
                "c_ingestion": 0.0,
                "c_infra": round(meter.infra_inr, 4),
                "total_inr": meter.total_inr,
            },
        }

    gen = GENERATOR.generate(
        rw.standalone_query, req.role_tier, selected, sess["summary"], None, req.pipeline_mode, meter
    )
    if GENERATOR.client is None:
        meter.simulate_llm_cost(gen.model_used, rw.standalone_query + " ".join(c.content for c in selected))

    if req.pipeline_mode == "optimized_b4":
        CACHE.append(
            {"role_tier": req.role_tier, "vec": q_vec, "answer": gen.answer, "citations": gen.citations}
        )

    ms = int((time.perf_counter() - t0) * 1000)
    return {
        "answer": gen.answer,
        "citations": gen.citations,
        "route_taken": gen.route_taken,
        "model_used": gen.model_used,
        "escalate_to_hr": False,
        "standalone_query": rw.standalone_query,
        "slots_json": rw.slots_json,
        "rolling_summary": rw.rolling_summary,
        "latency_ms": ms,
        "cost_breakdown": {
            "c_llm": round(meter.llm_inr, 4),
            "c_embed": round(meter.embed_inr, 4),
            "c_vectordb": round(meter.vectordb_inr, 4),
            "c_retrieval": round(meter.retrieval_inr, 4),
            "c_rerank": round(meter.rerank_inr, 4),
            "c_context": round(meter.context_inr, 4),
            "c_ingestion": round(meter.ingestion_inr, 4),
            "c_infra": round(meter.infra_inr, 4),
            "total_inr": meter.total_inr,
        },
    }


@app.get("/api/metrics/ablation")
def ablation() -> dict[str, Any]:
    return json.loads((BASE_DIR / "ablation_results.json").read_text(encoding="utf-8"))