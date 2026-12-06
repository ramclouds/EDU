import { useCallback, useEffect, useMemo, useState } from "react";
import { BASE_URL } from "../../config/appConfig";
import { formatPaidAt } from "../../lib/formatWhen";

// Fee reports: one filter bar drives every card, table, chart and download, so the numbers
// always agree. Cards open the students or payments behind them. Reports can be downloaded as
// CSV or shared by email and in the app with a summary.

const MODES = ["Cash", "Card", "UPI", "Bank Transfer", "Cheque", "Online"];
const CARDS = [
  ["collected_today", "bi-cash-coin", "emerald"],
  ["collected_month", "bi-calendar-month", "indigo"],
  ["collected_year", "bi-calendar-range", "indigo"],
  ["payments_today", "bi-receipt", "sky"],
  ["pending_all", "bi-hourglass-split", "amber"],
  ["overdue", "bi-exclamation-triangle", "rose"],
  ["students_pending", "bi-people", "violet"],
];
const TONES = {
  emerald: "from-emerald-500 to-teal-600",
  indigo: "from-indigo-500 to-violet-600",
  sky: "from-sky-500 to-cyan-600",
  amber: "from-amber-500 to-orange-500",
  rose: "from-rose-500 to-red-600",
  violet: "from-violet-500 to-fuchsia-600",
};
const EMPTY_FILTERS = {
  scope: "school", division_id: "", section_id: "", student_id: "", batch_id: "",
  academic_year: "", date_from: "", date_to: "", payment_mode: "", collected_by: "",
};

