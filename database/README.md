# ReimburseWise Database Module

This module provides PostgreSQL storage and policy ingestion for ReimburseWise. It does not contain FastAPI endpoints or the complete RAG engine.

## What This Module Provides

- PostgreSQL 16 with pgvector and pgcrypto
- Five database tables for policies, retrieval, cache, sessions and cost
- Six synthetic Markdown HR policies
- Clause-level incremental ingestion
- 384-dimensional embeddings using BAAI/bge-small-en-v1.5
- SHA-256 change detection
- Vector, keyword and role-filtered retrieval support

## Requirements

- Windows 10 or 11
- Docker Desktop
- Python 3.12
- PostgreSQL access through Docker

## Setup

Open VS Code in the repository root.

```powershell
cd C:\Users\himas\.github-copilot-cli\ReimburseWise
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r database/requirements.txt
Copy-Item database/.env.example database/.env
```

Edit `database/.env` and replace the placeholder password. Do not commit `database/.env`.

```text
POSTGRES_DB=reimbursewise
POSTGRES_USER=reimbursewise
POSTGRES_PASSWORD=your_local_password
POSTGRES_PORT=5432
DATABASE_URL=postgresql://reimbursewise:your_local_password@localhost:5432/reimbursewise
EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
EXPECTED_POLICY_LIFETIME_QUERIES=100000
ESTIMATED_EMBEDDING_COST_PER_TOKEN=0.000000
```

The URL is:

```text
postgresql://USER:PASSWORD@HOST:PORT/DATABASE
```

## Start PostgreSQL

```powershell
docker version
docker compose version
cd C:\Users\himas\.github-copilot-cli\ReimburseWise\database
docker compose up -d
docker compose ps
docker compose exec postgres pg_isready -U reimbursewise -d reimbursewise
```

Expected container status: `Up` and `healthy`. The first startup applies `schema.sql` automatically.

## Initialize or Repair the Schema

```powershell
cd C:\Users\himas\.github-copilot-cli\ReimburseWise\database
docker compose exec -T postgres psql -U reimbursewise -d reimbursewise -f /docker-entrypoint-initdb.d/001-schema.sql
```

Verify the schema:

```powershell
docker compose exec postgres psql -U reimbursewise -d reimbursewise -c "\dx"
docker compose exec postgres psql -U reimbursewise -d reimbursewise -c "\dt"
```

`vector` and `pgcrypto` should appear in the extension list. The table list should contain:

- `policy_documents`
- `policy_chunks`
- `semantic_cache`
- `session_state`
- `cost_ledger`

## Run Policy Ingestion

```powershell
cd C:\Users\himas\.github-copilot-cli\ReimburseWise
python database/ingest.py
```

The first run inserts all 123 policy clauses. Repeat the command to verify idempotency:

```powershell
python database/ingest.py
```

A repeated run should report `unchanged_clauses_skipped: 123`, `new_clauses: 0`, and `modified_clauses: 0`.

To process a different directory:

```powershell
python database/ingest.py --policies-directory C:\path\to\policies
```

Cost settings can be supplied through the environment or command line:

```powershell
python database/ingest.py --expected-lifetime-queries 100000 --estimated-cost-per-token 0.000000
```

No measured AI cost is assumed. The default estimated cost is zero.

## Incremental Ingestion Behavior

- The policy title and clause text are converted into a contextual header.
- SHA-256 is calculated from the contextualized clause content.
- An unchanged hash skips embedding generation.
- A changed hash regenerates only that clause.
- A new clause inserts with a stable UUID.
- A removed clause is deleted.

## Vector Similarity Search

Search using cosine distance. `<=>` is pgvector cosine distance, so a smaller result is more similar.

```sql
SELECT
    clause_id,
    section,
    content,
    allowed_roles,
    1 - (embedding <=> %s::vector) AS similarity
FROM policy_chunks
WHERE embedding IS NOT NULL
  AND allowed_roles @> %s::text[]
ORDER BY embedding <=> %s::vector
LIMIT %s;
```

Python example:

```python
cursor.execute(
    """
    SELECT clause_id, section, content,
           1 - (embedding <=> %s::vector) AS similarity
    FROM policy_chunks
    WHERE embedding IS NOT NULL
      AND allowed_roles @> %s::text[]
    ORDER BY embedding <=> %s::vector
    LIMIT %s
    """,
    (query_embedding, [role_tier], query_embedding, 5),
)
```

## Keyword Search

```sql
SELECT
    clause_id,
    section,
    content,
    allowed_roles,
    ts_rank(search_vector, plainto_tsquery('english', %s)) AS rank
FROM policy_chunks
WHERE search_vector @@ plainto_tsquery('english', %s)
ORDER BY rank DESC
LIMIT %s;
```

```python
cursor.execute(
    """
    SELECT clause_id, section, content
    FROM policy_chunks
    WHERE search_vector @@ plainto_tsquery('english', %s)
    ORDER BY ts_rank(search_vector, plainto_tsquery('english', %s)) DESC
    LIMIT %s
    """,
    (search_text, search_text, 10),
)
```

## Role-Filtered Clause Retrieval

```sql
SELECT clause_id, section, content
FROM policy_chunks
WHERE allowed_roles @> %s::text[]
  AND policy_id = %s
ORDER BY clause_id;
```

```python
cursor.execute(
    """
    SELECT clause_id, section, content
    FROM policy_chunks
    WHERE allowed_roles @> %s::text[]
      AND policy_id = %s
    ORDER BY clause_id
    """,
    ([role_tier], policy_id),
)
```

