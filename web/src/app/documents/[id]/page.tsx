import { desc, eq } from "drizzle-orm";
import Link from "next/link";
import { notFound } from "next/navigation";

import { AutoRefresh } from "@/components/AutoRefresh";
import { ConfidenceBar } from "@/components/ConfidenceBar";
import { ReviewPanel } from "@/components/ReviewPanel";
import { StatusBadge } from "@/components/StatusBadge";
import { db } from "@/db/client";
import { classifications, documents, extractions } from "@/db/schema";
import {
  DUPLICATE_RISK_STYLES,
  type DuplicateRisk,
  type Evidence,
  type Invoice,
  type ValidationError,
} from "@/lib/types";

export const dynamic = "force-dynamic";

const FIELD_LABELS: { key: keyof Invoice; label: string }[] = [
  { key: "vendor", label: "Vendor" },
  { key: "invoice_number", label: "Invoice #" },
  { key: "amount", label: "Amount" },
  { key: "currency", label: "Currency" },
  { key: "invoice_date", label: "Invoice date" },
  { key: "due_date", label: "Due date" },
];

export default async function DocumentPage({ params }: { params: { id: string } }) {
  const [doc] = await db
    .select()
    .from(documents)
    .where(eq(documents.id, params.id))
    .limit(1);

  if (!doc) notFound();

  const [ext] = await db
    .select()
    .from(extractions)
    .where(eq(extractions.documentId, params.id))
    .orderBy(desc(extractions.createdAt))
    .limit(1);

  const [cls] = await db
    .select()
    .from(classifications)
    .where(eq(classifications.documentId, params.id))
    .orderBy(desc(classifications.createdAt))
    .limit(1);

  const invoice = (ext?.data as Invoice | null) ?? null;
  const fieldConfidences = (ext?.fieldConfidences as Record<string, number> | null) ?? {};
  const validationErrors = (ext?.validationErrors as ValidationError[] | null) ?? [];
  const evidence = (cls?.evidence as Evidence | null) ?? null;
  const duplicateRisk = ((cls?.duplicateRisk as DuplicateRisk | undefined) ?? "none") as DuplicateRisk;
  const inFlight = doc.status === "pending" || doc.status === "processing";
  const isImage = doc.contentType.startsWith("image/");
  const fileUrl = `/api/documents/${doc.id}/file`;

  const confidence = ext?.confidence ?? 0;
  const needsReview = ext?.needsReview ?? true;
  const proposal = !ext
    ? "Waiting for the worker to process this document…"
    : needsReview
      ? `Recommend HUMAN REVIEW — overall confidence ${(confidence * 100).toFixed(0)}%${
          validationErrors.length ? ` and ${validationErrors.length} validation issue(s)` : ""
        }.`
      : `Auto-extraction is confident (${(confidence * 100).toFixed(0)}%). Confirm to finalize.`;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link href="/" className="text-sm text-slate-500 hover:underline">
            ← All documents
          </Link>
          <h1 className="mt-1 text-xl font-semibold tracking-tight">{doc.filename}</h1>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge status={doc.status} />
          <span className="text-xs text-slate-500">review: {doc.reviewStatus}</span>
        </div>
      </div>

      {doc.status === "failed" && doc.error && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          Processing failed: {doc.error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Original document */}
        <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <h2 className="mb-3 text-sm font-semibold text-slate-700">Original document</h2>
          <div className="h-[70vh] overflow-hidden rounded-lg border border-slate-200 bg-slate-50">
            {isImage ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={fileUrl} alt={doc.filename} className="h-full w-full object-contain" />
            ) : (
              <iframe src={fileUrl} title={doc.filename} className="h-full w-full" />
            )}
          </div>
        </section>

        {/* Extraction + review */}
        <div className="space-y-6">
          {/* Proposed action */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="text-sm font-semibold text-slate-700">Proposed action</h2>
            <p className="mt-2 text-sm text-slate-700">{proposal}</p>
            {ext && (
              <div className="mt-4">
                <ConfidenceBar value={confidence} label="Overall confidence" />
              </div>
            )}
          </section>

          {/* Duplicate-risk warning */}
          {cls && (duplicateRisk === "high" || duplicateRisk === "medium") && (
            <section className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
              <p className="font-semibold">Possible duplicate ({duplicateRisk} risk)</p>
              <p className="mt-1">
                {evidence?.duplicate_of ? (
                  <>
                    Matches an existing document{" "}
                    <Link
                      href={`/documents/${evidence.duplicate_of.document_id}`}
                      className="font-medium underline"
                    >
                      {evidence.duplicate_of.invoice_number ?? "view"}
                    </Link>
                    {evidence.duplicate_of.reason ? ` — ${evidence.duplicate_of.reason}.` : "."}
                  </>
                ) : (
                  "This invoice is highly similar to a previously processed document."
                )}
              </p>
            </section>
          )}

          {/* Recommendation (RAG classification) */}
          {cls && (
            <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-700">Recommendation</h2>
                <span
                  className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${DUPLICATE_RISK_STYLES[duplicateRisk]}`}
                >
                  duplicate risk: {duplicateRisk}
                </span>
              </div>
              <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                <Metric label="Category" value={cls.category ?? "—"} />
                <Metric label="Cost type" value={cls.costType ?? "—"} />
                <Metric
                  label="Recurring"
                  value={cls.recurring == null ? "—" : cls.recurring ? "yes" : "no"}
                />
                <Metric label="Approver" value={cls.recommendedApprover ?? "—"} />
              </dl>
              <div className="mt-4">
                <ConfidenceBar value={cls.confidence ?? 0} label="Classification confidence" />
              </div>
              {cls.reasoning && <p className="mt-3 text-sm text-slate-600">{cls.reasoning}</p>}
            </section>
          )}

          {/* Extracted fields */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="text-sm font-semibold text-slate-700">Extracted fields</h2>
            {invoice ? (
              <table className="mt-3 w-full text-sm">
                <tbody className="divide-y divide-slate-100">
                  {FIELD_LABELS.map(({ key, label }) => {
                    const value = invoice[key];
                    const conf = fieldConfidences[key];
                    return (
                      <tr key={key}>
                        <td className="py-2 pr-3 text-slate-500">{label}</td>
                        <td className="py-2 pr-3 font-medium text-slate-900">
                          {value === null || value === undefined || value === ""
                            ? "—"
                            : String(value)}
                        </td>
                        <td className="w-28 py-2">
                          {typeof conf === "number" && (
                            <ConfidenceBar value={conf} label="" />
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            ) : (
              <p className="mt-3 text-sm text-slate-500">No extraction yet.</p>
            )}
          </section>

          {/* Validation issues */}
          {validationErrors.length > 0 && (
            <section className="rounded-xl border border-amber-200 bg-amber-50 p-5 shadow-sm">
              <h2 className="text-sm font-semibold text-amber-800">Validation issues</h2>
              <ul className="mt-2 list-inside list-disc text-sm text-amber-800">
                {validationErrors.map((e, i) => (
                  <li key={i}>
                    <span className="font-medium">{e.field}</span>: {e.message}
                  </li>
                ))}
              </ul>
            </section>
          )}

          {/* Retrieved evidence (RAG) */}
          {evidence && (
            <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="text-sm font-semibold text-slate-700">Retrieved evidence</h2>

              <h3 className="mt-3 text-xs font-medium uppercase tracking-wide text-slate-400">
                Similar past invoices
              </h3>
              {evidence.similar_invoices.length ? (
                <ul className="mt-1 space-y-1 text-sm">
                  {evidence.similar_invoices.map((s) => (
                    <li key={s.document_id} className="flex items-center justify-between gap-2">
                      <Link
                        href={`/documents/${s.document_id}`}
                        className="text-slate-700 hover:underline"
                      >
                        {s.vendor ?? s.filename ?? s.document_id.slice(0, 8)}
                        {s.category ? ` · ${s.category}` : ""}
                      </Link>
                      <span className="text-xs text-slate-400">{Math.round(s.score * 100)}%</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-1 text-sm text-slate-500">No similar invoices yet.</p>
              )}

              <h3 className="mt-4 text-xs font-medium uppercase tracking-wide text-slate-400">
                Vendor rules
              </h3>
              {evidence.vendor_rules.length ? (
                <ul className="mt-1 space-y-1 text-sm text-slate-700">
                  {evidence.vendor_rules.map((r) => (
                    <li key={r.id}>{r.title}</li>
                  ))}
                </ul>
              ) : (
                <p className="mt-1 text-sm text-slate-500">None matched.</p>
              )}

              <h3 className="mt-4 text-xs font-medium uppercase tracking-wide text-slate-400">
                Policies
              </h3>
              <ul className="mt-1 space-y-1 text-sm text-slate-700">
                {evidence.policies.slice(0, 3).map((p) => (
                  <li key={p.id} className="flex items-center justify-between gap-2">
                    <span>{p.title}</span>
                    <span className="text-xs text-slate-400">{Math.round(p.score * 100)}%</span>
                  </li>
                ))}
              </ul>

              {evidence.approval_history.length > 0 && (
                <>
                  <h3 className="mt-4 text-xs font-medium uppercase tracking-wide text-slate-400">
                    Approval history ({evidence.approval_history[0].vendor})
                  </h3>
                  <ul className="mt-1 space-y-1 text-sm text-slate-700">
                    {evidence.approval_history.map((h) => (
                      <li key={h.document_id}>
                        {h.review_status}
                        {h.category ? ` · ${h.category}` : ""}
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </section>
          )}

          {/* Observability metrics */}
          {ext && (
            <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="text-sm font-semibold text-slate-700">Run metrics</h2>
              <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                <Metric label="Provider" value={ext.provider} />
                <Metric label="Model" value={ext.model} />
                <Metric label="Latency" value={ext.latencyMs != null ? `${ext.latencyMs} ms` : "—"} />
                <Metric label="Attempts" value={String(ext.attempt)} />
                <Metric
                  label="Tokens"
                  value={`${ext.promptTokens ?? 0} in / ${ext.completionTokens ?? 0} out`}
                />
                <Metric
                  label="Est. cost"
                  value={ext.costUsd != null ? `$${ext.costUsd.toFixed(6)}` : "n/a"}
                />
                <Metric label="Schema" value={ext.schemaVersion} />
                <Metric label="Needs review" value={needsReview ? "yes" : "no"} />
              </dl>
            </section>
          )}

          {/* Raw JSON */}
          {invoice && (
            <details className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <summary className="cursor-pointer text-sm font-semibold text-slate-700">
                Structured JSON
              </summary>
              <pre className="mt-3 overflow-x-auto rounded-lg bg-slate-900 p-4 text-xs text-slate-100">
                {JSON.stringify(invoice, null, 2)}
              </pre>
            </details>
          )}

          {/* Human decision */}
          <ReviewPanel documentId={doc.id} invoice={invoice} reviewStatus={doc.reviewStatus} />
        </div>
      </div>

      {inFlight && <AutoRefresh intervalMs={2500} />}
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs uppercase tracking-wide text-slate-400">{label}</dt>
      <dd className="font-medium text-slate-800">{value}</dd>
    </div>
  );
}
