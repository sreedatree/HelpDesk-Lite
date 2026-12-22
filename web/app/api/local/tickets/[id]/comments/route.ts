import { NextRequest, NextResponse } from "next/server";
import { forwardLocalRequest } from "../../../proxy";

async function forwardComments(request: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(id)) {
    return NextResponse.json({ detail: "Ticket unavailable." }, { status: 404 });
  }
  return forwardLocalRequest(request, `tickets/${id}/comments`);
}

export { forwardComments as GET, forwardComments as POST };
