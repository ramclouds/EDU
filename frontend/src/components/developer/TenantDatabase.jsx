import { useCallback, useEffect, useState } from "react";
import ExternalDatabaseFields, { EMPTY_EXTERNAL } from "./ExternalDatabaseFields";

// The school's database, as a short guided flow:
//   1. Connect   - enter the school's own database credentials (optional)
//   2. Test      - check the connection, the network, the encryption and the privileges
//   3. Prepare   - create the school's tables on the new database (never drops anything)
//   4. Move data - copy every row, verify each table's count, then switch the school over
// The school keeps using the platform server until step 4 completes.

const btn =
  "rounded-lg border px-3 py-2 text-xs font-medium sm:py-1.5 transition dark:border-slate-600 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-50";
const btnPrimary =
  "rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50";
const btnDanger =
  "rounded-lg border border-red-200 px-3 py-1.5 text-xs font-medium text-red-700 transition hover:bg-red-50 disabled:opacity-50 dark:border-red-900 dark:text-red-300 dark:hover:bg-red-950";

const fmt = (iso) => (iso ? new Date(iso).toLocaleString() : "—");

function Badge({ tone, children }) {
  const tones = {
    done: "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-200",
    current: "bg-indigo-100 text-indigo-700 dark:bg-indigo-900/40 dark:text-indigo-200",
    todo: "bg-gray-100 text-gray-500 dark:bg-slate-700 dark:text-gray-300",
    warn: "bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-200",
    bad: "bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-200",
    active: "bg-violet-100 text-violet-700 dark:bg-violet-900/40 dark:text-violet-200",
  };
  return <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${tones[tone] || tones.todo}`}>{children}</span>;
}

function Step({ number, title, state, badge, children }) {
  const ring = state === "done" ? "bg-emerald-500 text-white" : state === "current" ? "bg-indigo-600 text-white" : "bg-gray-200 text-gray-600 dark:bg-slate-700 dark:text-gray-300";
  return (
    <li className="flex gap-3">
      <div className="flex flex-col items-center">
        <span className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-bold ${ring}`}>
          {state === "done" ? "✓" : number}
        </span>
        <span className="mt-1 w-px flex-1 bg-gray-200 dark:bg-slate-700" aria-hidden="true" />
      </div>
      <div className="min-w-0 flex-1 space-y-3 pb-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm font-semibold text-gray-800 dark:text-gray-100">{title}</p>
          {badge}
        </div>
        {children}
      </div>
    </li>
  );
}

function TestReport({ report }) {
  return (
    <div className="space-y-1 rounded-xl border border-gray-100 bg-gray-50/60 p-3 text-xs dark:border-slate-700 dark:bg-slate-900/40">
      <p className={`font-semibold ${report.ok ? "text-emerald-700 dark:text-emerald-300" : "text-red-700 dark:text-red-300"}`}>
        {report.ok ? "All checks passed" : "A check failed"}
        {report.latency_ms != null && <span className="ml-2 font-normal text-gray-500">{report.latency_ms} ms</span>}
      </p>
      {report.steps.map((s) => (
        <p key={s.name} className="flex gap-2">
          <span className={s.ok ? "text-emerald-600" : "text-red-600"}>{s.ok ? "✓" : "✗"}</span>
          <span className="text-gray-700 dark:text-gray-200">{s.name}</span>
          {s.detail && <span className="min-w-0 break-words text-gray-500 dark:text-gray-400">— {s.detail}</span>}
        </p>
      ))}
    </div>
  );
}

function MoveProgress({ migration, busy, onReset }) {
  const entries = Object.entries(migration.progress || {});
  const copied = entries.reduce((n, [, v]) => n + (v.copied || 0), 0);
  const total = entries.reduce((n, [, v]) => n + (v.total || 0), 0);
  const pct = total ? Math.min(100, Math.round((copied / total) * 100)) : 0;
  return (
    <div className="space-y-2 rounded-xl border border-sky-200 bg-sky-50/60 p-3 dark:border-sky-900 dark:bg-sky-950/30">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="font-semibold text-sky-800 dark:text-sky-200">
          Moving data. The school is paused until this finishes.
          {migration.stale && <span className="ml-2 font-normal text-red-600">no progress for over 10 minutes</span>}
        </span>
        <span className="text-gray-600 dark:text-gray-300">{copied.toLocaleString()} / {total.toLocaleString()} rows · {pct}%</span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-white dark:bg-slate-800">
        <div className="h-full bg-gradient-to-r from-sky-500 to-indigo-500 transition-all" style={{ width: `${pct}%` }} />
      </div>
      <div className="max-h-40 space-y-0.5 overflow-y-auto text-[11px] text-gray-600 dark:text-gray-300">
        {entries.map(([table, v]) => (
          <p key={table} className="flex justify-between gap-2">
            <span className="font-mono">{table}</span>
            <span>{(v.copied || 0).toLocaleString()} / {(v.total || 0).toLocaleString()}</span>
          </p>
        ))}
      </div>
      {migration.stale && (
        <button type="button" disabled={busy} className={btnDanger} onClick={onReset}>Reset stuck move</button>
      )}
    </div>
  );
}

