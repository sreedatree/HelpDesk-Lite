import { NextRequest } from "next/server";
import { forwardLocalRequest } from "../proxy";

export function GET(request: NextRequest) {
  return forwardLocalRequest(request, "tickets");
}

export function POST(request: NextRequest) {
  return forwardLocalRequest(request, "tickets");
}
