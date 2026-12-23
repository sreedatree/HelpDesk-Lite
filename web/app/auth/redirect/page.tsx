"use client";

import { useEffect, useRef, useState } from "react";
import { broadcastResponseToMainFrame } from "@azure/msal-browser/redirect-bridge";

export default function RedirectBridge() {
  const started = useRef(false);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    void broadcastResponseToMainFrame().catch(() => setFailed(true));
  }, []);
  return <p role="status">{failed ? "Sign-in could not finish. Close this window and try again." : "Finishing Microsoft sign-in…"}</p>;
}
