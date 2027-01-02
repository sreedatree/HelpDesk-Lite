"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import type { PublicClientApplication } from "@azure/msal-browser";
import { useRouter } from "next/navigation";
import { entraSignInError, type EntraBrowserConfig } from "./entra-config";
import { createEntraClient, loginEntra, renewEntra, type EntraSession } from "./entra-session";

export type Viewer = { id: string; role: "requester" | "agent" | "admin" };
type SessionContext = {
  token: string; viewer: Viewer | null; useKendo: boolean; attachmentsEnabled: boolean;
  entraConfig?: EntraBrowserConfig; microsoftReady: boolean; pending: boolean; signInError: string; accessError: string;
  connect: (token: string) => Promise<void>; signInMicrosoft: () => Promise<void>; switchAccount: () => void;
  setViewer: (viewer: Viewer) => void; deny: (message: string) => void;
  rememberQueue: (path: string, focusId?: string) => void; queueReturn: () => string; takeQueueFocus: () => string;
};

const Context = createContext<SessionContext | null>(null);

export function useWorkspaceSession() {
  const session = useContext(Context);
  if (!session) throw new Error("Workspace session is unavailable.");
  return session;
}

export function SessionProvider({ children, entraConfig, useKendo, attachmentsEnabled }: {
  children: ReactNode; entraConfig?: EntraBrowserConfig; useKendo: boolean; attachmentsEnabled: boolean;
}) {
  const router = useRouter();
  const [token, setToken] = useState("");
  const [viewer, setViewer] = useState<Viewer | null>(null);
  const [client, setClient] = useState<PublicClientApplication | null>(null);
  const [entraSession, setEntraSession] = useState<EntraSession | null>(null);
  const [pending, setPending] = useState(false);
  const [signInError, setSignInError] = useState("");
  const [accessError, setAccessError] = useState("");
  const sessionRef = useRef<EntraSession | null>(null);
  const loginRef = useRef(false);
  const profileRequest = useRef<AbortController | null>(null);
  const queue = useRef("/tickets");
  const focus = useRef("");
  const rememberQueue = useCallback((path: string, focusId?: string) => {
    // Only accept known internal queue paths; never navigate to caller-supplied origins.
    if (!/^\/(?:tickets)?(?:\?|$)/.test(path)) return;
    queue.current = path;
    if (focusId !== undefined) focus.current = focusId;
  }, []);
  const queueReturn = useCallback(() => queue.current, []);
  const takeQueueFocus = useCallback(() => {
    const value = focus.current;
    focus.current = "";
    return value;
  }, []);

  useEffect(() => {
    if (!entraConfig) return;
    let cancelled = false;
    try {
      const next = createEntraClient(entraConfig);
      void next.initialize().then(() => { if (!cancelled) setClient(next); })
        .catch(() => { if (!cancelled) setSignInError("Microsoft sign-in could not initialize. Reload and try again."); });
    } catch {
      // Schedule after the effect so initialization does not synchronously trigger another render.
      queueMicrotask(() => { if (!cancelled) setSignInError(`Open ${entraConfig.origin ?? "http://localhost:3000"} to sign in with Microsoft.`); });
    }
    return () => { cancelled = true; };
  }, [entraConfig]);

  useEffect(() => () => profileRequest.current?.abort(), []);

  const deny = useCallback((message: string) => {
    setViewer(null);
    setAccessError(message);
  }, []);

  const switchAccount = useCallback(() => {
    const previous = sessionRef.current;
    sessionRef.current = null;
    profileRequest.current?.abort();
    setEntraSession(null);
    if (client && previous) void client.clearCache({ account: previous.account }).catch(() => {});
    setToken("");
    setViewer(null);
    setAccessError("");
    setSignInError("");
    setPending(false);
    queue.current = "/tickets";
    focus.current = "";
    // Clear old account's current filters and detail selection before another login.
    router.replace("/");
  }, [client, router]);

  async function connectToken(accessToken: string) {
    const abort = new AbortController();
    profileRequest.current?.abort();
    profileRequest.current = abort;
    setAccessError("");
    setViewer(null);
    try {
      const response = await fetch("/api/local/me", {
        headers: { Authorization: `Bearer ${accessToken}` }, cache: "no-store", signal: abort.signal,
      });
      if (abort.signal.aborted) return;
      if (!response.ok) {
        setToken(accessToken);
        deny(response.status === 401 ? (entraConfig ? "Microsoft access was denied or expired. Sign out and sign in again." : "This token is invalid or expired. Try a fresh token from the API terminal.")
          : response.status === 403 ? "This account is unavailable." : "Couldn’t load your account. Make sure the local API has been restarted.");
        return;
      }
      const profile: Viewer = await response.json();
      if (abort.signal.aborted) return;
      if (typeof profile.id !== "string" || !["requester", "agent", "admin"].includes(profile.role)) throw new Error("Invalid account response.");
      setToken(accessToken);
      setViewer(profile);
    } catch {
      if (!abort.signal.aborted) { setToken(accessToken); deny("Couldn’t load your account. Try again."); }
    }
  }

  async function connect(accessToken: string) {
    if (entraConfig || loginRef.current || !accessToken.trim()) return;
    loginRef.current = true;
    setPending(true);
    try { await connectToken(accessToken.trim()); }
    finally { loginRef.current = false; setPending(false); }
  }

  async function signInMicrosoft() {
    if (!client || !entraConfig || loginRef.current) return;
    loginRef.current = true;
    setPending(true);
    setSignInError("");
    try {
      const result = await loginEntra(client, entraConfig);
      sessionRef.current = result.session;
      setEntraSession(result.session);
      await connectToken(result.token);
    } catch (error) { setSignInError(entraSignInError(error)); }
    finally { loginRef.current = false; setPending(false); }
  }

  useEffect(() => {
    if (!client || !entraConfig || !entraSession) return;
    let cancelled = false;
    const timeout = window.setTimeout(async () => {
      try {
        const renewed = await renewEntra(client, entraConfig, entraSession);
        if (cancelled || sessionRef.current !== entraSession) return;
        sessionRef.current = renewed.session;
        setEntraSession(renewed.session);
        setToken(renewed.token);
      } catch {
        if (cancelled || sessionRef.current !== entraSession) return;
        switchAccount();
        setSignInError("Your Microsoft session could not renew. Sign in again.");
      }
    }, Math.max(0, entraSession.expiresAt - Date.now() - 60_000));
    const expiry = window.setTimeout(() => {
      if (cancelled || sessionRef.current !== entraSession) return;
      switchAccount();
      setSignInError("Your Microsoft session expired. Sign in again.");
    }, Math.max(0, entraSession.expiresAt - Date.now()));
    return () => { cancelled = true; window.clearTimeout(timeout); window.clearTimeout(expiry); };
  }, [client, entraConfig, entraSession, switchAccount]);

  return <Context.Provider value={{ token, viewer, useKendo, attachmentsEnabled, entraConfig, microsoftReady: !!client,
    pending, signInError, accessError, connect, signInMicrosoft, switchAccount, setViewer, deny, rememberQueue, queueReturn, takeQueueFocus }}>
    {children}
  </Context.Provider>;
}
