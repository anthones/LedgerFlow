-- ===========================================================================
-- LedgerFlow AI — database bootstrap
-- Runs automatically on first Postgres container init
-- (mounted into /docker-entrypoint-initdb.d).
--
-- This file is the single source of truth for the schema in MVP 1.
-- The Next.js app mirrors it via Drizzle (web/src/db/schema.ts) for typed
-- queries; the Python worker reads/writes the same tables with raw SQL.
-- ===========================================================================

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS "pgcrypto";  -- for gen_random_uuid()

-- ---------------------------------------------------------------------------
-- documents: one row per uploaded file
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS documents (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    filename      text        NOT NULL,
    content_type  text        NOT NULL,
    size_bytes    bigint      NOT NULL DEFAULT 0,
    storage_key   text        NOT NULL,              -- object key in S3/MinIO
    -- lifecycle: pending -> processing -> extracted | needs_review | failed
    status        text        NOT NULL DEFAULT 'pending',
    -- human-in-the-loop decision (MVP 1 keeps this on the document)
    review_status text        NOT NULL DEFAULT 'unreviewed', -- unreviewed | approved | rejected | edited
    reviewed_data jsonb,
    reviewed_at   timestamptz,
    error         text,
    uploaded_at   timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- jobs: the contract between the TS app and the Python worker.
-- The app INSERTs a job; the worker claims it with SELECT ... FOR UPDATE
-- SKIP LOCKED and processes it.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS jobs (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id  uuid        NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    type         text        NOT NULL DEFAULT 'extract',
    status       text        NOT NULL DEFAULT 'queued',   -- queued | running | succeeded | failed
    attempts     int         NOT NULL DEFAULT 0,
    max_attempts int         NOT NULL DEFAULT 3,
    error        text,
    locked_by    text,
    locked_at    timestamptz,
    created_at   timestamptz NOT NULL DEFAULT now(),
    started_at   timestamptz,
    finished_at  timestamptz
);

CREATE INDEX IF NOT EXISTS jobs_claimable_idx
    ON jobs (status, created_at)
    WHERE status = 'queued';

-- ---------------------------------------------------------------------------
-- document_parses: the stable intermediate representation (IR) produced by
-- the parser BEFORE any LLM understanding. Kept separate so failed
-- extractions can be debugged/re-run against the same parsed input.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS document_parses (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id uuid        NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    parser      text        NOT NULL,          -- e.g. 'pymupdf'
    page_count  int         NOT NULL DEFAULT 0,
    char_count  int         NOT NULL DEFAULT 0,
    ir          jsonb       NOT NULL,          -- { pages: [{ index, text, ... }] }
    created_at  timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- extractions: typed + validated LLM output with audit trail.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS extractions (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id       uuid        NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    job_id            uuid        REFERENCES jobs(id) ON DELETE SET NULL,
    schema_version    text        NOT NULL,
    provider          text        NOT NULL,          -- mock | openai
    model             text        NOT NULL,
    raw_output        jsonb,                          -- exactly what the LLM returned
    data              jsonb,                          -- validated invoice payload
    confidence        double precision NOT NULL DEFAULT 0,
    field_confidences jsonb,
    validation_errors jsonb,
    needs_review      boolean     NOT NULL DEFAULT true,
    latency_ms        int,
    prompt_tokens     int,
    completion_tokens int,
    cost_usd          double precision,
    attempt           int         NOT NULL DEFAULT 1,
    created_at        timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS extractions_document_idx ON extractions (document_id, created_at DESC);

-- ---------------------------------------------------------------------------
-- document_chunks: per-document embedded text used for RAG (MVP 2).
-- The pipeline stores a per-document "summary" chunk (metadata.kind='summary')
-- used for invoice-to-invoice similarity search.
-- 1536 dims = OpenAI text-embedding-3-small.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS document_chunks (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id uuid        NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index int         NOT NULL,
    content     text        NOT NULL,
    embedding   vector(1536),
    metadata    jsonb,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS document_chunks_embedding_idx
    ON document_chunks USING hnsw (embedding vector_cosine_ops);

-- ===========================================================================
-- MVP 2 — RAG + classification
-- ===========================================================================

-- ---------------------------------------------------------------------------
-- knowledge_base: accounting/tax policy snippets and per-vendor rules that the
-- classifier retrieves as evidence. Seed it with worker/scripts/seed_knowledge_base.py
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS knowledge_base (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    kind       text        NOT NULL,          -- 'policy' | 'vendor_rule'
    title      text        NOT NULL,
    vendor     text,                          -- set for vendor_rule
    content    text        NOT NULL,
    embedding  vector(1536),
    metadata   jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS knowledge_base_embedding_idx
    ON knowledge_base USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS knowledge_base_kind_idx ON knowledge_base (kind);

-- ---------------------------------------------------------------------------
-- classifications: proposed accounting action + retrieved evidence + duplicate
-- risk. One row per classification run; the latest applies.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS classifications (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id         uuid        NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    extraction_id       uuid        REFERENCES extractions(id) ON DELETE SET NULL,
    category            text,
    cost_type           text,               -- OPEX | CAPEX | COGS | Other
    recurring           boolean,
    recommended_approver text,
    duplicate_risk      text        NOT NULL DEFAULT 'none',  -- none | low | medium | high
    duplicate_of        uuid        REFERENCES documents(id) ON DELETE SET NULL,
    confidence          double precision NOT NULL DEFAULT 0,
    needs_review        boolean     NOT NULL DEFAULT true,
    reasoning           text,
    evidence            jsonb,
    provider            text,
    model               text,
    prompt_tokens       int,
    completion_tokens   int,
    cost_usd            double precision,
    latency_ms          int,
    created_at          timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS classifications_document_idx
    ON classifications (document_id, created_at DESC);

-- ===========================================================================
-- MVP 3 — evaluation harness
-- ===========================================================================

-- ---------------------------------------------------------------------------
-- eval_runs: one row per eval run over the golden dataset, tagged with the
-- model + prompt versions so runs can be compared for regressions.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS eval_runs (
    id                            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    label                         text        NOT NULL,
    provider                      text,
    model                         text,
    extraction_prompt_version     text,
    classification_prompt_version text,
    dataset_size                  int         NOT NULL DEFAULT 0,
    metrics                       jsonb       NOT NULL,
    created_at                    timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS eval_runs_created_idx ON eval_runs (created_at DESC);

-- ---------------------------------------------------------------------------
-- eval_results: per-case detail for a run.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS eval_results (
    id                     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id                 uuid        NOT NULL REFERENCES eval_runs(id) ON DELETE CASCADE,
    case_id                text        NOT NULL,
    field_accuracy         double precision,
    category_correct       boolean,
    cost_type_correct      boolean,
    hallucinated_count     int         NOT NULL DEFAULT 0,
    predicted_needs_review boolean,
    should_review          boolean,
    retrieval_hit          boolean,
    latency_ms             int,
    cost_usd               double precision,
    details                jsonb,
    created_at             timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS eval_results_run_idx ON eval_results (run_id);
