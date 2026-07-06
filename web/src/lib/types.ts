// Shared types for the invoice contract. These mirror the Pydantic models in
// worker/ledgerflow_worker/schemas.py — keep them aligned.

export interface LineItem {
  description: string;
  quantity: number | null;
  unit_price: number | null;
  total: number | null;
}

export interface Invoice {
  vendor: string | null;
  invoice_number: string | null;
  amount: number | null;
  currency: string | null;
  invoice_date: string | null;
  due_date: string | null;
  line_items: LineItem[];
}

export interface ValidationError {
  field: string;
  message: string;
}

export type DocumentStatus =
  | "pending"
  | "processing"
  | "extracted"
  | "needs_review"
  | "failed";

export type ReviewStatus = "unreviewed" | "approved" | "rejected" | "edited";

export const DOCUMENT_STATUS_LABELS: Record<DocumentStatus, string> = {
  pending: "Queued",
  processing: "Processing",
  extracted: "Extracted",
  needs_review: "Needs review",
  failed: "Failed",
};

export function isTerminal(status: string): boolean {
  return status === "extracted" || status === "needs_review" || status === "failed";
}

// --- MVP 2: RAG classification + evidence ---------------------------------

export type DuplicateRisk = "none" | "low" | "medium" | "high";

export interface SimilarInvoice {
  document_id: string;
  filename: string | null;
  vendor: string | null;
  category: string | null;
  amount: number | null;
  score: number;
}

export interface KnowledgeItem {
  id: string;
  kind: string;
  title: string;
  vendor: string | null;
  content: string;
  score: number;
}

export interface ApprovalHistoryItem {
  document_id: string;
  review_status: string;
  vendor: string | null;
  category: string | null;
}

export interface DuplicateRef {
  document_id: string;
  invoice_number: string | null;
  vendor: string | null;
  reason?: string;
}

export interface Evidence {
  similar_invoices: SimilarInvoice[];
  policies: KnowledgeItem[];
  vendor_rules: KnowledgeItem[];
  approval_history: ApprovalHistoryItem[];
  duplicate_of: DuplicateRef | null;
  duplicate_risk: DuplicateRisk;
}

export const DUPLICATE_RISK_STYLES: Record<DuplicateRisk, string> = {
  none: "bg-slate-100 text-slate-600",
  low: "bg-slate-100 text-slate-700",
  medium: "bg-amber-100 text-amber-800",
  high: "bg-red-100 text-red-700",
};

// --- MVP 3: eval metrics ---------------------------------------------------

export interface EvalMetrics {
  n_cases: number;
  field_accuracy: number;
  per_field_accuracy: Record<string, number>;
  category_accuracy: number | null;
  cost_type_accuracy: number | null;
  hallucination_rate: number;
  needs_review_precision: number | null;
  needs_review_recall: number | null;
  needs_review_f1: number | null;
  retrieval_relevance: number | null;
  avg_cost_usd: number;
  avg_latency_ms: number;
}
