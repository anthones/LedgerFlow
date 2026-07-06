import { eq } from "drizzle-orm";
import { NextRequest } from "next/server";

import { db } from "@/db/client";
import { documents } from "@/db/schema";
import { getObject } from "@/lib/storage";

export const runtime = "nodejs";

// GET /api/documents/:id/file — stream the original file from object storage.
export async function GET(_req: NextRequest, { params }: { params: { id: string } }) {
  const [doc] = await db
    .select()
    .from(documents)
    .where(eq(documents.id, params.id))
    .limit(1);

  if (!doc) {
    return new Response("Not found", { status: 404 });
  }

  const obj = await getObject(doc.storageKey);
  if (!obj.Body) {
    return new Response("Empty object", { status: 404 });
  }

  // AWS SDK v3 Node stream exposes transformToWebStream().
  const stream = (obj.Body as { transformToWebStream: () => ReadableStream }).transformToWebStream();

  return new Response(stream, {
    headers: {
      "Content-Type": doc.contentType,
      "Content-Disposition": `inline; filename="${encodeURIComponent(doc.filename)}"`,
      "Cache-Control": "private, max-age=60",
    },
  });
}
