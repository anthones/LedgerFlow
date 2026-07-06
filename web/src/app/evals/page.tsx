import { desc } from "drizzle-orm";
import Link from "next/link";

import { db } from "@/db/client";
import { evalRuns } from "@/db/schema";
import type { EvalMetrics } from "@/lib/types";

export const dynamic = "force-dynamic";

type MetricKind = "pct" | "usd" | "ms";

interface Column {
  key: keyof EvalMetrics;
  label: string;
  kind: MetricKind;
  higherBetter: boolean;
}

const COLUMNS: Column[] = [
  { key: "field_accuracy", label: "Field acc", kind: "pct", higherBetter: true },
  { key: "category_accuracy", label: "Category", kind: "pct", higherBetter: true },
  { key: "cost_type_accuracy", label: "Cost type", kind: "pct", higherBetter: true },
  { key: "retrieval_relevance", label: "Retrieval", kind: "pct", higherBetter: true },
  { key: "hallucination_rate", label: "Halluc", kind: "pct", higherBetter: false },
  { key: "needs_review_precision", label: "NR prec", kind: "pct", higherBetter: true },
  { key: "avg_cost_usd", label: "Cost/doc", kind: "usd", higherBetter: false },
  { key: "avg_latency_ms", label: "Latency", kind: "ms", higherBetter: false },
];

function fmt(value: number | null | undefined, kind: MetricKind): string {
  if (value === null || value === undefined) return "—";
  if (kind === "pct") return `${(value * 100).toFixed(1)}%`;
  if (kind === "usd") return `$${value.toFixed(6)}`;
  return `${value.toFixed(1)} ms`;
}

function deltaBadge(
  current: number | null | undefined,
  previous: number | null | undefined,
  higherBetter: boolean,
) {
  if (current == null || previous == null) return null;
  const diff = current - previous;
  if (Math.abs(diff) < 1e-9) return null;
  const improved = higherBetter ? diff > 0 : diff < 0;
  const arrow = diff > 0 ? "▲" : "▼";
  const cls = improved ? "text-green-600" : "text-red-600";
  return <span className={`ml-1 text-[10px] ${cls}`}>{arrow}</span>;
}

export default async function EvalsPage() {
  const runs = await db.select().from(evalRuns).orderBy(desc(evalRuns.createdAt)).limit(20);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Evaluations</h1>
        <p className="mt-1 text-sm text-slate-500">
          Golden-dataset scores per run. Arrows compare each run to the one before it (▲/▼
          coloured by whether the metric improved).
        </p>
      </div>

      {runs.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
          <p className="font-medium text-slate-800">No eval runs yet.</p>
          <p className="mt-2">Run the harness and persist a run:</p>
          <pre className="mt-2 overflow-x-auto rounded-lg bg-slate-900 p-3 text-xs text-slate-100">
{`cd worker
python scripts/run_evals.py --label mock-baseline --persist`}
          </pre>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">Run</th>
                <th className="px-4 py-3 font-medium">Model</th>
                {COLUMNS.map((c) => (
                  <th key={c.key} className="px-3 py-3 font-medium">
                    {c.label}
                  </th>
                ))}
                <th className="px-4 py-3 font-medium">When</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {runs.map((run, i) => {
                const m = run.metrics as unknown as EvalMetrics;
                const prev = runs[i + 1]
                  ? (runs[i + 1].metrics as unknown as EvalMetrics)
                  : null;
                return (
                  <tr key={run.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <Link
                        href={`/evals/${run.id}`}
                        className="font-medium text-slate-900 hover:underline"
                      >
                        {run.label}
                      </Link>
                      <div className="text-xs text-slate-400">
                        {run.extractionPromptVersion} / {run.classificationPromptVersion}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-slate-600">
                      {run.provider}/{run.model}
                    </td>
                    {COLUMNS.map((c) => (
                      <td key={c.key} className="px-3 py-3 tabular-nums text-slate-800">
                        {fmt(m?.[c.key] as number | null, c.kind)}
                        {prev && deltaBadge(m?.[c.key] as number, prev[c.key] as number, c.higherBetter)}
                      </td>
                    ))}
                    <td className="px-4 py-3 text-slate-500">
                      {new Date(run.createdAt).toLocaleString()}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
