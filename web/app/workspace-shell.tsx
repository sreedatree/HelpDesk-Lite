"use client";

import { useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";
import { usePathname, useRouter } from "next/navigation";
import { useWorkspacePreferences } from "./workspace-preferences";
import { useWorkspaceSession } from "./workspace-session";

const subscribeToHydration = () => () => {};

export default function WorkspaceShell({ children }: { children: ReactNode }) {
  const session = useWorkspaceSession();
  const { token, viewer, entraConfig, switchAccount } = session;
  const router = useRouter();
  const pathname = usePathname();
  const hydrated = useSyncExternalStore(subscribeToHydration, () => true, () => false);
  const [draft, setDraft] = useState("");
  const { preferences, loading, saving, save, error } = useWorkspacePreferences();
  const collapsed = preferences.sidebar_collapsed;
  const previous = useRef(pathname);
  const main = useRef<HTMLElement>(null);
  useEffect(() => {
    if (previous.current === pathname) return;
    previous.current = pathname;
    if (!pathname.startsWith("/tickets/")) main.current?.focus();
  }, [pathname]);

  const links = [
    { name: "Dashboard", icon: "⌂", href: "/dashboard" },
    { name: "Tickets", icon: "▤", href: "/tickets" },
    ...(viewer?.role === "admin" ? [
      { name: "Manage accounts", icon: "○", href: "/admin/accounts" },
      { name: "Manage teams", icon: "♧", href: "/admin/teams" },
      { name: "Manage categories", icon: "◇", href: "/admin/categories" },
      { name: "Archived tickets", icon: "▣", href: "/admin/archive" },
    ] : []),
    { name: "Settings", icon: "⚙", href: "/settings" },
  ];
  function navigate(href: string) {
    const query = session.queueReturn().split("?")[1];
    router.push(href === "/tickets" ? "/tickets" + (query ? "?" + query : "") : href);
  }
  const signOutLabel = entraConfig ? "Sign out of HelpDesk" : "Switch account";

  return <>
    <a className="skip-link" href="#main-content" onClick={event => {
      event.preventDefault(); main.current?.focus();
    }}>Skip to main content</a>
    {!viewer && <header className="shell"><span className="brand-mark" aria-hidden="true">H</span> HelpDesk Lite</header>}
    <div className={viewer ? "workspace" : undefined} data-collapsed={collapsed} data-theme={viewer ? preferences.theme : "light"} data-density={preferences.density}>
      {viewer && <aside className="workspace-sidebar" aria-label="Workspace sidebar">
        <div className="workspace-brand"><span className="brand-mark" aria-hidden="true">H</span><span className="nav-label">HelpDesk Lite</span>
          <button type="button" className="sidebar-toggle" aria-label={collapsed ? "Expand navigation" : "Collapse navigation"}
            aria-expanded={!collapsed} aria-controls="workspace-navigation" disabled={loading || saving} onClick={() => void save({ sidebar_collapsed: !collapsed })}>{collapsed ? "›" : "‹"}</button>
        </div>
        <nav id="workspace-navigation" aria-label="Workspace navigation">
          {links.map(link => {
            const active = link.href === "/tickets" ? pathname === "/" || pathname.startsWith("/tickets") : pathname === link.href;
            return <button key={link.href} type="button" className="workspace-nav-item" aria-label={link.name}
              aria-current={active ? "page" : undefined} title={link.name} onClick={() => navigate(link.href)}>
              <span className="nav-icon" aria-hidden="true">{link.icon}</span><span className="nav-label">{link.name}</span>
            </button>;
          })}
        </nav>
        <div className="workspace-account">
          <button type="button" className="theme-toggle" aria-label="Toggle theme (light or dark mode)" title="Toggle theme (light or dark mode)" disabled={loading || saving} onClick={() => {
            const dark = preferences.theme === "dark" || (preferences.theme === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches);
            void save({ theme: dark ? "light" : "dark" });
          }}><span aria-hidden="true">◐</span> <span className="nav-label">Toggle theme</span></button>
          {error && <p className="preference-error" role="status">{error}</p>}
          <span className="nav-label">{viewer.role === "admin" ? "Administrator" : viewer.role === "agent" ? "Support agent" : "Requester"}</span>
          <button type="button" aria-label={signOutLabel} title={signOutLabel} onClick={switchAccount}><span aria-hidden="true">↪</span> <span className="nav-label">{signOutLabel}</span></button>
        </div>
      </aside>}
      <main ref={main} id="main-content" tabIndex={-1}>
        {viewer ? children : <>
          <div className="heading"><div><h1>My Tickets</h1><p>Track your campus IT requests and their status.</p></div></div>
          {token ? <section className="panel sign-in" aria-label="Ticket list">
            <p role="alert">{session.accessError || "Couldn’t load your account."}</p>
            <button type="button" onClick={switchAccount}>{signOutLabel}</button>
          </section> : entraConfig ? <section className="panel sign-in" aria-label="Microsoft sign-in">
            <h2>Sign in with Microsoft</h2><p>Use an assigned account in our Microsoft Entra directory.</p>
            {session.signInError && <p role="alert">{session.signInError}</p>}
            <button className="primary" type="button" disabled={!session.microsoftReady || session.pending} onClick={() => void session.signInMicrosoft()}>
              {session.pending ? "Signing in…" : "Sign in with Microsoft"}
            </button>
          </section> : <form className="panel sign-in" onSubmit={event => {
            event.preventDefault(); void session.connect(draft); setDraft("");
          }}>
            <h2>Connect a local account</h2>
            <p>Use a Maya, Leo, Jo, Kim, or Ari token printed in the FastAPI terminal. A saved search link will be restored after sign-in.</p>
            <label htmlFor="local-token">Local Swagger token</label>
            <div className="form-row">
              <input id="local-token" type="password" autoComplete="off" value={draft} onChange={event => setDraft(event.target.value)} disabled={!hydrated || session.pending} required />
              <button className="primary" type="submit" disabled={!hydrated || session.pending}>View tickets</button>
            </div>
          </form>}
        </>}
      </main>
    </div>
  </>;
}
