# LedgerFlow AI

**An invoice / document intelligence copilot for small ERP & accounting teams.**

Upload invoices, receipts or POs → the system parses them, extracts **typed,
validated** structured data with a **confidence score**, and routes low-confidence
or policy-violating documents to a **human review** step before anything is
finalized. The goal is not to replace accountants — it's to reduce repetitive
document triage while keeping risky decisions reviewable and auditable.

> **Status: MVP 1 + 2 + 3** — Upload → parse → structured extraction → confidence/validation →
> **RAG retrieval + classification** → human review, plus an **evaluation harness + dashboard**
> that scores accuracy / cost / latency across model & prompt versions.

---

## Architecture

The system is split along a deliberate production boundary: a **TypeScript
product layer** and a **Python AI worker**, connected only through Postgres (a
`jobs` table) and object storage. Neither side reaches into the other's runtime.

```
┌─────────────────────┐        ┌──────────────────────┐
│  Next.js (web)      │        │  Python worker       │
│  dashboard + API    │        │  parse → extract     │
│  upload / review UI │        │  validate → confidence│
└─────────┬───────────┘        └──────────┬───────────┘
          │  INSERT job + file            │  claim job (FOR UPDATE SKIP LOCKED)
          ▼                               ▼
   ┌─────────────┐   ┌──────────────┐   ┌──────────────┐
   │  Postgres   │   │  MinIO (S3)  │   │  OpenAI /    │
   │ + pgvector  │   │  documents   │   │  mock LLM    │
   └─────────────┘   └──────────────┘   └──────────────┘
```

Document lifecycle:

```
pending → processing → (extracted | needs_review | failed)
                              │
                              ▼
                  human review: approve / edit / reject
```

### Tech stack

| Layer            | Choice                                                            |
| ---------------- | ----------------------------------------------------------------- |
| Frontend / API   | Next.js 14 (App Router), React, Tailwind                          |
| Product DB       | Postgres + `pgvector` (Drizzle ORM in the web layer)              |
| AI worker        | Python, PyMuPDF, Pydantic v2, OpenAI SDK                          |
| Queue (MVP 1)    | Postgres `jobs` table (`FOR UPDATE SKIP LOCKED`)                   |
| Object storage   | MinIO (S3-compatible)                                             |
| LLM layer        | OpenAI (`gpt-5-mini` default, escalates to `gpt-5`) + **mock**    |
| Orchestration    | Docker Compose                                                    || Observability    | Langfuse (optional, self-guarding)                               |
| CI               | GitHub Actions — tests + eval regression gate + web typecheck    |
---

## Repository layout

```
LedgerFlow/
├── docker-compose.yml        # Postgres+pgvector, MinIO, (opt-in) web + worker
├── db/init.sql               # schema source of truth (MVP 1)
├── web/                      # Next.js product layer (upload, dashboard, review)
│   └── src/
│       ├── app/              # pages + API route handlers
│       ├── db/               # Drizzle schema + client
│       ├── lib/              # env, storage (S3), shared types
│       └── components/       # UploadForm, ReviewPanel, ConfidenceBar, ...
└── worker/                   # Python AI pipeline
    └── ledgerflow_worker/
        ├── parsing/          # PyMuPDF → stable text IR (swappable interface)
        ├── llm/              # provider abstraction: mock + openai
        ├── extraction/       # prompts, extractor (validate/retry), confidence
        ├── embeddings/       # mock (hashed) + openai embedding providers
        ├── classification/   # RAG classifier + policy-as-code (approver)
        ├── evals/            # golden dataset, in-memory retriever, metrics, runner
        ├── retrieval.py      # pgvector search + duplicate / approval lookups
        ├── pipeline.py       # parse → extract → retrieve → classify → persist
        └── main.py           # durable polling loop over the jobs table
```

---

## Prerequisites

- Docker + Docker Compose
- Node.js 20+
- Python 3.11+

---

## Quick start

### 1. Bring up infrastructure (Postgres + MinIO)

```bash
cp .env.example .env
docker compose up -d          # starts postgres, minio, creates the bucket
```

- Postgres: `localhost:5432` (`ledgerflow` / `ledgerflow`)
- MinIO console: http://localhost:9001 (`minioadmin` / `minioadmin`)

