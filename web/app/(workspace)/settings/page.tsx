"use client";

import { defaultPreferences, useWorkspacePreferences } from "../../workspace-preferences";
import { useWorkspaceSession } from "../../workspace-session";

export default function Settings() {
  const { viewer, entraConfig } = useWorkspaceSession();
  const { preferences, loading, saving, error, saved, save, retry } = useWorkspacePreferences();
  const busy = loading || saving;
  return <>
    <div className="heading"><div><h1>Settings</h1><p>Make HelpDesk Lite work the way you like.</p></div></div>
    <section className="panel settings-panel" aria-labelledby="appearance-heading">
      <div className="settings-heading"><h2 id="appearance-heading">Appearance</h2><p>Changes apply immediately and are saved to your account.</p></div>
      <fieldset disabled={busy} className="settings-fieldset">
        <legend>Theme</legend>
        <div className="theme-options">
          {(["light", "dark", "system"] as const).map(theme => <label className="theme-option" key={theme}>
            <input type="radio" name="theme" value={theme} checked={preferences.theme === theme} onChange={() => void save({ theme })} />
            <span className={`theme-preview theme-preview-${theme}`} aria-hidden="true"><span/><span><i/><i/><i/></span></span>
            <span>{theme === "system" ? "System" : theme === "light" ? "Light" : "Dark"}</span>
          </label>)}
        </div>
      </fieldset>
      <div className="settings-row"><div><label htmlFor="workspace-density">Display density</label><p>Choose comfortable spacing or a more compact ticket list.</p></div>
        <select id="workspace-density" disabled={busy} value={preferences.density} onChange={e => void save({ density: e.target.value === "compact" ? "compact" : "comfortable" })}>
          <option value="comfortable">Comfortable</option><option value="compact">Compact</option>
        </select>
      </div>
      <div className="settings-row"><div><label htmlFor="collapsed-sidebar">Collapse sidebar</label><p>Keep more room for the main content.</p></div>
        <input id="collapsed-sidebar" type="checkbox" checked={preferences.sidebar_collapsed} disabled={busy} onChange={e => void save({ sidebar_collapsed: e.target.checked })}/>
      </div>
      <div className="settings-footer"><button type="button" disabled={busy} onClick={() => void save(defaultPreferences)}>Reset to defaults</button>
        <span role="status">{loading ? "Loading preferences…" : saving ? "Saving…" : saved ? "Preferences saved." : ""}</span></div>
      {error && <div className="settings-row"><p role="alert">{error}</p><button type="button" disabled={busy} onClick={retry}>Reload saved preferences</button></div>}
    </section>
    <section className="panel settings-panel" aria-labelledby="account-heading"><h2 id="account-heading">Account</h2>
      <p>Role: {viewer?.role}</p><p>Sign-in: {entraConfig ? "Microsoft" : "Local development"}</p></section>
  </>;
}
