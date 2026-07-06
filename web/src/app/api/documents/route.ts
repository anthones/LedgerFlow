import { randomUUID } from "crypto";

import { desc } from "drizzle-orm";
import { NextRequest, NextResponse } from "next/server";

import { db } from "@/db/client";
import { documents, jobs } from "@/db/schema";
import { putObject } from "@/lib/storage";

export const runtime = "nodejs";

const ALLOWED_TYPES = new Set([
  "application/pdf",
  "image/png",
  "image/jpeg",
  "image/jpg",
  "image/tiff",
]);
const MAX_BYTES = 20 * 1024 * 1024; // 20 MB

// POST /api/documents — upload a file, store it, and enqueue an extract job.
export async function POST(req: NextRequest) {
  const form = await req.formData();
  const file = form.get("file");

  if (!(file instanceof File)) {
    return NextResponse.json({ error: "Expected a 'file' field" }, { status: 400 });
  }
  const contentType = file.type || "application/octet-stream";
  if (!ALLOWED_TYPES.has(contentType)) {
    return NextResponse.json(
      { error: `Unsupported content type: ${contentType}` },
      { status: 415 },
    );
  }
  if (file.size > MAX_BYTES) {
    return NextResponse.json({ error: "File exceeds 20 MB limit" }, { status: 413 });
  }

  const buffer = Buffer.from(await file.arrayBuffer());
  const id = randomUUID();
  const safeName = file.name.replace(/[^\w.\-]+/g, "_") || "upload";
  const storageKey = `documents/${id}/${safeName}`;

  await putObject(storageKey, buffer, contentType);

  const [doc] = await db
    .insert(documents)
    .values({
      id,
      filename: file.name,
      contentType,
      sizeBytes: buffer.length,
      storageKey,
      status: "pending",
    })
    .returning();

  await db.insert(jobs).values({ documentId: id, type: "extract" });

  return NextResponse.json({ id: doc.id }, { status: 201 });
}

// GET /api/documents — list recent documents.
export async function GET() {
  const rows = await db
    .select()
    .from(documents)
    .orderBy(desc(documents.uploadedAt))
    .limit(100);
  return NextResponse.json(rows);
}
