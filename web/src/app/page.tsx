import { desc } from "drizzle-orm";
import Link from "next/link";

import { AutoRefresh } from "@/components/AutoRefresh";
import { StatusBadge } from "@/components/StatusBadge";
import { UploadForm } from "@/components/UploadForm";
import { db } from "@/db/client";
import { documents } from "@/db/schema";

export const dynamic = "force-dynamic";

function formatDate(d: Date | string) {
  return new Date(d).toLocaleString();
}

export default async function DashboardPage() {
  const rows = await db
    .select()
    .from(documents)
    .orderBy(desc(documents.uploadedAt))
    .limit(100);

  const inFlight = rows.some((r) => r.status === "pending" || r.status === "processing");

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Documents</h1>
        <p className="mt-1 text-sm text-slate-500">
          Upload invoices and watch them flow through parse → extract → validate → review.
        </p>
      </div>

      <UploadForm />

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <table className="min-w-full divide-y divide-slate-200 text-sm">
          <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-3 font-medium">Document</th>
              <th className="px-4 py-3 font-medium">Status</th>
              <th className="px-4 py-3 font-medium">Review</th>
              <th className="px-4 py-3 font-medium">Uploaded</th>
              <th className="px-4 py-3" />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.length === 0 && (
              <tr>
                <td colSpan={5} className="px-4 py-10 text-center text-slate-500">
                  No documents yet. Upload one above to get started.
                </td>
              </tr>
            )}
            {rows.map((doc) => (
              <tr key={doc.id} className="hover:bg-slate-50">
                <td className="px-4 py-3">
                  <Link href={`/documents/${doc.id}`} className="font-medium text-slate-900 hover:underline">
                    {doc.filename}
                  </Link>
                  <div className="text-xs text-slate-400">{doc.contentType}</div>
                </td>
                <td className="px-4 py-3">
                  <StatusBadge status={doc.status} />
                </td>
                <td className="px-4 py-3 text-slate-600">{doc.reviewStatus}</td>
                <td className="px-4 py-3 text-slate-500">{formatDate(doc.uploadedAt)}</td>
                <td className="px-4 py-3 text-right">
                  <Link href={`/documents/${doc.id}`} className="text-sm font-medium text-slate-700 hover:underline">
                    Open →
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {inFlight && <AutoRefresh intervalMs={3000} />}
    </div>
  );
}
