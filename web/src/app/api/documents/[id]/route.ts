import { desc, eq } from "drizzle-orm";
import { NextRequest, NextResponse } from "next/server";

import { db } from "@/db/client";
import { documents, extractions } from "@/db/schema";

export const runtime = "nodejs";

// GET /api/documents/:id — document + its latest extraction (used for polling).
export async function GET(_req: NextRequest, { params }: { params: { id: string } }) {
  const [doc] = await db
    .select()
    .from(documents)
    .where(eq(documents.id, params.id))
    .limit(1);

  if (!doc) {
    return NextResponse.json({ error: "Not found" }, { status: 404 });
  }

  const [extraction] = await db
    .select()
    .from(extractions)
    .where(eq(extractions.documentId, params.id))
    .orderBy(desc(extractions.createdAt))
    .limit(1);

  return NextResponse.json({ document: doc, extraction: extraction ?? null });
}

const ACTION_TO_STATUS: Record<string, string> = {
  approve: "approved",
  reject: "rejected",
  edit: "edited",
};

// PATCH /api/documents/:id — record a human review decision.
export async function PATCH(req: NextRequest, { params }: { params: { id: string } }) {
  const body = await req.json().catch(() => null);
  const action = body?.action as string | undefined;
  const reviewStatus = action ? ACTION_TO_STATUS[action] : undefined;

  if (!reviewStatus) {
    return NextResponse.json(
      { error: "action must be one of: approve, reject, edit" },
      { status: 400 },
    );
  }

  const [updated] = await db
    .update(documents)
    .set({
      reviewStatus,
      reviewedData: body?.data ?? null,
      reviewedAt: new Date(),
      updatedAt: new Date(),
    })
    .where(eq(documents.id, params.id))
    .returning();

  if (!updated) {
    return NextResponse.json({ error: "Not found" }, { status: 404 });
  }

  return NextResponse.json({ ok: true, reviewStatus });
}
