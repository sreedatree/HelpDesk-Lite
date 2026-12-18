import { NextRequest } from "next/server";
import { forwardLocalRequest } from "../../proxy";

export function POST(request: NextRequest) {
  return forwardLocalRequest(request, "deadline-reminders/check");
}
