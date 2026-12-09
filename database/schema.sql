CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS policy_documents (
    policy_id VARCHAR(50) PRIMARY KEY,
    title TEXT,
    category VARCHAR(50),
    version_hash VARCHAR(64),
    effective_date DATE,
    status VARCHAR(20) DEFAULT 'ACTIVE'
);

CREATE TABLE IF NOT EXISTS policy_chunks (
    chunk_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    policy_id VARCHAR(50) REFERENCES policy_documents(policy_id) ON DELETE CASCADE,
    section TEXT,
    clause_id VARCHAR(30),
    allowed_roles TEXT[],
    content TEXT,
    contextual_header TEXT,
    chunk_sha256 VARCHAR(64) UNIQUE,
    token_count INT,
    embedding VECTOR(384),
    search_vector TSVECTOR
);

CREATE INDEX IF NOT EXISTS policy_chunks_policy_id_idx
    ON policy_chunks (policy_id);
CREATE INDEX IF NOT EXISTS policy_chunks_clause_id_idx
    ON policy_chunks (clause_id);
CREATE INDEX IF NOT EXISTS policy_chunks_allowed_roles_idx
    ON policy_chunks USING GIN (allowed_roles);
CREATE INDEX IF NOT EXISTS policy_chunks_search_vector_idx
    ON policy_chunks USING GIN (search_vector);
CREATE INDEX IF NOT EXISTS policy_chunks_embedding_idx
    ON policy_chunks USING HNSW (embedding vector_cosine_ops);

CREATE TABLE IF NOT EXISTS semantic_cache (
    cache_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    role_tier VARCHAR(20),
    policy_version_hash VARCHAR(64),
    standalone_query TEXT,
    query_embedding VECTOR(384),
    cached_answer TEXT,
    citations_json JSONB,
    hit_count INT DEFAULT 0,
    expires_at TIMESTAMPTZ,
    CONSTRAINT semantic_cache_hit_count_nonnegative CHECK (hit_count >= 0)
);

CREATE INDEX IF NOT EXISTS semantic_cache_lookup_idx
    ON semantic_cache (role_tier, policy_version_hash, expires_at);

CREATE TABLE IF NOT EXISTS session_state (
    session_id VARCHAR(64) PRIMARY KEY,
    user_id VARCHAR(64),
    role_tier VARCHAR(20),
    turn_count INT DEFAULT 0,
    slots_json JSONB,
    rolling_summary TEXT,
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT session_state_turn_count_nonnegative CHECK (turn_count >= 0)
);

CREATE TABLE IF NOT EXISTS cost_ledger (
    id SERIAL PRIMARY KEY,
    session_id VARCHAR(64),
    turn_number INT,
    mode VARCHAR(20),
    route_taken VARCHAR(30),
    c_llm NUMERIC(10,6),
    c_embed NUMERIC(10,6),
    c_vectordb NUMERIC(10,6),
    c_retrieve NUMERIC(10,6),
    c_rerank NUMERIC(10,6),
    c_context NUMERIC(10,6),
    c_ingest_alloc NUMERIC(10,6),
    c_infra_alloc NUMERIC(10,6),
    total_cost_inr NUMERIC(10,6),
    latency_ms NUMERIC(10,2),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT cost_ledger_turn_positive CHECK (turn_number IS NULL OR turn_number > 0),
    CONSTRAINT cost_ledger_latency_nonnegative CHECK (latency_ms IS NULL OR latency_ms >= 0)
);

CREATE INDEX IF NOT EXISTS cost_ledger_session_idx
    ON cost_ledger (session_id, created_at);

CREATE OR REPLACE FUNCTION policy_chunks_update_search_vector()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.search_vector :=
        setweight(to_tsvector('english', coalesce(NEW.contextual_header, '')), 'A') ||
        setweight(to_tsvector('english', coalesce(NEW.section, '')), 'B') ||
        setweight(to_tsvector('english', coalesce(NEW.content, '')), 'C');
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS policy_chunks_search_vector_trigger ON policy_chunks;
CREATE TRIGGER policy_chunks_search_vector_trigger
BEFORE INSERT OR UPDATE OF section, clause_id, content, contextual_header
ON policy_chunks
FOR EACH ROW
EXECUTE FUNCTION policy_chunks_update_search_vector();