const money = (v) =>
  `₹${Number(v || 0).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const field = "w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900 dark:text-gray-100";
const btn = "rounded-lg px-3 py-2 text-sm font-semibold transition disabled:opacity-50";
const btnPrimary = `${btn} bg-indigo-600 text-white hover:bg-indigo-700`;
const btnQuiet = `${btn} border border-gray-300 text-gray-700 hover:bg-gray-50 dark:border-slate-600 dark:text-gray-200 dark:hover:bg-slate-700`;

function filenameFrom(res, fallback) {
  const cd = res.headers.get("Content-Disposition") || "";
  const m = cd.match(/filename="([^"]+)"/);
  return m ? m[1] : fallback;
}

export default function FeeReportsPanel({ fetchWithAuth, showToast }) {
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [targets, setTargets] = useState({ batches: [], divisions: [], sections: [] });
  const [summary, setSummary] = useState(null);
  const [tab, setTab] = useState("statement");
  const [table, setTable] = useState({ rows: [], total: 0 });
  const [loading, setLoading] = useState(false);
  const [drill, setDrill] = useState(null);
  const [shareOpen, setShareOpen] = useState(false);
  const [studentQuery, setStudentQuery] = useState("");
  const [studentResults, setStudentResults] = useState([]);
  const [studentLabel, setStudentLabel] = useState("");
  const [collectors, setCollectors] = useState([]);

  const query = useMemo(() => {
    const p = new URLSearchParams();
    Object.entries(filters).forEach(([k, v]) => {
      if (v !== "" && v !== null && v !== undefined) p.set(k, v);
    });
    return p.toString();
  }, [filters]);

  const setFilter = (key, value) => setFilters((f) => ({ ...f, [key]: value }));
  const resetFilters = () => {
    setFilters(EMPTY_FILTERS);
    setStudentLabel("");
    setStudentQuery("");
  };

  // Staff who have recorded payments, for the "Collected by" filter
  useEffect(() => {
    (async () => {
      const res = await fetchWithAuth(`${BASE_URL}/accounts/fee-reports/collectors`);
      const data = await res.json().catch(() => null);
      if (res.ok && data?.success) setCollectors(data.collectors || []);
    })();
  }, [fetchWithAuth]);

  // Classes, sections and batches for the filters
  useEffect(() => {
    (async () => {
      const res = await fetchWithAuth(`${BASE_URL}/accounts/fee-targets`);
      const data = await res.json().catch(() => null);
      if (res.ok && data) setTargets({ batches: data.batches || [], divisions: data.divisions || [], sections: data.sections || [] });
    })();
  }, [fetchWithAuth]);

  const loadSummary = useCallback(async () => {
    setLoading(true);
    const res = await fetchWithAuth(`${BASE_URL}/accounts/fee-reports/summary?${query}`);
    const data = await res.json().catch(() => null);
    if (res.ok && data?.success) setSummary(data);
    else showToast?.(data?.error || "Could not load the fee summary", "error");
    setLoading(false);
  }, [fetchWithAuth, query, showToast]);

  const loadTable = useCallback(async () => {
    const path = tab === "pending" ? "pending" : "statement";
    const res = await fetchWithAuth(`${BASE_URL}/accounts/fee-reports/${path}?${query}`);
    const data = await res.json().catch(() => null);
    if (res.ok && data?.success) setTable({ rows: data.rows, total: data.total });
    else showToast?.(data?.error || "Could not load the list", "error");
  }, [fetchWithAuth, query, tab, showToast]);

  useEffect(() => {
    const t = setTimeout(loadSummary, 250);
    return () => clearTimeout(t);
  }, [loadSummary]);

  useEffect(() => {
    if (tab === "trends") return;
    const t = setTimeout(loadTable, 250);
    return () => clearTimeout(t);
  }, [loadTable, tab]);

  // Student search for the student scope
  useEffect(() => {
    if (filters.scope !== "student" || studentQuery.trim().length < 2) {
      setStudentResults([]);
      return undefined;
    }
    const t = setTimeout(async () => {
      const p = new URLSearchParams({ q: studentQuery.trim() });
      if (filters.batch_id) p.set("batch_id", filters.batch_id);
      const res = await fetchWithAuth(`${BASE_URL}/accounts/fee-targets/students?${p.toString()}`);
      const data = await res.json().catch(() => null);
      if (res.ok && data?.success) setStudentResults(data.students || []);
    }, 250);
    return () => clearTimeout(t);
  }, [studentQuery, filters.scope, filters.batch_id, fetchWithAuth]);

  const download = async (path, fallback) => {
    const res = await fetchWithAuth(`${BASE_URL}/accounts/fee-reports/${path}${path.includes("?") ? "&" : "?"}${query}&format=csv`);
    if (!res.ok) {
      const data = await res.json().catch(() => null);
      showToast?.(data?.error || "Could not download the file", "error");
      return;
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filenameFrom(res, fallback);
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  const openDrill = async (metric) => {
    const res = await fetchWithAuth(`${BASE_URL}/accounts/fee-reports/drilldown?metric=${metric}&${query}`);
    const data = await res.json().catch(() => null);
    if (res.ok && data?.success) setDrill({ metric, ...data });
    else showToast?.(data?.error || "Could not open this card", "error");
  };

  const downloadDrill = async () => {
    if (!drill) return;
    await download(`drilldown?metric=${drill.metric}`, `${drill.metric}.csv`);
  };

  const cards = summary?.cards || {};
  const trends = summary?.trends;
  const maxDaily = Math.max(1, ...(trends?.daily || []).map((d) => d.amount));
  const scopeNeedsClass = filters.scope === "class" || filters.scope === "section";

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl font-bold text-gray-900 dark:text-white">Fee reports</h2>
          <p className="text-sm text-gray-500 dark:text-gray-400">
            {summary ? `Showing: ${summary.description}` : "Loading…"}
            {loading && <span className="ml-2 text-indigo-500">updating…</span>}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className={btnQuiet} onClick={() => setShareOpen(true)}>
            <i className="bi bi-share mr-1" /> Share report
          </button>
          <button
            type="button"
            className={btnPrimary}
            onClick={() => download(tab === "pending" ? "pending" : "statement", tab === "pending" ? "pending-fees.csv" : "fee-statement.csv")}
          >
            <i className="bi bi-download mr-1" /> Download CSV
          </button>
        </div>
      </div>

      {/* Filters */}
      <div className="rounded-2xl border border-gray-100 bg-white p-4 shadow-sm dark:border-slate-700 dark:bg-slate-800">
        <div className="grid gap-3 md:grid-cols-4">
          <label className="text-xs font-medium text-gray-600 dark:text-gray-300">
            Report for
            <select className={`${field} mt-1`} value={filters.scope} onChange={(e) => setFilters({ ...EMPTY_FILTERS, scope: e.target.value, batch_id: filters.batch_id, academic_year: filters.academic_year, date_from: filters.date_from, date_to: filters.date_to, payment_mode: filters.payment_mode })}>
              <option value="school">Whole school</option>
              <option value="class">A class</option>
              <option value="section">A class and section</option>
              <option value="student">One student</option>
            </select>
          </label>

          {scopeNeedsClass && (
            <label className="text-xs font-medium text-gray-600 dark:text-gray-300">
              Class
              <select className={`${field} mt-1`} value={filters.division_id} onChange={(e) => setFilter("division_id", e.target.value)}>
                <option value="">Choose a class</option>
                {targets.divisions.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
              </select>
            </label>
          )}

          {filters.scope === "section" && (
            <label className="text-xs font-medium text-gray-600 dark:text-gray-300">
              Section
              <select className={`${field} mt-1`} value={filters.section_id} onChange={(e) => setFilter("section_id", e.target.value)}>
                <option value="">Choose a section</option>
                {targets.sections.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </label>
          )}

          {filters.scope === "student" && (
            <div className="text-xs font-medium text-gray-600 dark:text-gray-300">
              Student
              <input className={`${field} mt-1`} placeholder="Type a name or ID" value={studentQuery} onChange={(e) => setStudentQuery(e.target.value)} />
              {studentResults.length > 0 && (
                <ul className="mt-1 max-h-40 overflow-y-auto rounded-lg border border-gray-200 bg-white text-sm shadow dark:border-slate-600 dark:bg-slate-900">
                  {studentResults.map((s) => (
                    <li key={s.id}>
                      <button
                        type="button"
                        className="block w-full px-3 py-2 text-left hover:bg-indigo-50 dark:hover:bg-slate-700"
                        onClick={() => {
                          setFilter("student_id", s.id);
                          setStudentLabel(`${s.name} (${s.student_id}, ${s.class_name})`);
                          setStudentResults([]);
                          setStudentQuery("");
                        }}
                      >
                        {s.name} <span className="text-gray-500">{s.student_id} · {s.class_name}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              {studentLabel && <p className="mt-1 text-indigo-600 dark:text-indigo-300">{studentLabel}</p>}
            </div>
          )}

          <label className="text-xs font-medium text-gray-600 dark:text-gray-300">
            Academic year batch
            <select className={`${field} mt-1`} value={filters.batch_id} onChange={(e) => setFilter("batch_id", e.target.value)}>
              <option value="">All batches</option>
              {targets.batches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
          </label>

          <label className="text-xs font-medium text-gray-600 dark:text-gray-300">
            From date
            <input type="date" className={`${field} mt-1`} value={filters.date_from} onChange={(e) => setFilter("date_from", e.target.value)} />
          </label>

          <label className="text-xs font-medium text-gray-600 dark:text-gray-300">
            To date
            <input type="date" className={`${field} mt-1`} value={filters.date_to} onChange={(e) => setFilter("date_to", e.target.value)} />
          </label>

          <label className="text-xs font-medium text-gray-600 dark:text-gray-300">
            Payment mode
            <select className={`${field} mt-1`} value={filters.payment_mode} onChange={(e) => setFilter("payment_mode", e.target.value)}>
              <option value="">All modes</option>
              {MODES.map((m) => <option key={m} value={m}>{m}</option>)}
            </select>
          </label>

          <label className="text-xs font-medium text-gray-600 dark:text-gray-300">
            Collected by
            <select className={`${field} mt-1`} value={filters.collected_by} onChange={(e) => setFilter("collected_by", e.target.value)}>
              <option value="">Anyone</option>
              {collectors.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </label>

          <div className="flex items-end">
            <button type="button" className={`${btnQuiet} w-full`} onClick={resetFilters}>Clear filters</button>
          </div>
        </div>
      </div>

      {/* Cards: each one opens the records behind it */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {CARDS.map(([key, icon, tone]) => {
          const c = cards[key];
          return (
            <button
              key={key}
              type="button"
              onClick={() => openDrill(key)}
              className={`group rounded-2xl bg-gradient-to-br ${TONES[tone]} p-4 text-left text-white shadow-sm transition hover:-translate-y-0.5 hover:shadow-lg`}
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium opacity-90">{c?.label || "…"}</span>
                <i className={`bi ${icon} opacity-80`} />
              </div>
              <div className="mt-2 text-2xl font-bold">
                {key === "students_pending" || key === "payments_today" ? c?.value ?? "—" : money(c?.value)}
              </div>
              <div className="mt-1 text-xs opacity-80">
                {c ? `${c.count} record${c.count === 1 ? "" : "s"} · click to view` : "click to view"}
              </div>
            </button>
          );
        })}
      </div>

      {/* Tabs */}
      <div className="flex gap-2 border-b border-gray-200 dark:border-slate-700">
        {[["statement", "Payment statement"], ["pending", "Pending fees"], ["trends", "Trends"]].map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${tab === key ? "border-indigo-600 text-indigo-600 dark:text-indigo-300" : "border-transparent text-gray-500 hover:text-gray-800 dark:text-gray-400"}`}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "trends" ? (
        <div className="grid gap-4 lg:grid-cols-3">
          <div className="rounded-2xl border border-gray-100 bg-white p-4 shadow-sm lg:col-span-3 dark:border-slate-700 dark:bg-slate-800">
            <h3 className="mb-3 text-sm font-semibold text-gray-800 dark:text-gray-100">Daily collection, last 31 days</h3>
            <div className="flex h-40 items-end gap-1">
              {(trends?.daily || []).map((d) => (
                <div key={d.period} className="group relative flex-1">
                  <div className="rounded-t bg-indigo-500 transition group-hover:bg-indigo-400" style={{ height: `${(d.amount / maxDaily) * 100}%`, minHeight: d.amount ? 3 : 0 }} />
                  <div className="pointer-events-none absolute bottom-full left-1/2 mb-1 hidden -translate-x-1/2 whitespace-nowrap rounded bg-gray-900 px-2 py-1 text-xs text-white group-hover:block">
                    {d.period}: {money(d.amount)}
                  </div>
                </div>
              ))}
            </div>
          </div>
          <TrendTable title="Monthly collection, last 12 months" rows={trends?.monthly || []} />
          <TrendTable title="Yearly collection" rows={trends?.yearly || []} />
          <div className="rounded-2xl border border-gray-100 bg-white p-4 shadow-sm dark:border-slate-700 dark:bg-slate-800">
            <h3 className="mb-3 text-sm font-semibold text-gray-800 dark:text-gray-100">By payment mode and collector</h3>
            <ul className="space-y-1 text-sm">
              {Object.entries(summary?.by_mode || {}).map(([k, v]) => (
                <li key={`m-${k}`} className="flex justify-between"><span>{k || "—"}</span><span>{money(v)}</span></li>
              ))}
              {Object.entries(summary?.by_collector || {}).map(([k, v]) => (
                <li key={`c-${k}`} className="flex justify-between text-gray-600 dark:text-gray-300"><span>Collected by {k}</span><span>{money(v)}</span></li>
              ))}
            </ul>
          </div>
        </div>
      ) : (
        <div className="overflow-hidden rounded-2xl border border-gray-100 bg-white shadow-sm dark:border-slate-700 dark:bg-slate-800">
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead className="bg-gray-50 text-left text-xs uppercase tracking-wide text-gray-500 dark:bg-slate-900 dark:text-gray-400">
                {tab === "pending" ? (
                  <tr>
                    <th className="px-4 py-3">Student</th><th className="px-4 py-3">Class</th><th className="px-4 py-3">Fee</th>
                    <th className="px-4 py-3">Due date</th><th className="px-4 py-3">Status</th><th className="px-4 py-3 text-right">Balance</th>
                  </tr>
                ) : (
                  <tr>
                    <th className="px-4 py-3">Date and time</th><th className="px-4 py-3">Receipt</th><th className="px-4 py-3">Student</th>
                    <th className="px-4 py-3">Fee</th><th className="px-4 py-3">Mode</th><th className="px-4 py-3">Collected by</th>
                    <th className="px-4 py-3 text-right">Amount</th>
                  </tr>
                )}
              </thead>
              <tbody className="divide-y divide-gray-100 dark:divide-slate-700">
                {table.rows.length === 0 && (
                  <tr><td colSpan={7} className="px-4 py-10 text-center text-gray-500">No records for these filters.</td></tr>
                )}
                {table.rows.map((r, i) => (
                  tab === "pending" ? (
                    <tr key={`p-${i}`}>
                      <td className="px-4 py-3"><div className="font-medium">{r.student_name}</div><div className="text-xs text-gray-500">{r.student_code}</div></td>
                      <td className="px-4 py-3">{r.class_name}</td>
                      <td className="px-4 py-3">{r.fee}{r.sequence ? ` · #${r.sequence}` : ""}</td>
                      <td className="px-4 py-3">{r.due_date}</td>
                      <td className="px-4 py-3"><span className={`rounded-full px-2 py-0.5 text-xs font-medium ${r.status === "Overdue" ? "bg-rose-100 text-rose-700" : "bg-amber-100 text-amber-700"}`}>{r.status}</span></td>
                      <td className="px-4 py-3 text-right font-semibold">{money(r.balance)}</td>
                    </tr>
                  ) : (
                    <tr key={`s-${r.receipt}-${i}`}>
                      <td className="px-4 py-3 whitespace-nowrap">{formatPaidAt(r.paid_at_iso, r.payment_date)}</td>
                      <td className="px-4 py-3 font-mono text-xs">{r.receipt}</td>
                      <td className="px-4 py-3"><div className="font-medium">{r.student_name}</div><div className="text-xs text-gray-500">{r.student_code} · {r.class_name}</div></td>
                      <td className="px-4 py-3">{r.fee}</td>
                      <td className="px-4 py-3">{r.payment_mode}{r.reference ? <div className="text-xs text-gray-500">{r.reference}</div> : null}</td>
                      <td className="px-4 py-3">{r.collected_by || "—"}</td>
                      <td className="px-4 py-3 text-right font-semibold">{money(r.amount)}</td>
                    </tr>
                  )
                ))}
              </tbody>
              {table.rows.length > 0 && (
                <tfoot className="bg-gray-50 text-sm font-semibold dark:bg-slate-900">
                  <tr>
                    <td colSpan={tab === "pending" ? 5 : 6} className="px-4 py-3 text-right">Total</td>
                    <td className="px-4 py-3 text-right">{money(table.total)}</td>
                  </tr>
                </tfoot>
              )}
            </table>
          </div>
        </div>
      )}

      {/* Drill-down: the students or payments behind a card */}
      {drill && (
        <div className="fixed inset-0 z-[120] flex items-center justify-center bg-black/50 p-4" onClick={() => setDrill(null)}>
          <div className="flex max-h-[88vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl dark:bg-slate-800" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between border-b border-gray-100 p-4 dark:border-slate-700">
              <div>
                <h3 className="text-lg font-semibold text-gray-900 dark:text-white">{drill.title}</h3>
                <p className="text-xs text-gray-500">{summary?.description} · {drill.rows.length} record(s)</p>
              </div>
              <div className="flex gap-2">
                <button type="button" className={btnPrimary} onClick={downloadDrill}><i className="bi bi-download mr-1" />CSV</button>
                <button type="button" className={btnQuiet} onClick={() => setDrill(null)}>Close</button>
              </div>
            </div>
            <div className="overflow-auto">
              <table className="min-w-full text-sm">
                <thead className="sticky top-0 bg-gray-50 text-left text-xs uppercase text-gray-500 dark:bg-slate-900">
                  <tr>{drill.columns.map((c) => <th key={c.key} className="px-3 py-2">{c.label}</th>)}</tr>
                </thead>
                <tbody className="divide-y divide-gray-100 dark:divide-slate-700">
                  {drill.rows.length === 0 && <tr><td className="px-3 py-8 text-center text-gray-500" colSpan={drill.columns.length}>Nothing here.</td></tr>}
                  {drill.rows.map((r, i) => (
                    <tr key={i}>
                      {drill.columns.map((c) => (
                        <td key={c.key} className="px-3 py-2">{["amount", "balance", "paid", "total"].includes(c.key) || c.key === "balance" ? money(r[c.key]) : String(r[c.key] ?? "")}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {shareOpen && (
        <ShareDialog
          fetchWithAuth={fetchWithAuth}
          showToast={showToast}
          filters={filters}
          summary={summary}
          onClose={() => setShareOpen(false)}
        />
      )}
    </div>
  );
}

function TrendTable({ title, rows }) {
  return (
    <div className="rounded-2xl border border-gray-100 bg-white p-4 shadow-sm dark:border-slate-700 dark:bg-slate-800">
      <h3 className="mb-3 text-sm font-semibold text-gray-800 dark:text-gray-100">{title}</h3>
      <table className="min-w-full text-sm">
        <tbody className="divide-y divide-gray-100 dark:divide-slate-700">
          {rows.map((r) => (
            <tr key={r.period}>
              <td className="py-1.5">{r.period}</td>
              <td className="py-1.5 text-right font-medium">{money(r.amount)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ShareDialog({ fetchWithAuth, showToast, filters, summary, onClose }) {
  const [kind, setKind] = useState("statement");
  const [recipients, setRecipients] = useState("");
  const [message, setMessage] = useState("");
  const [inApp, setInApp] = useState(true);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);

  const c = summary?.cards || {};
  const preview = `Fee collection summary, ${summary?.description || "whole school"}
Collected today: ${money(c.collected_today?.value)} from ${c.collected_today?.count ?? 0} payment(s)
Collected this month: ${money(c.collected_month?.value)}
Pending fees: ${money(c.pending_all?.value)} across ${c.students_pending?.count ?? 0} student(s)
Overdue: ${money(c.overdue?.value)}`;

  const send = async () => {
    const list = recipients.split(/[\n,;]+/).map((s) => s.trim()).filter(Boolean);
    if (!list.length && !inApp) {
      showToast?.("Enter at least one email address, or keep the in-app share on", "error");
      return;
    }
    setBusy(true);
    const res = await fetchWithAuth(`${BASE_URL}/accounts/fee-reports/share`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ kind, filters, recipients: list, message, notify_in_app: inApp }),
    });
    const data = await res.json().catch(() => null);
    setBusy(false);
    if (data) setResult(data);
    else showToast?.("Could not share the report", "error");
    if (data?.success) showToast?.("Report shared", "success");
  };

  return (
    <div className="fixed inset-0 z-[130] flex items-center justify-center bg-black/50 p-4" onClick={onClose}>
      <div className="w-full max-w-lg rounded-2xl bg-white p-5 shadow-2xl dark:bg-slate-800" onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center justify-between">
          <h3 className="text-lg font-semibold text-gray-900 dark:text-white">Share fee report</h3>
          <button type="button" onClick={onClose} className="text-gray-500 hover:text-gray-900" aria-label="Close"><i className="bi bi-x-lg" /></button>
        </div>

        <div className="space-y-3">
          <label className="block text-xs font-medium text-gray-600 dark:text-gray-300">
            What to share
            <select className={`${field} mt-1`} value={kind} onChange={(e) => setKind(e.target.value)}>
              <option value="statement">Payment statement (collections in this view)</option>
              <option value="pending">Pending fee details</option>
            </select>
          </label>
          <label className="block text-xs font-medium text-gray-600 dark:text-gray-300">
            Send to (email addresses, separated by commas or new lines)
            <textarea rows={2} className={`${field} mt-1`} value={recipients} onChange={(e) => setRecipients(e.target.value)} placeholder="principal@school.org, director@school.org" />
          </label>
          <label className="block text-xs font-medium text-gray-600 dark:text-gray-300">
            Message (optional, added above the summary)
            <textarea rows={2} className={`${field} mt-1`} value={message} onChange={(e) => setMessage(e.target.value)} />
          </label>
          <div className="rounded-lg bg-gray-50 p-3 text-xs text-gray-700 dark:bg-slate-900 dark:text-gray-300">
            <div className="mb-1 font-semibold">Summary included in the message</div>
            <pre className="whitespace-pre-wrap font-sans">{preview}</pre>
          </div>
          <label className="flex items-center gap-2 text-sm text-gray-700 dark:text-gray-300">
            <input type="checkbox" checked={inApp} onChange={(e) => setInApp(e.target.checked)} />
            Also show it on the senior admins' dashboards
          </label>
        </div>

        {result && (
          <div className="mt-3 rounded-lg bg-emerald-50 p-3 text-xs text-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200">
            Sent to {result.sent?.length || 0}. {result.in_app ? `Shown to ${result.in_app} senior admin(s). ` : ""}
            {result.failed?.length ? (
              <div className="mt-1 text-rose-700 dark:text-rose-300">
                Not sent: {result.failed.map((f) => `${f.email} (${f.error})`).join("; ")}
              </div>
            ) : null}
          </div>
        )}

        <div className="mt-5 flex justify-end gap-2">
          <button type="button" className={btnQuiet} onClick={onClose}>Close</button>
          <button type="button" className={btnPrimary} onClick={send} disabled={busy}>{busy ? "Sending…" : "Share"}</button>
        </div>
      </div>
    </div>
  );
}
