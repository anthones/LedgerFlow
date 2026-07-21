# LedgerFlow AI

**A production-style invoice and document intelligence copilot for small ERP and accounting teams.**

LedgerFlow turns uploaded invoices, receipts, and purchase orders into validated accounting recommendations:

```text
PDF / image
→ parse
→ typed LLM extraction
→ validation + confidence scoring
→ RAG evidence retrieval
→ classification + duplicate-risk detection
→ human approval / edit / rejection
```

The goal is not to replace accountants. The goal is to reduce repetitive document triage while keeping uncertain or risky decisions reviewable, auditable, and measurable.

---

## Status

**Portfolio MVP implemented**

Core flow:

```text
upload → parse → extract → validate → classify → review → evaluate
```

Implemented capabilities include:

* Document upload and review UI
* PDF parsing through a lightweight, swappable parser interface
* Structured invoice extraction with typed validation
* Confidence scoring and `needs_review` routing
* RAG retrieval over vendor history, policies, and similar invoices
* Category, cost type, approver, and duplicate-risk suggestions
* Human approval / edit / rejection workflow
* Offline deterministic mock LLM provider
* OpenAI provider for real model runs
* Evaluation harness and dashboard
* Optional Langfuse tracing
* CI checks for worker tests, eval regression gates, and web typechecking

---

## Demo artifact

The main portfolio artifact is the **document detail page**:

```text
/documents/[id]
```

It is designed to show the whole AI workflow in one place:

1. Original uploaded document
2. Extracted structured JSON
3. Per-field confidence
4. Validation issues
5. Retrieved evidence
6. Classification recommendation
7. Duplicate-risk signal
8. Runtime metrics
9. Human decision controls

Suggested screenshot location:

```text
docs/screenshots/document-review.png
```

Once a screenshot is added, place it here:

```md
![LedgerFlow document review screen](docs/screenshots/document-review.png)
```

---

## What this demonstrates

LedgerFlow is intentionally built to show production AI engineering skills rather than a thin chatbot wrapper.

It demonstrates:

* **Document AI** — converting messy PDFs/images into structured records
* **Schema-constrained extraction** — LLM output validated through Pydantic models
* **RAG** — classification grounded in policies, vendor rules, and historical invoices
* **Human-in-the-loop workflow** — uncertain or risky results require review
* **Model abstraction** — mock and OpenAI providers behind the same interface
* **Offline development** — deterministic local runs without API keys or token spend
* **Evaluation discipline** — golden dataset, accuracy metrics, hallucination checks, cost, and latency
* **Observability** — optional Langfuse traces for prompts, models, tokens, costs, and confidence
* **Production boundary design** — TypeScript product layer + Python AI worker

---

## Quick start

LedgerFlow runs locally with Docker, a deterministic mock LLM, and no external API key.

### Prerequisites

* Docker + Docker Compose
* Node.js 20+
* Python 3.11+

---

### 1. Start infrastructure

From the repository root:

```bash
cp .env.example .env
docker compose up -d
```

This starts:

| Service             | URL / Connection        |
| ------------------- | ----------------------- |
| Postgres + pgvector | `localhost:5432`        |
| MinIO API           | `localhost:9000`        |
| MinIO console       | `http://localhost:9001` |

Default local credentials are defined in `.env.example`.

The database schema in `db/init.sql` is applied automatically on first start.

Already have an older local database?

```bash
docker compose exec -T postgres \
  psql -U ledgerflow -d ledgerflow \
  -f /docker-entrypoint-initdb.d/00-init.sql
```

The schema is idempotent.

---

### 2. Run the Python worker

```bash
cd worker
cp .env.example .env

python -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
python scripts/seed_knowledge_base.py
python -m ledgerflow_worker.main
```

By default:

```env
LLM_PROVIDER=mock
```

That means the worker uses deterministic heuristic extraction and classification. No OpenAI key is required.

To use OpenAI instead:

```env
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...
```

---

### 3. Run the web app

```bash
cd web
cp .env.example .env.local

npm install
npm run dev
```

Open:

```text
http://localhost:3000
```

---

### 4. Generate a sample invoice

```bash
cd worker
python scripts/make_sample_invoice.py sample_invoice.pdf
```

Upload the generated PDF in the web UI and watch it move through the pipeline.

---

### Alternative: run everything with Docker

```bash
docker compose --profile full up --build
```

---

## Architecture

LedgerFlow is split across two deliberately separate runtime layers:

