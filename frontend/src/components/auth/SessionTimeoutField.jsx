import { useEffect, useMemo, useState } from "react";

// Idle sign-out times for one role. The role has a default. Each dashboard it can access can have
// its own time (blank = the role's default). A user is signed out after the lowest of them.

const DEFAULT_MINUTES = 30;
const toDraft = (v) => (v == null ? "" : String(v));
const validMinutes = (text) => text === "" || (/^\d+$/.test(text) && Number(text) >= 5 && Number(text) <= 480);

export default function SessionTimeoutField({ role, dashboards, accessibleCodes, onSave, saving }) {
  const [roleDraft, setRoleDraft] = useState(toDraft(role?.session_timeout_minutes));
  const [moduleDrafts, setModuleDrafts] = useState({});
  const [busy, setBusy] = useState(false);

  // Reset the drafts whenever another role is selected or saved values change
  useEffect(() => {
    setRoleDraft(toDraft(role?.session_timeout_minutes));
    setModuleDrafts(
      Object.fromEntries(
        Object.entries(role?.module_session_timeouts || {}).map(([k, v]) => [k, toDraft(v)]),
      ),
    );
  }, [role?.id, role?.session_timeout_minutes, JSON.stringify(role?.module_session_timeouts || {})]);

  const rows = useMemo(
    () => dashboards.filter((d) => accessibleCodes.includes(d.moduleCode)),
    [dashboards, accessibleCodes],
  );

  const allValid =
    validMinutes(roleDraft.trim()) && rows.every((d) => validMinutes((moduleDrafts[d.moduleCode] || "").trim()));

  // The time that really applies: the lowest of the dashboards this role can access
  const effective = useMemo(() => {
    const roleValue = roleDraft.trim() === "" ? null : Number(roleDraft.trim());
    const values = rows
      .map((d) => {
        const own = (moduleDrafts[d.moduleCode] || "").trim();
        return own === "" ? roleValue : Number(own);
      })
      .filter((v) => v != null);
    if (!values.length) return roleValue ?? DEFAULT_MINUTES;
    return Math.min(...values);
  }, [roleDraft, moduleDrafts, rows]);

  const save = async () => {
    const modules = Object.fromEntries(
      rows.map((d) => {
        const text = (moduleDrafts[d.moduleCode] || "").trim();
        return [d.moduleCode, text === "" ? null : Number(text)];
      }),
    );
    setBusy(true);
    try {
      await onSave({ role: roleDraft.trim() === "" ? null : Number(roleDraft.trim()), modules });
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="border-b border-slate-200 bg-white p-4 sm:p-5" aria-labelledby="session-timeout-title">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <h4 id="session-timeout-title" className="text-sm font-semibold text-slate-900">
            Session timeout for {role?.name || "this role"}
          </h4>
          <p className="mt-1 text-xs text-slate-500">
            Users are signed out after this many minutes without activity (5 to 480). Leave a field blank to use the role default. A user with several dashboards gets the lowest time among them.
          </p>
        </div>
        <div className="flex items-center gap-2 self-start">
          <label htmlFor="role-session-timeout" className="whitespace-nowrap text-xs font-medium text-slate-600">
            Role default
          </label>
          <input
            id="role-session-timeout"
            type="number" min={5} max={480} step={1}
            value={roleDraft}
            onChange={(e) => setRoleDraft(e.target.value)}
            placeholder={String(DEFAULT_MINUTES)}
            aria-invalid={!validMinutes(roleDraft.trim())}
            className="w-24 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-100"
          />
          <span className="text-xs text-slate-500">min</span>
        </div>
      </div>

      {rows.length > 0 ? (
        <div className="mt-4 grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
          {rows.map((d) => {
            const text = moduleDrafts[d.moduleCode] || "";
            return (
              <label key={d.moduleCode} className="flex items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2">
                <span className="min-w-0 truncate text-sm font-medium text-slate-700">{d.label}</span>
                <span className="flex shrink-0 items-center gap-1.5">
                  <input
                    type="number" min={5} max={480} step={1}
                    value={text}
                    placeholder={roleDraft.trim() || String(DEFAULT_MINUTES)}
                    onChange={(e) => setModuleDrafts((prev) => ({ ...prev, [d.moduleCode]: e.target.value }))}
                    aria-label={`${d.label} session timeout in minutes`}
                    className="w-20 rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm focus:border-indigo-500 focus:outline-none"
                  />
                  <span className="text-xs text-slate-500">min</span>
                </span>
              </label>
            );
          })}
        </div>
      ) : (
        <p className="mt-4 rounded-lg bg-slate-50 p-3 text-xs text-slate-500">
          This role has no dashboard access yet. Give it access in the grid below, then set a dashboard timeout here.
        </p>
      )}

      <div className="mt-4 flex flex-col gap-3 rounded-xl bg-indigo-50 p-3 text-sm text-indigo-900 sm:flex-row sm:items-center sm:justify-between">
        <span>Users of this role will be signed out after <strong>{effective} minutes</strong> of inactivity.</span>
        <button
          type="button"
          onClick={save}
          disabled={!allValid || busy}
          className="w-full rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50 sm:w-auto"
        >
          {busy ? "Saving…" : "Save session timeouts"}
        </button>
      </div>
      {!allValid && <p className="mt-2 text-xs text-rose-600">Each time must be a whole number from 5 to 480, or blank.</p>}
    </section>
  );
}
