import { NextRequest, NextResponse } from "next/server";
import { forwardLocalRequest } from "../../../../../proxy";

export async function GET(request: NextRequest, { params }: { params: Promise<{ id: string; attachmentId: string }> }) {
  const { id, attachmentId } = await params;
  const uuid = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
  if (!uuid.test(id) || !uuid.test(attachmentId)) {
    return NextResponse.json({ detail: "Attachment unavailable." }, { status: 404 });
  }
  return forwardLocalRequest(request, `tickets/${id}/attachments/${attachmentId}/download`);
}