The schema in `db/init.sql` is applied automatically on first start.

> Already have a database from MVP 1? `db/init.sql` is idempotent — re-apply it to
> add the MVP 2 tables:
> `docker compose exec -T postgres psql -U ledgerflow -d ledgerflow -f /docker-entrypoint-initdb.d/00-init.sql`

### 2. Run the Python worker

```bash
cd worker
cp .env.example .env
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/seed_knowledge_base.py     # MVP 2: load policies + vendor rules
python -m ledgerflow_worker.main
```

By default `LLM_PROVIDER=mock`, so the worker runs with **no API key** using
deterministic heuristic extraction. To use OpenAI:

```bash
# in worker/.env
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...
```

### 3. Run the web app

```bash
cd web
cp .env.example .env.local
npm install
npm run dev            # http://localhost:3000
```

### 4. Try it

Open http://localhost:3000, upload a PDF, and watch it move through the
pipeline. Need a sample?

```bash
cd worker && python scripts/make_sample_invoice.py sample_invoice.pdf
```

### Alternative: everything in Docker

```bash
docker compose --profile full up --build
```

---

## The demo artifact

The document detail page (`/documents/[id]`) is the headline artifact and shows,
side by side:

1. **Original document** (rendered PDF/image)
2. **Extracted structured JSON** with **per-field confidence**
3. **Validation issues** (schema + business rules)
4. **Recommendation** — category, cost type, recurring, approver, and **duplicate-risk**
5. **Retrieved evidence** — similar past invoices, matched policies & vendor rules, approval history
6. **Proposed action** + overall confidence
7. **Run metrics** — provider, model, latency, tokens, estimated cost
8. **Human decision** — approve / edit / reject

---

## How extraction stays reliable

The core skill on display is *not* "call an LLM" — it's making the output
trustworthy:

- **Typed** — output is validated against Pydantic models (`worker/.../schemas.py`),
  mirrored by TypeScript types in `web/src/lib/types.ts`.
- **Validated** — structural (Pydantic) + business rules (required fields, ISO
  currency, positive amounts).
- **Retryable** — invalid JSON or failed validation triggers a repair prompt;
  the final attempt escalates to a stronger model.
- **Confidence-scored** — a blend of model self-report, field presence, and
  validation results decides `needs_review`.
- **Auditable** — raw LLM output, validated data, errors, latency, tokens and
  cost are all persisted per extraction.

---

## How classification works (MVP 2)

Given an extracted invoice, the worker:

1. **Embeds** a compact invoice summary and stores it as a pgvector chunk.
2. **Retrieves** evidence — similar past invoices (vector search), matching
   accounting policies and vendor rules, and the vendor's approval history.
3. **Detects duplicates** — exact (same vendor + invoice number) or near-duplicate
   (high similarity + same amount).
4. **Classifies** category / cost type / recurring via the LLM (or the mock),
   grounded in the retrieved evidence.
5. **Applies policy-as-code** for the approver (amount thresholds) — a compliance
   control kept deterministic rather than trusted to the model.

Evidence, reasoning, confidence and duplicate risk are persisted to the
`classifications` table and surfaced in the review UI. A document is flagged for
human review if **either** extraction or classification is unsure (low confidence,
validation issues, or duplicate risk).

---

## Evaluation harness (MVP 3)

A golden dataset ([worker/ledgerflow_worker/evals/dataset/golden.json](worker/ledgerflow_worker/evals/dataset/golden.json))
of labelled invoices drives a reproducible eval that runs the full
extract → retrieve → classify pipeline (retrieval uses an in-memory corpus, so no
DB is required) and scores:

- field extraction accuracy (overall + per field)
- classification accuracy (category, cost type)
- retrieval relevance
- hallucinated-field rate
- needs-review precision / recall / f1
- cost per document
- latency per document

```bash
cd worker
python scripts/run_evals.py --label mock-baseline           # print a summary
python scripts/run_evals.py --label mock-baseline --persist  # save to Postgres
python scripts/run_evals.py --provider openai --model gpt-5-mini --label gpt5mini --persist
```

Persisted runs appear on the **/evals** dashboard, which compares runs and
highlights regressions (▲/▼ coloured by whether each metric improved vs the
previous run). This is how you'd catch a prompt or model change that quietly
degrades accuracy or inflates cost.

