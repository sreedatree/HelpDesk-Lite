import { NextRequest, NextResponse } from "next/server";
import { forwardLocalRequest } from "../../../../proxy";

export async function GET(request: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(id)) {
    return NextResponse.json({ detail: "Account unavailable." }, { status: 404 });
  }
  return forwardLocalRequest(request, `admin/accounts/${id}/audit`);
}