```text
┌────────────────────────────┐      ┌────────────────────────────┐
│ Next.js web/API layer       │      │ Python AI worker            │
│                            │      │                            │
│ - upload UI                │      │ - parse documents           │
│ - dashboard                │      │ - extract structured fields │
│ - review workflow          │      │ - validate outputs          │
│ - eval dashboard           │      │ - retrieve RAG evidence     │
│                            │      │ - classify + score risk     │
└──────────────┬─────────────┘      └──────────────┬─────────────┘
               │                                   │
               │ create job + store file           │ claim job
               ▼                                   ▼
        ┌──────────────┐                  ┌──────────────┐
        │ Postgres     │                  │ MinIO / S3    │
        │ + pgvector   │                  │ documents     │
        └──────────────┘                  └──────────────┘
               ▲                                   ▲
               │                                   │
               └──────────────┬────────────────────┘
                              ▼
                    ┌──────────────────┐
                    │ LLM provider     │
                    │ mock / OpenAI    │
                    └──────────────────┘
```

The web app does not directly run the AI pipeline.
The worker does not reach into the web runtime.

They communicate through:

* Postgres tables
* object storage
* typed shared contracts

---

## Document lifecycle

```text
pending
→ processing
→ extracted
→ needs_review
→ approved / edited / rejected
```

Failure path:

```text
pending
→ processing
→ failed
```

A document enters `needs_review` when confidence is low, validation fails, duplicate risk is detected, or the classification stage is uncertain.

---

## Tech stack

| Layer          | Choice                                              |
| -------------- | --------------------------------------------------- |
| Frontend / API | Next.js 14, React, Tailwind                         |
| Product DB     | Postgres + pgvector                                 |
| Web ORM        | Drizzle                                             |
| AI worker      | Python                                              |
| PDF parsing    | PyMuPDF behind a parser interface                   |
| Validation     | Pydantic v2                                         |
| LLM providers  | Mock, OpenAI                                        |
| Object storage | MinIO locally, S3-compatible interface              |
| Queue          | Postgres `jobs` table with `FOR UPDATE SKIP LOCKED` |
| Embeddings     | Mock hashed embeddings, OpenAI embeddings           |
| Observability  | Optional Langfuse                                   |
| CI             | GitHub Actions                                      |

---

## Repository layout

```text
LedgerFlow/
├── docker-compose.yml
├── db/
│   └── init.sql
│
├── web/
│   └── src/
│       ├── app/
│       ├── components/
│       ├── db/
│       └── lib/
│
└── worker/
    ├── scripts/
    │   ├── make_sample_invoice.py
    │   ├── run_evals.py
    │   └── seed_knowledge_base.py
    │
    └── ledgerflow_worker/
        ├── parsing/
        ├── llm/
        ├── extraction/
        ├── embeddings/
        ├── classification/
        ├── evals/
        ├── retrieval.py
        ├── pipeline.py
        └── main.py
```

---

## Parsing strategy

LedgerFlow starts with a lightweight parser on purpose.

The parser’s job is not to understand accounting. Its job is to turn uploaded files into a stable intermediate representation.

```text
file bytes → pages → text / previews / metadata / warnings
```

The LLM extraction layer then turns the parsed representation into structured invoice data.

Initial parser behavior:

| Input                      | Behavior                                                        |
| -------------------------- | --------------------------------------------------------------- |
| Text-based PDF             | Extract text with PyMuPDF                                       |
| Scanned or image-heavy PDF | Render page previews and flag low text density                  |
| Image input                | Store image and pass through the pipeline as image-backed input |
| Failed parse               | Persist failure details and keep the job inspectable            |

The parser is behind an interface so heavier tools such as Unstructured, MinerU, Tesseract OCR, or a vision model fallback can be added later without rewriting the pipeline.

---

## LLM provider strategy

The worker uses a provider abstraction.

Current providers:

| Provider | Purpose                                                   |
| -------- | --------------------------------------------------------- |
| `mock`   | Deterministic local development, tests, and CI            |
| `openai` | Real structured extraction and model-based classification |

Default local mode:

```env
LLM_PROVIDER=mock
```

The mock provider is intentionally useful, not decorative. It allows development of:

* upload flow
* job lifecycle
* database writes
* review UI
* validation behavior
* eval metrics
* CI gates

without token spend or network dependency.

OpenAI mode is enabled through environment variables:

```env
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...
LLM_MODEL=gpt-5-mini
LLM_ESCALATION_MODEL=gpt-5
```

