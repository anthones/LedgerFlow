import {
  bigint,
  boolean,
  doublePrecision,
  integer,
  jsonb,
  pgTable,
  text,
  timestamp,
  uuid,
} from "drizzle-orm/pg-core";

// NOTE: This schema mirrors db/init.sql (the source of truth in MVP 1).
// Keep the two in sync; migrations can take over in a later phase.

export const documents = pgTable("documents", {
  id: uuid("id").primaryKey().defaultRandom(),
  filename: text("filename").notNull(),
  contentType: text("content_type").notNull(),
  sizeBytes: bigint("size_bytes", { mode: "number" }).notNull().default(0),
  storageKey: text("storage_key").notNull(),
  status: text("status").notNull().default("pending"),
  reviewStatus: text("review_status").notNull().default("unreviewed"),
  reviewedData: jsonb("reviewed_data"),
  reviewedAt: timestamp("reviewed_at", { withTimezone: true }),
  error: text("error"),
  uploadedAt: timestamp("uploaded_at", { withTimezone: true }).notNull().defaultNow(),
  updatedAt: timestamp("updated_at", { withTimezone: true }).notNull().defaultNow(),
});

export const jobs = pgTable("jobs", {
  id: uuid("id").primaryKey().defaultRandom(),
  documentId: uuid("document_id")
    .notNull()
    .references(() => documents.id, { onDelete: "cascade" }),
  type: text("type").notNull().default("extract"),
  status: text("status").notNull().default("queued"),
  attempts: integer("attempts").notNull().default(0),
  maxAttempts: integer("max_attempts").notNull().default(3),
  error: text("error"),
  lockedBy: text("locked_by"),
  lockedAt: timestamp("locked_at", { withTimezone: true }),
  createdAt: timestamp("created_at", { withTimezone: true }).notNull().defaultNow(),
  startedAt: timestamp("started_at", { withTimezone: true }),
  finishedAt: timestamp("finished_at", { withTimezone: true }),
});

export const documentParses = pgTable("document_parses", {
  id: uuid("id").primaryKey().defaultRandom(),
  documentId: uuid("document_id")
    .notNull()
    .references(() => documents.id, { onDelete: "cascade" }),
  parser: text("parser").notNull(),
  pageCount: integer("page_count").notNull().default(0),
  charCount: integer("char_count").notNull().default(0),
  ir: jsonb("ir").notNull(),
  createdAt: timestamp("created_at", { withTimezone: true }).notNull().defaultNow(),
});

export const extractions = pgTable("extractions", {
  id: uuid("id").primaryKey().defaultRandom(),
  documentId: uuid("document_id")
    .notNull()
    .references(() => documents.id, { onDelete: "cascade" }),
  jobId: uuid("job_id").references(() => jobs.id, { onDelete: "set null" }),
  schemaVersion: text("schema_version").notNull(),
  provider: text("provider").notNull(),
  model: text("model").notNull(),
  rawOutput: jsonb("raw_output"),
  data: jsonb("data"),
  confidence: doublePrecision("confidence").notNull().default(0),
  fieldConfidences: jsonb("field_confidences"),
  validationErrors: jsonb("validation_errors"),
  needsReview: boolean("needs_review").notNull().default(true),
  latencyMs: integer("latency_ms"),
  promptTokens: integer("prompt_tokens"),
  completionTokens: integer("completion_tokens"),
  costUsd: doublePrecision("cost_usd"),
  attempt: integer("attempt").notNull().default(1),
  createdAt: timestamp("created_at", { withTimezone: true }).notNull().defaultNow(),
});

export const classifications = pgTable("classifications", {
  id: uuid("id").primaryKey().defaultRandom(),
  documentId: uuid("document_id")
    .notNull()
    .references(() => documents.id, { onDelete: "cascade" }),
  extractionId: uuid("extraction_id").references(() => extractions.id, { onDelete: "set null" }),
  category: text("category"),
  costType: text("cost_type"),
  recurring: boolean("recurring"),
  recommendedApprover: text("recommended_approver"),
  duplicateRisk: text("duplicate_risk").notNull().default("none"),
  duplicateOf: uuid("duplicate_of").references(() => documents.id, { onDelete: "set null" }),
  confidence: doublePrecision("confidence").notNull().default(0),
  needsReview: boolean("needs_review").notNull().default(true),
  reasoning: text("reasoning"),
  evidence: jsonb("evidence"),
  provider: text("provider"),
  model: text("model"),
  promptTokens: integer("prompt_tokens"),
  completionTokens: integer("completion_tokens"),
  costUsd: doublePrecision("cost_usd"),
  latencyMs: integer("latency_ms"),
  createdAt: timestamp("created_at", { withTimezone: true }).notNull().defaultNow(),
});

export type DocumentRow = typeof documents.$inferSelect;
export type ExtractionRow = typeof extractions.$inferSelect;
export type ClassificationRow = typeof classifications.$inferSelect;

export const evalRuns = pgTable("eval_runs", {
  id: uuid("id").primaryKey().defaultRandom(),
  label: text("label").notNull(),
  provider: text("provider"),
  model: text("model"),
  extractionPromptVersion: text("extraction_prompt_version"),
  classificationPromptVersion: text("classification_prompt_version"),
  datasetSize: integer("dataset_size").notNull().default(0),
  metrics: jsonb("metrics").notNull(),
  createdAt: timestamp("created_at", { withTimezone: true }).notNull().defaultNow(),
});

export const evalResults = pgTable("eval_results", {
  id: uuid("id").primaryKey().defaultRandom(),
  runId: uuid("run_id")
    .notNull()
    .references(() => evalRuns.id, { onDelete: "cascade" }),
  caseId: text("case_id").notNull(),
  fieldAccuracy: doublePrecision("field_accuracy"),
  categoryCorrect: boolean("category_correct"),
  costTypeCorrect: boolean("cost_type_correct"),
  hallucinatedCount: integer("hallucinated_count").notNull().default(0),
  predictedNeedsReview: boolean("predicted_needs_review"),
  shouldReview: boolean("should_review"),
  retrievalHit: boolean("retrieval_hit"),
  latencyMs: integer("latency_ms"),
  costUsd: doublePrecision("cost_usd"),
  details: jsonb("details"),
  createdAt: timestamp("created_at", { withTimezone: true }).notNull().defaultNow(),
});

export type EvalRunRow = typeof evalRuns.$inferSelect;
export type EvalResultRow = typeof evalResults.$inferSelect;
