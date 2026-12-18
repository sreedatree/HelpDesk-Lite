import { NextRequest, NextResponse } from "next/server";
import { forwardLocalRequest } from "../../proxy";

const ticketIdPattern = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

async function forwardTicket(request: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!ticketIdPattern.test(id)) {
    return NextResponse.json({ detail: "Ticket unavailable." }, { status: 404 });
  }
  return forwardLocalRequest(request, `tickets/${id}`);
}

export { forwardTicket as GET, forwardTicket as PATCH };