---

## Structured extraction

The extraction stage turns parsed document content into typed invoice data.

Example target shape:

```json
{
  "vendor": "Acme Cloud Services",
  "invoice_number": "INV-2026-0042",
  "issue_date": "2026-07-01",
  "due_date": "2026-07-31",
  "currency": "EUR",
  "subtotal": 1000.0,
  "tax": 180.0,
  "total": 1180.0,
  "confidence": 0.82
}
```

Extraction is treated as unreliable until proven otherwise.

The worker stores:

* raw model output
* validated structured data
* validation errors
* confidence score
* model/provider metadata
* latency
* token usage
* estimated cost

---

## Reliability model

The core skill in this repo is not calling an LLM. It is constraining, validating, measuring, and reviewing its output.

LedgerFlow applies reliability at several layers:

| Layer              | Mechanism                                                    |
| ------------------ | ------------------------------------------------------------ |
| Type safety        | Pydantic models in the worker                                |
| Runtime validation | Required fields, positive amounts, ISO currency, date checks |
| Repair loop        | Invalid output can trigger a retry / repair attempt          |
| Escalation         | Final retry can use a stronger model                         |
| Confidence scoring | Field presence + validation + model confidence               |
| Human review       | Low confidence or risky documents are not auto-finalized     |
| Auditability       | Raw output, errors, metrics, and decisions are persisted     |
| Regression checks  | Eval harness can fail CI on degraded metrics                 |

---

## RAG classification

After extraction, the worker retrieves evidence before recommending an accounting action.

Evidence sources include:

* similar historical invoices
* vendor rules
* accounting policies
* approval history
* duplicate candidates

The classification stage produces:

* category
* cost type
* recurring/non-recurring signal
* suggested approver
* duplicate-risk score
* reasoning summary
* confidence score

Deterministic policy rules, such as approval thresholds, are kept as code. They are not delegated blindly to the model.

---

## Evaluation harness

LedgerFlow includes a golden dataset:

```text
worker/ledgerflow_worker/evals/dataset/golden.json
```

The eval runner executes the extraction → retrieval → classification flow and scores:

* field extraction accuracy
* per-field accuracy
* classification accuracy
* retrieval relevance
* hallucinated-field rate
* `needs_review` precision
* `needs_review` recall
* `needs_review` F1
* cost per document
* latency per document

Run offline evals:

```bash
cd worker
python scripts/run_evals.py --label mock-baseline
```

Persist an eval run:

```bash
python scripts/run_evals.py --label mock-baseline --persist
```

Run with OpenAI:

```bash
python scripts/run_evals.py \
  --provider openai \
  --model gpt-5-mini \
  --label gpt5mini \
  --persist
```

Persisted runs appear in the `/evals` dashboard.

The point of the eval harness is to catch regressions that are otherwise easy to miss:

```text
prompt change
→ slightly worse extraction
→ more hallucinated fields
→ higher cost
→ CI or dashboard catches it
```

---

## Observability

Langfuse tracing is optional and off by default.

When enabled, each document run is traced as:

```text
process_document
├── parse
├── extraction
│   ├── model
│   ├── tokens
│   ├── cost
│   └── confidence
└── classification
    ├── model
    ├── tokens
    ├── cost
    └── category
```

Scores can include:

* extraction confidence
* classification confidence
* review requirement
* latency
* estimated cost

Enable Langfuse:

```bash
cd worker
pip install -e ".[observability]"
```

Then set:

```env
LANGFUSE_PUBLIC_KEY=pk-...
LANGFUSE_SECRET_KEY=sk-...
LANGFUSE_HOST=https://cloud.langfuse.com
```

If Langfuse keys are missing or the SDK is not installed, tracing becomes a no-op and the pipeline continues normally.

---

## Testing

Worker tests run fully offline:

```bash
cd worker
pip install -r requirements.txt
pytest
```

Covered areas include:

* schema validation
* confidence scoring
* extraction flow
* embedding providers
* classification logic
* retrieval logic
* eval metrics

---

## Continuous integration

GitHub Actions runs on push and pull request.

CI checks:

| Area   | Check                    |
| ------ | ------------------------ |
| Worker | Install dependencies     |
| Worker | Run `pytest`             |
| Worker | Run eval regression gate |
| Web    | Install dependencies     |
| Web    | Run typecheck            |

Eval gate example:

```bash
python scripts/run_evals.py \
  --min-field-accuracy 0.9 \
  --min-retrieval-relevance 0.9 \
  --max-hallucination-rate 0.1
```