> The deterministic mock baseline is intentionally honest: it over-flags for
> review (high recall, lower precision) because heuristic extraction confidence
> sits below the review threshold — exactly the kind of gap an eval harness is
> meant to surface.

---

## Testing

```bash
cd worker
pip install -r requirements.txt      # includes pytest
pytest
```

The test suite (schemas, confidence scoring, end-to-end extraction, embeddings,
classification, retrieval logic, and eval metrics) runs fully offline via the
deterministic mock provider — no API key or network required.

---

## Observability (Langfuse)

The worker emits optional [Langfuse](https://langfuse.com) traces for every
document, structured as:

```
process_document (trace)
  ├─ parse            (span)
  ├─ extraction       (generation: model, tokens, cost, confidence)
  └─ classification   (generation: model, tokens, cost, category)
  + scores: extraction_confidence, classification_confidence, needs_review
```

Tracing is **off by default** and fully self-guarding — if the keys are unset or
the SDK is missing, the pipeline runs unchanged (a no-op tracer). To enable it:

```bash
cd worker
pip install -e ".[observability]"
# in worker/.env
LANGFUSE_PUBLIC_KEY=pk-...
LANGFUSE_SECRET_KEY=sk-...
LANGFUSE_HOST=https://cloud.langfuse.com
```

This gives you per-document latency, token usage, cost, and prompt/model
attribution in the Langfuse UI — complementing the offline eval harness.

---

## Continuous integration

[.github/workflows/ci.yml](.github/workflows/ci.yml) runs on every push / PR:

- **worker** — installs deps, runs `pytest`, then runs the eval harness as a
  **regression gate** (`run_evals.py --min-field-accuracy 0.9
  --min-retrieval-relevance 0.9 --max-hallucination-rate 0.1`). A prompt/model
  change that degrades accuracy or inflates hallucinations fails the build.
- **web** — installs deps and runs `npm run typecheck`.

---

## Roadmap

- **MVP 1 (done):** upload → parse → typed extraction → confidence/validation → human review.
- **MVP 2 (done):** RAG over vendor history & policies (pgvector) → category, cost type, approver, and duplicate-risk suggestions, with retrieved evidence shown in the UI.
- **MVP 3 (done):** eval harness + dashboard — a golden dataset scoring field accuracy, classification accuracy, retrieval relevance, hallucinated-field rate, review precision, cost and latency, with run-over-run regression comparison.

---

## Configuration reference

| Variable                          | Where          | Default                         | Notes                                  |
| --------------------------------- | -------------- | ------------------------------- | -------------------------------------- |
| `DATABASE_URL`                    | web + worker   | local Postgres                  | connection string                      |
| `S3_ENDPOINT` / `S3_*`            | web + worker   | MinIO defaults                  | object storage                         |
| `LLM_PROVIDER`                    | worker         | `mock`                          | `mock` \| `openai`                     |
| `OPENAI_API_KEY`                  | worker         | —                               | required when provider is `openai`     |
| `LLM_MODEL`                       | worker         | `gpt-5-mini`                    | primary extraction model               |
| `LLM_ESCALATION_MODEL`            | worker         | `gpt-5`                         | used on the final retry                |
| `LLM_CLASSIFIER_MODEL`            | worker         | `gpt-5-nano`                    | reserved for MVP 2 classification      |
| `EXTRACTION_CONFIDENCE_THRESHOLD` | worker         | `0.75`                          | below this → `needs_review`            |
| `WORKER_MAX_ATTEMPTS`             | worker         | `3`                             | extraction + job retries               |
| `EMBEDDING_PROVIDER`              | worker         | follows `LLM_PROVIDER`          | `mock` \| `openai`                     |
| `EMBEDDING_MODEL`                 | worker         | `text-embedding-3-small`        | 1536-dim                               |
| `ENABLE_CLASSIFICATION`           | worker         | `true`                          | toggle the MVP 2 RAG stage             |
| `RETRIEVAL_TOP_K`                 | worker         | `5`                             | neighbours retrieved per query         |
| `CLASSIFICATION_CONFIDENCE_THRESHOLD` | worker    | `0.7`                           | below this → `needs_review`            |
