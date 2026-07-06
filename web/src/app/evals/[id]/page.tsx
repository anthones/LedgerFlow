import { asc, eq } from "drizzle-orm";
import Link from "next/link";
import { notFound } from "next/navigation";

import { db } from "@/db/client";
import { evalResults, evalRuns } from "@/db/schema";
import type { EvalMetrics } from "@/lib/types";

export const dynamic = "force-dynamic";

function pct(v: number | null | undefined): string {
  return v === null || v === undefined ? "—" : `${(v * 100).toFixed(1)}%`;
}

function bool(v: boolean | null): string {
  return v === null ? "—" : v ? "✓" : "✗";
}

export default async function EvalRunPage({ params }: { params: { id: string } }) {
  const [run] = await db.select().from(evalRuns).where(eq(evalRuns.id, params.id)).limit(1);
  if (!run) notFound();

  const results = await db
    .select()
    .from(evalResults)
    .where(eq(evalResults.runId, params.id))
    .orderBy(asc(evalResults.caseId));

  const m = run.metrics as unknown as EvalMetrics;

  const summary: { label: string; value: string }[] = [
    { label: "Field accuracy", value: pct(m.field_accuracy) },
    { label: "Category accuracy", value: pct(m.category_accuracy) },
    { label: "Cost-type accuracy", value: pct(m.cost_type_accuracy) },
    { label: "Retrieval relevance", value: pct(m.retrieval_relevance) },
    { label: "Hallucination rate", value: pct(m.hallucination_rate) },
    { label: "Needs-review precision", value: pct(m.needs_review_precision) },
    { label: "Needs-review recall", value: pct(m.needs_review_recall) },
    { label: "Avg cost / doc", value: `$${m.avg_cost_usd?.toFixed(6) ?? "—"}` },
    { label: "Avg latency / doc", value: `${m.avg_latency_ms?.toFixed(1) ?? "—"} ms` },
  ];

  return (
    <div className="space-y-6">
      <div>
        <Link href="/evals" className="text-sm text-slate-500 hover:underline">
          ← All eval runs
        </Link>
        <h1 className="mt-1 text-xl font-semibold tracking-tight">{run.label}</h1>
        <p className="text-sm text-slate-500">
          {run.provider}/{run.model} · {run.extractionPromptVersion} /{" "}
          {run.classificationPromptVersion} · {run.datasetSize} cases ·{" "}
          {new Date(run.createdAt).toLocaleString()}
        </p>
      </div>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-sm font-semibold text-slate-700">Aggregate metrics</h2>
        <dl className="mt-3 grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-3">
          {summary.map((s) => (
            <div key={s.label}>
              <dt className="text-xs uppercase tracking-wide text-slate-400">{s.label}</dt>
              <dd className="text-lg font-semibold tabular-nums text-slate-800">{s.value}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
        <table className="min-w-full divide-y divide-slate-200 text-sm">
          <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-3 font-medium">Case</th>
              <th className="px-3 py-3 font-medium">Field acc</th>
              <th className="px-3 py-3 font-medium">Category</th>
              <th className="px-3 py-3 font-medium">Cost type</th>
              <th className="px-3 py-3 font-medium">Halluc</th>
              <th className="px-3 py-3 font-medium">Retrieval</th>
              <th className="px-3 py-3 font-medium">Flagged</th>
              <th className="px-3 py-3 font-medium">Should</th>
              <th className="px-3 py-3 font-medium">Latency</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {results.map((r) => (
              <tr key={r.id} className="hover:bg-slate-50">
                <td className="px-4 py-2 font-medium text-slate-800">{r.caseId}</td>
                <td className="px-3 py-2 tabular-nums">{pct(r.fieldAccuracy)}</td>
                <td className="px-3 py-2">{bool(r.categoryCorrect)}</td>
                <td className="px-3 py-2">{bool(r.costTypeCorrect)}</td>
                <td className="px-3 py-2 tabular-nums">{r.hallucinatedCount}</td>
                <td className="px-3 py-2">{bool(r.retrievalHit)}</td>
                <td className="px-3 py-2">{bool(r.predictedNeedsReview)}</td>
                <td className="px-3 py-2">{bool(r.shouldReview)}</td>
                <td className="px-3 py-2 tabular-nums text-slate-500">
                  {r.latencyMs != null ? `${r.latencyMs} ms` : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