A prompt, parser, or model-routing change that degrades key metrics should fail the build.

---

## Configuration reference

| Variable                              |      Used by | Default                      | Notes                                 |
| ------------------------------------- | -----------: | ---------------------------- | ------------------------------------- |
| `DATABASE_URL`                        | web + worker | local Postgres               | Main database connection string       |
| `S3_ENDPOINT`                         | web + worker | MinIO                        | S3-compatible object storage endpoint |
| `S3_ACCESS_KEY_ID`                    | web + worker | MinIO default                | Object storage access key             |
| `S3_SECRET_ACCESS_KEY`                | web + worker | MinIO default                | Object storage secret                 |
| `S3_BUCKET`                           | web + worker | local bucket                 | Document storage bucket               |
| `LLM_PROVIDER`                        |       worker | `mock`                       | `mock` or `openai`                    |
| `OPENAI_API_KEY`                      |       worker | —                            | Required when `LLM_PROVIDER=openai`   |
| `LLM_MODEL`                           |       worker | `gpt-5-mini`                 | Primary extraction model              |
| `LLM_ESCALATION_MODEL`                |       worker | `gpt-5`                      | Used on final retry                   |
| `LLM_CLASSIFIER_MODEL`                |       worker | `gpt-5-nano`                 | Classification model                  |
| `EXTRACTION_CONFIDENCE_THRESHOLD`     |       worker | `0.75`                       | Below this → `needs_review`           |
| `WORKER_MAX_ATTEMPTS`                 |       worker | `3`                          | Job and extraction retry limit        |
| `EMBEDDING_PROVIDER`                  |       worker | follows `LLM_PROVIDER`       | `mock` or `openai`                    |
| `EMBEDDING_MODEL`                     |       worker | `text-embedding-3-small`     | OpenAI embedding model                |
| `ENABLE_CLASSIFICATION`               |       worker | `true`                       | Toggle RAG classification stage       |
| `RETRIEVAL_TOP_K`                     |       worker | `5`                          | Number of neighbours retrieved        |
| `CLASSIFICATION_CONFIDENCE_THRESHOLD` |       worker | `0.7`                        | Below this → `needs_review`           |
| `LANGFUSE_PUBLIC_KEY`                 |       worker | —                            | Optional tracing                      |
| `LANGFUSE_SECRET_KEY`                 |       worker | —                            | Optional tracing                      |
| `LANGFUSE_HOST`                       |       worker | `https://cloud.langfuse.com` | Optional tracing host                 |

---

## Roadmap

Implemented:

* [x] Upload → parse → structured extraction
* [x] Typed validation and confidence scoring
* [x] Human review flow
* [x] Mock LLM provider
* [x] OpenAI provider
* [x] RAG classification over policies, vendors, and historical invoices
* [x] Duplicate-risk detection
* [x] Eval harness
* [x] Eval dashboard
* [x] Optional Langfuse tracing
* [x] CI checks and eval regression gate

Next improvements:

* [ ] Add screenshot/GIF walkthrough to the README
* [ ] Add replay/cassette LLM provider for recorded deterministic model runs
* [ ] Add vision fallback for scanned invoices and image-only receipts
* [ ] Add pdfplumber or table-specific parser for line-item extraction
* [ ] Add Unstructured or MinerU parser behind the existing parser interface
* [ ] Add richer prompt/model comparison views
* [ ] Add Terraform or Kubernetes deployment option
* [ ] Add authentication and multi-tenant workspace boundaries

---

## Known limitations

LedgerFlow is a portfolio system, not production accounting software.

Current limitations:

* It does not post entries into a real ERP.
* It does not replace accountant approval.
* It does not guarantee OCR quality for scanned documents.
* Line-item extraction is intentionally not the first optimization target.
* The mock provider is deterministic and useful for development, but it is not a substitute for real model evaluation.

Those constraints are intentional. The project focuses on the production mechanics around AI systems: typed contracts, validation, retrieval grounding, human review, evals, and observability.

---

## Reviewer path

For a quick review of the repo:

1. Read this README.
2. Run the local mock flow.
3. Generate and upload a sample invoice.
4. Open the document detail page.
5. Inspect the extracted JSON, retrieved evidence, recommendation, confidence, and review controls.
6. Run the eval harness.
7. Check how CI gates model/prompt regressions.

The intended signal: this is not a chatbot demo. It is a small but production-shaped AI document workflow.
