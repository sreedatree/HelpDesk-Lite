"use client";

import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { useWorkspaceSession } from "./workspace-session";

export type Preferences = { theme: "system" | "light" | "dark"; density: "comfortable" | "compact"; sidebar_collapsed: boolean };
export const defaultPreferences: Preferences = { theme: "system", density: "comfortable", sidebar_collapsed: false };
const endpoint = "/api/local/me/preferences";

type PreferenceContext = {
  preferences: Preferences; loading: boolean; saving: boolean; error: string; saved: boolean;
  save: (change: Partial<Preferences>) => Promise<void>; retry: () => void;
};
const Context = createContext<PreferenceContext | null>(null);
export function useWorkspacePreferences() {
  const context = useContext(Context);
  if (!context) throw new Error("Workspace preferences are unavailable.");
  return context;
}

function validate(value: unknown): Preferences {
  if (!value || typeof value !== "object") throw new Error("Invalid preferences");
  const p = value as Partial<Preferences>;
  if (!p.theme || !["system", "light", "dark"].includes(p.theme) || !p.density ||
      !["comfortable", "compact"].includes(p.density) || typeof p.sidebar_collapsed !== "boolean") throw new Error("Invalid preferences");
  return { theme: p.theme, density: p.density, sidebar_collapsed: p.sidebar_collapsed };
}

function AccountPreferences({ token, children }: { token: string; children: ReactNode }) {
  const [preferences, setPreferences] = useState(defaultPreferences);
  const [attempt, setAttempt] = useState(0);
  const [loaded, setLoaded] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");
  const currentToken = useRef(token);
  const saveRequest = useRef<AbortController | null>(null);
  useEffect(() => { currentToken.current = token; }, [token]);
  useEffect(() => () => saveRequest.current?.abort(), []);
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        if (!currentToken.current) return;
        const response = await fetch(endpoint, { headers: { Authorization: `Bearer ${currentToken.current}` }, signal: controller.signal, cache: "no-store" });
        if (!response.ok) throw new Error("Couldn’t load saved preferences.");
        const result = validate(await response.json());
        if (!controller.signal.aborted) { setPreferences(result); setError(""); }
      } catch {
        if (!controller.signal.aborted) setError("Couldn’t load saved preferences. Using this session’s settings.");
      } finally {
        if (!controller.signal.aborted) setLoaded(attempt);
      }
    }
    void load();
    return () => controller.abort();
  }, [attempt]);
  const loading = Boolean(token) && loaded !== attempt;

  async function save(change: Partial<Preferences>) {
    if (loading || saveRequest.current || !token) return;
    const controller = new AbortController();
    saveRequest.current = controller;
    setPreferences(previous => ({ ...previous, ...change }));
    setSaving(true); setSaved(false); setError("");
    try {
      const response = await fetch(endpoint, { method: "PATCH", headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify(change), signal: controller.signal, cache: "no-store" });
      if (!response.ok) throw new Error("Couldn’t save preferences.");
      const result = validate(await response.json());
      if (!controller.signal.aborted) { setPreferences(result); setSaved(true); }
    } catch {
      if (!controller.signal.aborted) setError("Couldn’t save preferences. Changes are only applied for this session.");
    } finally {
      if (saveRequest.current === controller) saveRequest.current = null;
      if (!controller.signal.aborted) setSaving(false);
    }
  }
  return <Context.Provider value={{ preferences, loading, saving, saved, error, save,
    retry: () => { if (!saving && !loading) { setSaved(false); setError(""); setAttempt(value => value + 1); } } }}>
    {children}
  </Context.Provider>;
}

export function WorkspacePreferencesProvider({ children }: { children: ReactNode }) {
  const { viewer, token } = useWorkspaceSession();
  // A new authenticated account gets a fresh provider, aborting previous requests.
  return <AccountPreferences key={viewer?.id ?? "signed-out"} token={viewer ? token : ""}>{children}</AccountPreferences>;
}