export default function TenantDatabase({ schoolId, api }) {
  const [schema, setSchema] = useState(null);
  const [conn, setConn] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [form, setForm] = useState(EMPTY_EXTERNAL);
  const [report, setReport] = useState(null);
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState(false);
  const [confirm, setConfirm] = useState(null); // { kind, text, ack }
  const [audit, setAudit] = useState(null);
  const [showAudit, setShowAudit] = useState(false);

  const dbRequest = api.dbRequest;

  const loadConn = useCallback(async () => {
    const r = await dbRequest(schoolId, "GET", "");
    if (r.ok) {
      setConn(r.body);
      setLoadError(null);
    } else {
      setLoadError(r.error || "Could not load the database settings");
    }
    return r.ok ? r.body : null;
  }, [dbRequest, schoolId]);

  const loadSchema = useCallback(async () => {
    setSchema(await api.loadDatabase(schoolId));
  }, [api, schoolId]);

  useEffect(() => {
    loadConn();
    loadSchema();
  }, [loadConn, loadSchema]);

  // Keep the progress live while data is moving.
  const moving = conn?.migration?.state === "running";
  useEffect(() => {
    if (!moving) return undefined;
    const timer = setInterval(() => {
      if (!document.hidden) loadConn();
    }, 5000);
    return () => clearInterval(timer);
  }, [moving, loadConn]);

  // Pre-fill the form from the saved settings. Never the password or the CA text.
  const s = conn?.settings;
  useEffect(() => {
    if (!s) return;
    setForm((f) => ({
      ...f,
      network: s.network || "auto",
      host: s.host || "",
      port: String(s.port || 3306),
      database_name: s.database_name || "",
      username: s.username || "",
      ssl_mode: s.ssl_mode || f.ssl_mode,
      compressed: Boolean(s.compressed),
      comment: s.comment || "",
      password: "",
      ca_pem: "",
      consent_name: "",
      consent_reference: "",
      consent_confirmed: false,
    }));
  }, [s?.host, s?.port, s?.database_name, s?.username, s?.network, s?.ssl_mode, s?.compressed, s?.comment]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!conn) {
    return (
      <section className="space-y-2 rounded-2xl border border-gray-100 bg-white p-5 shadow-sm dark:border-slate-700 dark:bg-slate-800">
        <p className="text-sm font-semibold text-gray-800 dark:text-gray-100">Database</p>
        {loadError ? (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">
            <span className="break-words">{loadError}</span>
            <button type="button" className={btn} onClick={loadConn}>Retry</button>
          </div>
        ) : (
          <p className="text-xs text-gray-400">Loading database settings…</p>
        )}
      </section>
    );
  }

  const actions = conn.actions || {};
  const active = Boolean(conn.active);
  const tenantId = conn.school?.tenant_id || "";
  const hasSettings = Boolean(s?.host);
  const failed = conn.migration?.state === "failed";
  const editForm = !active && (editing || !hasSettings);
  const canSaveConnection = Boolean(form.host.trim() && form.database_name.trim());

  // Where each step stands.
  const connectDone = hasSettings || active;
  const testDone = active || conn.status === "tested" || conn.status === "initialized";
  const prepareDone = active || conn.status === "initialized";
  const moveDone = active;
  const stepState = (done, previousDone) => (done ? "done" : previousDone ? "current" : "todo");
  const connectState = stepState(connectDone, true);
  const testState = stepState(testDone, connectDone);
  const prepareState = stepState(prepareDone, testDone);
  const moveState = stepState(moveDone, prepareDone);

  const runAction = async (method, sub, payload, message) => {
    setBusy(true);
    try {
      const r = await dbRequest(schoolId, method, sub, payload, message);
      if (r.body?.report) setReport(r.body.report);
      if (r.ok) {
        if (r.body?.school) setConn(r.body);
        else await loadConn();
        setConfirm(null);
        setEditing(false);
      }
      return r;
    } finally {
      setBusy(false);
    }
  };

  const save = async () => {
    const consent = {
      consent_name: form.consent_name,
      consent_reference: form.consent_reference,
      consent_confirmed: form.consent_confirmed,
    };
    const payload = active
      ? { password: form.password || undefined, comment: form.comment, ...consent }
      : {
          network: form.network,
          host: form.host,
          port: form.port,
          database_name: form.database_name,
          username: form.username,
          password: form.password || undefined,
          ssl_mode: form.ssl_mode,
          ca_pem: form.ca_pem || undefined,
          compressed: form.compressed,
          comment: form.comment,
          ...consent,
        };
    const r = await runAction("PUT", "", payload, active ? "Password updated" : "Connection saved");
    if (r.ok) setForm((f) => ({ ...f, password: "", ca_pem: "", consent_confirmed: false }));
  };

  const confirmReady =
    confirm && confirm.text.trim().toLowerCase() === tenantId.toLowerCase() && (confirm.kind !== "revert" || confirm.ack);

  const runConfirmed = async () => {
    if (!confirm || !confirmReady) return;
    if (confirm.kind === "move") {
      await runAction("POST", "/migrate", { mode: "move", confirm: confirm.text }, "Moving data. The school is paused until it finishes.");
    } else if (confirm.kind === "use_existing") {
      await runAction("POST", "/migrate", { mode: "use_existing", confirm: confirm.text }, "School now uses its own database");
    } else if (confirm.kind === "revert") {
      await runAction("POST", "/revert", { confirm: confirm.text, acknowledge_no_copy_back: confirm.ack }, "School switched back to the platform database");
    }
  };

  const toggleAudit = async () => {
    if (!showAudit) {
      const r = await dbRequest(schoolId, "GET", "/audit");
      if (r.ok) setAudit(r.body.entries || []);
    }
    setShowAudit((v) => !v);
  };

  const refreshSchema = async () => {
    setBusy(true);
    try {
      await api.updateDatabase(schoolId);
      await loadSchema();
    } finally {
      setBusy(false);
    }
  };

  const pending = schema?.pending;
  const changes = pending ? pending.created_tables.length + pending.added_columns.length : 0;
  const location = active ? `Own server · ${s?.host}` : "Platform server";

  const confirmBox = confirm && (
    <div className="space-y-3 rounded-xl border border-amber-300 bg-amber-50 p-4 dark:border-amber-800 dark:bg-amber-950/40">
      <p className="text-xs font-semibold text-amber-900 dark:text-amber-200">
        {confirm.kind === "move" && "Move all of this school's data to its own database?"}
        {confirm.kind === "use_existing" && "Switch this school to the existing database?"}
        {confirm.kind === "revert" && "Switch this school back to the platform database?"}
      </p>
      {confirm.kind === "move" && (
        <p className="text-xs text-amber-900 dark:text-amber-200">
          Every row is copied, each table is counted, and the school switches only if all counts match. The school is paused
          during the copy. If anything fails, the school stays on the platform server.
        </p>
      )}
      {confirm.kind === "revert" && (
        <label className="flex items-start gap-2 text-xs text-amber-900 dark:text-amber-200">
          <input type="checkbox" className="mt-0.5" checked={confirm.ack} onChange={(e) => setConfirm({ ...confirm, ack: e.target.checked })} />
          <span>I understand that data written to the school's database since activation is not copied back.</span>
        </label>
      )}
      <label className="block space-y-1">
        <span className="text-xs font-medium text-amber-900 dark:text-amber-200">Type the school's ID ({tenantId || "—"}) to confirm</span>
        <input className="input" value={confirm.text} onChange={(e) => setConfirm({ ...confirm, text: e.target.value })} autoComplete="off" />
      </label>
      <div className="flex gap-2">
        <button type="button" disabled={busy || !confirmReady} className={confirm.kind === "revert" ? btnDanger : btnPrimary} onClick={runConfirmed}>
          {busy ? "Working…" : "Confirm"}
        </button>
        <button type="button" className={btn} onClick={() => setConfirm(null)}>Cancel</button>
      </div>
    </div>
  );

  return (
    <section className="space-y-5 rounded-2xl border border-gray-100 bg-white p-5 shadow-sm dark:border-slate-700 dark:bg-slate-800">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="text-sm font-semibold text-gray-800 dark:text-gray-100">Database</h3>
          <p className="mt-0.5 text-xs text-gray-500 dark:text-gray-400">
            Optional. The school's data is on the platform server by default. Connect the school's own database server and move
            the data there whenever the school asks.
          </p>
        </div>
        {active ? <Badge tone="active">Own server · active</Badge> : <Badge tone="todo">Platform server</Badge>}
      </header>

      {/* Current location and health */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-gray-100 p-4 dark:border-slate-700">
        <div className="min-w-0 space-y-1">
          <p className="text-xs text-gray-500 dark:text-gray-400">Data is stored on</p>
          <p className="break-all text-sm font-semibold text-gray-800 dark:text-gray-100">{location}</p>
          {!active && conn.platform_database && <p className="break-all font-mono text-xs text-gray-500">{conn.platform_database}</p>}
          {active && <p className="text-xs text-gray-500">Since {fmt(conn.activated_at)}</p>}
          <p className="text-xs">
            {schema && !schema.reachable && <span className="text-red-600">{schema.error || "Not reachable"}</span>}
            {schema?.reachable && schema.up_to_date && <span className="text-emerald-600">Reachable · structure up to date</span>}
            {schema?.reachable && schema.up_to_date === false && (
              <span className="text-amber-600">Reachable · {changes} structure update{changes === 1 ? "" : "s"} available</span>
            )}
          </p>
          {pending?.skipped?.length > 0 && <p className="text-xs text-gray-500">Needs a hand-written migration: {pending.skipped.join("; ")}</p>}
        </div>
        {schema?.reachable && schema.up_to_date === false && (
          <button type="button" disabled={busy} className={btn} onClick={refreshSchema}>{busy ? "Updating…" : "Update structure"}</button>
        )}
      </div>

      {moving && (
        <MoveProgress migration={conn.migration} busy={busy} onReset={() => runAction("POST", "/migration/reset", undefined, "Stuck move reset")} />
      )}
      {failed && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">
          <p className="font-semibold">The last move did not finish. The school is still on its previous database.</p>
          <p className="mt-1 break-words">{conn.migration.error}</p>
          <p className="mt-1 opacity-80">Stopped {fmt(conn.migration.finished_at)}</p>
        </div>
      )}

      {/* The guided flow, for a school that is not yet on its own database */}
      {!active && (
        <ol className="space-y-0">
          <Step
            number={1}
            title="Enter the school's database credentials"
            state={connectState}
            badge={<Badge tone={connectDone ? "done" : "current"}>{connectDone ? "Saved" : "Needed"}</Badge>}
          >
            {hasSettings && !editForm ? (
              <div className="space-y-2 rounded-xl border border-gray-100 p-3 text-xs text-gray-600 dark:border-slate-700 dark:text-gray-300">
                <p><span className="text-gray-500">Host:</span> <span className="font-mono">{s.host}:{s.port}</span></p>
                <p><span className="text-gray-500">Database:</span> <span className="font-mono">{s.database_name}</span></p>
                <p><span className="text-gray-500">User:</span> {s.username || "none"} · <span className="text-gray-500">Password:</span> {s.has_password ? "saved (hidden)" : "none"}</p>
                <button type="button" className={btn} onClick={() => setEditing(true)}>Edit credentials</button>
              </div>
            ) : (
              <div className="space-y-4">
                <ExternalDatabaseFields
                  value={form}
                  onChange={(patch) => setForm((f) => ({ ...f, ...patch }))}
                  hasSavedPassword={Boolean(s?.has_password)}
                  hasSavedCa={Boolean(s?.has_ca)}
                />
                <div className="flex flex-wrap gap-2">
                  <button type="button" disabled={busy || !canSaveConnection} onClick={save} className={btnPrimary}>
                    {busy ? "Saving…" : "Save credentials"}
                  </button>
                  {hasSettings && <button type="button" disabled={busy} className={btn} onClick={() => setEditing(false)}>Cancel</button>}
                </div>
              </div>
            )}
          </Step>

          <Step
            number={2}
            title="Test the connection"
            state={testState}
            badge={
              <Badge tone={testDone ? "done" : connectDone ? "current" : "todo"}>
                {testDone ? "Verified" : connectDone ? "To do" : "Waiting"}
              </Badge>
            }
          >
            <p className="text-xs text-gray-500 dark:text-gray-400">
              Checks the network, encryption, sign-in, and that tables can be created. Nothing is changed.
            </p>
            <button type="button" disabled={busy || !connectDone || !actions.can_test} className={btn} onClick={() => runAction("POST", "/test", undefined, null)}>
              Test connection
            </button>
            {report && <TestReport report={report} />}
          </Step>

          <Step
            number={3}
            title="Prepare the school's tables"
            state={prepareState}
            badge={<Badge tone={prepareDone ? "done" : testDone ? "current" : "todo"}>{prepareDone ? "Ready" : testDone ? "To do" : "Waiting"}</Badge>}
          >
            <p className="text-xs text-gray-500 dark:text-gray-400">
              Creates the empty tables on the school's database. Existing tables are kept; nothing is deleted.
            </p>
            <button
              type="button"
              disabled={busy || !actions.can_initialize}
              className={btn}
              onClick={() => runAction("POST", "/initialize", undefined, "Tables are ready on the school's database")}
            >
              Prepare tables
            </button>
          </Step>

          <Step
            number={4}
            title="Move all data to the school's database"
            state={moveState}
            badge={<Badge tone={moveDone ? "active" : prepareDone ? "current" : "todo"}>{moveDone ? "Done" : prepareDone ? "Ready" : "Waiting"}</Badge>}
          >
            <p className="text-xs text-gray-500 dark:text-gray-400">
              Copies every row, checks each table's count, then switches the school over. The school is paused during the copy.
              Choose <strong>Use existing database</strong> only if the school's current data is already on that database.
            </p>
            <div className="flex flex-wrap gap-2">
              <button type="button" disabled={busy || !actions.can_move || moving} className={btnPrimary} onClick={() => setConfirm({ kind: "move", text: "", ack: false })}>
                Move all data…
              </button>
              <button type="button" disabled={busy || !actions.can_use_existing || moving} className={btn} onClick={() => setConfirm({ kind: "use_existing", text: "", ack: false })}>
                Use existing database…
              </button>
            </div>
          </Step>
        </ol>
      )}

      {confirm && confirmBox}

      {/* Own server in use */}
      {active && (
        <div className="space-y-4">
          <div className="rounded-xl border border-violet-200 bg-violet-50 p-4 text-xs text-violet-800 dark:border-violet-900 dark:bg-violet-950/40 dark:text-violet-200">
            All of this school's data is on its own database. Connection details are locked so live data cannot be pointed somewhere
            else by mistake. To rotate the password, enter the new one below. It is tested before it is saved.
          </div>
          <div className="space-y-3 rounded-xl border border-gray-100 p-4 dark:border-slate-700">
            <label className="block space-y-1">
              <span className="text-xs font-medium text-gray-600 dark:text-gray-300">New database password</span>
              <input className="input" type="password" value={form.password} onChange={(e) => setForm((f) => ({ ...f, password: e.target.value }))} autoComplete="new-password" />
            </label>
            <label className="block space-y-1">
              <span className="text-xs font-medium text-gray-600 dark:text-gray-300">Comment</span>
              <input className="input" value={form.comment} maxLength={255} onChange={(e) => setForm((f) => ({ ...f, comment: e.target.value }))} />
            </label>
            <button type="button" disabled={busy || (!form.password && form.comment === (s?.comment || ""))} onClick={save} className={btnPrimary}>
              {busy ? "Saving…" : "Save changes"}
            </button>
          </div>
          {actions.can_revert && (
            <div className="space-y-2 rounded-xl border border-gray-100 p-4 dark:border-slate-700">
              <p className="text-xs font-semibold text-gray-700 dark:text-gray-200">Move data back to the platform server</p>
              <p className="text-xs text-gray-500 dark:text-gray-400">Data written to the school's database since it was activated is not copied back.</p>
              <button type="button" disabled={busy} className={btnDanger} onClick={() => setConfirm({ kind: "revert", text: "", ack: false })}>Switch back…</button>
            </div>
          )}
          {confirm && confirmBox}
        </div>
      )}

      {/* Audit trail */}
      <div className="border-t border-gray-100 pt-3 dark:border-slate-700">
        <button type="button" className="text-xs font-medium text-indigo-600 hover:underline dark:text-indigo-300" onClick={toggleAudit}>
          {showAudit ? "Hide" : "Show"} database history
        </button>
        {showAudit && audit && (
          <ul className="mt-2 max-h-56 space-y-1 overflow-y-auto text-xs">
            {audit.length === 0 && <li className="text-gray-500">No entries yet.</li>}
            {audit.map((e) => (
              <li key={e.id} className="flex flex-wrap gap-x-2 text-gray-600 dark:text-gray-300">
                <span className="text-gray-400">{fmt(e.created_at)}</span>
                <span className="font-mono">{e.action}</span>
                <span>{e.developer}</span>
                {e.detail && <span className="min-w-0 break-words text-gray-500">— {e.detail}</span>}
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
