"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import type { Invoice } from "@/lib/types";

const FIELDS: { key: keyof Invoice; label: string; kind?: "number" }[] = [
  { key: "vendor", label: "Vendor" },
  { key: "invoice_number", label: "Invoice #" },
  { key: "amount", label: "Amount", kind: "number" },
  { key: "currency", label: "Currency" },
  { key: "invoice_date", label: "Invoice date" },
  { key: "due_date", label: "Due date" },
];

function toDraft(source: Invoice | null): Record<string, string> {
  const draft: Record<string, string> = {};
  for (const { key } of FIELDS) {
    const value = source?.[key];
    draft[key] = value === null || value === undefined ? "" : String(value);
  }
  return draft;
}

export function ReviewPanel({
  documentId,
  invoice,
  reviewStatus,
}: {
  documentId: string;
  invoice: Invoice | null;
  reviewStatus: string;
}) {
  const router = useRouter();
  const [draft, setDraft] = useState<Record<string, string>>(() => toDraft(invoice));
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  function buildInvoice(): Invoice {
    const amount = draft.amount === "" ? null : Number(draft.amount);
    return {
      vendor: draft.vendor || null,
      invoice_number: draft.invoice_number || null,
      amount: amount !== null && Number.isFinite(amount) ? amount : null,
      currency: draft.currency || null,
      invoice_date: draft.invoice_date || null,
      due_date: draft.due_date || null,
      line_items: invoice?.line_items ?? [],
    };
  }

  async function submit(action: "approve" | "reject" | "edit") {
    setBusy(action);
    setMessage(null);
    try {
      const res = await fetch(`/api/documents/${documentId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action, data: buildInvoice() }),
      });
      if (!res.ok) throw new Error(`Request failed (${res.status})`);
      setMessage(`Decision recorded: ${action}`);
      router.refresh();
    } catch (err) {
      setMessage((err as Error).message);
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold text-slate-700">Human review</h2>
        <span className="text-xs text-slate-500">
          Current: <span className="font-medium">{reviewStatus}</span>
        </span>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
        {FIELDS.map((f) => (
          <label key={f.key} className="block text-sm">
            <span className="text-slate-600">{f.label}</span>
            <input
              type={f.kind === "number" ? "number" : "text"}
              step={f.kind === "number" ? "0.01" : undefined}
              value={draft[f.key] ?? ""}
              onChange={(e) => setDraft((d) => ({ ...d, [f.key]: e.target.value }))}
              className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm focus:border-slate-500 focus:outline-none"
            />
          </label>
        ))}
      </div>

      <div className="mt-5 flex flex-wrap gap-2">
        <button
          onClick={() => submit("approve")}
          disabled={busy !== null}
          className="rounded-md bg-green-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          {busy === "approve" ? "Saving…" : "Approve"}
        </button>
        <button
          onClick={() => submit("edit")}
          disabled={busy !== null}
          className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          {busy === "edit" ? "Saving…" : "Save edits"}
        </button>
        <button
          onClick={() => submit("reject")}
          disabled={busy !== null}
          className="rounded-md border border-red-300 px-4 py-2 text-sm font-medium text-red-700 disabled:opacity-50"
        >
          {busy === "reject" ? "Saving…" : "Reject"}
        </button>
      </div>
      {message && <p className="mt-3 text-sm text-slate-600">{message}</p>}
    </div>
  );
}
