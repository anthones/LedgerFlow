import { DOCUMENT_STATUS_LABELS, type DocumentStatus } from "@/lib/types";

const STYLES: Record<string, string> = {
  pending: "bg-slate-100 text-slate-700",
  processing: "bg-blue-100 text-blue-700",
  extracted: "bg-green-100 text-green-700",
  needs_review: "bg-amber-100 text-amber-800",
  failed: "bg-red-100 text-red-700",
};

export function StatusBadge({ status }: { status: string }) {
  const label = DOCUMENT_STATUS_LABELS[status as DocumentStatus] ?? status;
  const cls = STYLES[status] ?? "bg-slate-100 text-slate-700";
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${cls}`}>
      {label}
    </span>
  );
}