## Semantic Cache Lookup

Only matching role and policy version entries that have not expired are valid.

```sql
SELECT
    cache_id,
    cached_answer,
    citations_json,
    hit_count
FROM semantic_cache
WHERE role_tier = %s
  AND policy_version_hash = %s
  AND expires_at > NOW()
ORDER BY
    query_embedding <=> %s::vector
LIMIT 1;
```

Increment the hit count only after a successful lookup:

```sql
UPDATE semantic_cache
SET hit_count = hit_count + 1
WHERE cache_id = %s;
```

Insert a cache entry:

```sql
INSERT INTO semantic_cache (
    role_tier,
    policy_version_hash,
    standalone_query,
    query_embedding,
    cached_answer,
    citations_json,
    hit_count,
    expires_at
) VALUES (
    %s, %s, %s, %s::vector, %s, %s::jsonb, 0, %s
);
```

## Session State

Retrieve a session:

```sql
SELECT
    session_id,
    user_id,
    role_tier,
    turn_count,
    slots_json,
    rolling_summary,
    updated_at
FROM session_state
WHERE session_id = %s;
```

Insert or update a session:

```sql
INSERT INTO session_state (
    session_id,
    user_id,
    role_tier,
    turn_count,
    slots_json,
    rolling_summary,
    updated_at
) VALUES (
    %s, %s, %s, %s, %s::jsonb, %s, NOW()
)
ON CONFLICT (session_id) DO UPDATE SET
    user_id = EXCLUDED.user_id,
    role_tier = EXCLUDED.role_tier,
    turn_count = EXCLUDED.turn_count,
    slots_json = EXCLUDED.slots_json,
    rolling_summary = EXCLUDED.rolling_summary,
    updated_at = NOW();
```

The flexible `slots_json` object supports `topic`, `trip_type`, `amount` and `city`.

## Cost Ledger

Insert a complete conversation-turn cost record:

```sql
INSERT INTO cost_ledger (
    session_id,
    turn_number,
    mode,
    route_taken,
    c_llm,
    c_embed,
    c_vectordb,
    c_retrieve,
    c_rerank,
    c_context,
    c_ingest_alloc,
    c_infra_alloc,
    total_cost_inr,
    latency_ms
) VALUES (
    %s, %s, %s, %s,
    %s, %s, %s, %s, %s, %s, %s, %s,
    %s, %s
);
```

## Backend Integration Contract

Yashika's FastAPI backend should provide database credentials through `DATABASE_URL`.

- Use parameterized `psycopg` placeholders, never string concatenation.
- Store session state for the backend's conversation-turn lifecycle.
- Insert one cost-ledger row for each measured conversation turn.
- Treat role tiers strictly as `intern`, `full_time` or `executive`.
- Include only role-valid policy chunks in RAG retrieval.
- Never return expired semantic-cache entries.
- Use the policy version hash to isolate cache results after policy changes.

## RAG Integration Contract

Bahul's RAG engine should:

1. Embed the standalone query using `BAAI/bge-small-en-v1.5`.
2. Pass a 384-value Python embedding as a pgvector parameter.
3. Filter retrieved chunks by `allowed_roles`.
4. Optionally combine vector and keyword scores.
5. Cite `policy_id`, `section`, `clause_id` and original `content`.
6. Look up semantic cache with both role and policy version hash.

Do not replace this database module or create a duplicate policy store.

## Database Testing

```powershell
docker compose -f C:\Users\himas\.github-copilot-cli\ReimburseWise\database\docker-compose.yml ps
docker compose -f C:\Users\himas\.github-copilot-cli\ReimburseWise\database\docker-compose.yml exec postgres pg_isready -U reimbursewise -d reimbursewise
python C:\Users\himas\.github-copilot-cli\ReimburseWise\database\ingest.py
python C:\Users\himas\.github-copilot-cli\ReimburseWise\database\ingest.py
```

Verify live data:

```powershell
docker compose -f C:\Users\himas\.github-copilot-cli\ReimburseWise\database\docker-compose.yml exec postgres psql -U reimbursewise -d reimbursewise -c "SELECT COUNT(*) FROM policy_documents;"
docker compose -f C:\Users\himas\.github-copilot-cli\ReimburseWise\database\docker-compose.yml exec postgres psql -U reimbursewise -d reimbursewise -c "SELECT COUNT(*), COUNT(DISTINCT chunk_sha256), COUNT(*) FILTER (WHERE vector_dims(embedding)=384) FROM policy_chunks;"
```

## Common Errors

- `DATABASE_URL is required`: copy `.env.example` to `.env`.
- `placeholder password`: replace `change_me_to_a_local_password`.
- `database ... does not exist`: verify `POSTGRES_DB` and `DATABASE_URL`.
- `connection refused`: start Docker Desktop and run `docker compose up -d`.
- `extension vector does not exist`: use `pgvector/pgvector:pg16`, not plain PostgreSQL.
- `Embedding shape`: verify the model is `BAAI/bge-small-en-v1.5` and output has 384 values.
- `Docker credential helper`: restore Docker Desktop credentials or ensure `docker-credential-desktop.exe` is on `PATH`.

## Stop or Reset the Database

Stop containers without deleting policy data:

```powershell
docker compose -f C:\Users\himas\.github-copilot-cli\ReimburseWise\database\docker-compose.yml down
```

Delete all local database data:

```powershell
docker compose -f C:\Users\himas\.github-copilot-cli\ReimburseWise\database\docker-compose.yml down -v
```

The reset command deletes the persistent Docker volume and all stored data.
