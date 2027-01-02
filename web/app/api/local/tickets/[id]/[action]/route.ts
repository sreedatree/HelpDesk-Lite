import { NextRequest, NextResponse } from "next/server";
import { forwardLocalRequest } from "../../../proxy";

export async function POST(request: NextRequest, { params }: { params: Promise<{ id: string; action: string }> }) {
  const { id, action } = await params;
  if ((action !== "assign" && action !== "claim" && action !== "start" && action !== "resolve" && action !== "reopen" && action !== "follow-ups" && action !== "archive" && action !== "restore") || !/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(id)) {
    return NextResponse.json({ detail: "Ticket unavailable." }, { status: 404 });
  }
  return forwardLocalRequest(request, `tickets/${id}/${action}`);
}
