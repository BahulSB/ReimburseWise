# ReimburseWise (VeriCost HR)

**FinOps-Governed, Role-Scoped HR Policy & Reimbursement RAG Engine**  
*Built for Code Red '26 — Galent Startup Track*

ReimburseWise eliminates policy hallucinations, cross-tier data leaks, and runaway LLM inference bills in corporate HR reimbursement workflows. Every employee query is scoped to their exact role tier (`Intern`, `Full-Time`, `Executive`), grounded in verifiable policy clauses (`[TRV-1.2]`), and metered across an **8-stage INR Cost X-Ray** pipeline.

---

## Core Architecture

```text
Employee Query (Role-Scoped: Intern | Full-Time | Executive)
       │
       ▼
1. Conversational Slot Rewriter (`rag_engine/rewriter.py`)
       │
       ▼
2. Role-Scoped Semantic Cache (`rag_engine/semantic_cache.py`) ──▶ [Cache Hit: ₹0.00 LLM Spend]
       │ (Miss)
       ▼
3. Hybrid RBAC Retriever (`rag_engine/retriever.py`)
   ├── Dense Vector Search (`BAAI/bge-small-en-v1.5` via `pgvector`)
   ├── Lexical Keyword Search (`PostgreSQL tsvector` + BM25)
   └── Reciprocal Rank Fusion (RRF) + Cross-Encoder Reranking (`ms-marco-MiniLM-L-6-v2`)
       │
       ▼
4. Confidence Gate (`score < 0.35`) ──▶ [Low Confidence: Halt & Route to HR Escalation Queue]
       │ (Pass)
       ▼
5. Tiered Grounded Generator (`rag_engine/generator.py`)
   ├── Primary Tier: `gemini-2.5-flash` (Standard policy lookups)
   └── Complex Tier: `gemini-2.5-pro` (Multi-clause exceptions & edge cases)
       │
       ▼
6. 8-Stage INR Cost X-Ray & Strict Clause Citations (`[TRV-1.2]`)
