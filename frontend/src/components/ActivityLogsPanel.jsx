import { useCallback, useEffect, useState } from "react";
import { BASE_URL } from "../config/appConfig";
import { formatWhen } from "../lib/formatWhen";

// Activity log for one dashboard: what people did there, who did it, and when. Filters narrow
// the list, and the list can be downloaded as CSV. Only school administrators can see it.

const PAGE = 100;
const field = "rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900 dark:text-gray-100";

export default function ActivityLogsPanel({ fetchWithAuth, showToast, dashboard = "", title = "Activity log" }) {
  const [filters, setFilters] = useState({ q: "", role: "", date_from: "", date_to: "" });
  const [rows, setRows] = useState([]);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(false);

  const buildQuery = useCallback(
    (extra = {}) => {
      const p = new URLSearchParams();
      if (dashboard) p.set("dashboard", dashboard);
      Object.entries({ ...filters, ...extra }).forEach(([k, v]) => {
        if (v) p.set(k, v);
      });
      return p.toString();
    },
    [dashboard, filters],
  );

  const load = useCallback(
    async (offset = 0) => {
      setLoading(true);
      const res = await fetchWithAuth(`${BASE_URL}/activity/feed?${buildQuery({ offset, limit: PAGE })}`);
      const data = await res.json().catch(() => null);
      setLoading(false);
      if (!res.ok || !data?.success) {
        showToast?.(data?.error || "Could not load the activity log", "error");
        return;
      }
      setRows((prev) => (offset === 0 ? data.rows : [...prev, ...data.rows]));
      setHasMore(Boolean(data.has_more));
    },
    [buildQuery, fetchWithAuth, showToast],
  );

  useEffect(() => {
    const t = setTimeout(() => load(0), 250);
    return () => clearTimeout(t);
  }, [load]);

  const download = async () => {
    const res = await fetchWithAuth(`${BASE_URL}/activity/feed?${buildQuery({ format: "csv" })}`);
    if (!res.ok) {
      showToast?.("Could not download the activity log", "error");
      return;
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `activity-log${dashboard ? `-${dashboard.toLowerCase()}` : ""}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  return (
    <section className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-lg font-semibold text-slate-900 dark:text-white">{title}</h2>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            {dashboard ? `Changes made on the ${dashboard} dashboard.` : "Changes made across the school."}
          </p>
        </div>
        <button type="button" onClick={download} className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700">
          Download CSV
        </button>
      </div>

      <div className="grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 md:grid-cols-4 dark:border-slate-700 dark:bg-slate-800">
        <input className={field} placeholder="Search people or details" value={filters.q} onChange={(e) => setFilters({ ...filters, q: e.target.value })} />
        <select className={field} value={filters.role} onChange={(e) => setFilters({ ...filters, role: e.target.value })}>
          <option value="">All roles</option>
          <option value="admin">Admin</option>
          <option value="teacher">Teacher</option>
          <option value="student">Student</option>
          <option value="staff">Staff</option>
        </select>
        <input type="date" className={field} value={filters.date_from} onChange={(e) => setFilters({ ...filters, date_from: e.target.value })} aria-label="From date" />
        <input type="date" className={field} value={filters.date_to} onChange={(e) => setFilters({ ...filters, date_to: e.target.value })} aria-label="To date" />
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800">
        <div className="overflow-x-auto">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500 dark:bg-slate-900 dark:text-slate-400">
              <tr>
                <th className="px-4 py-3">When</th>
                <th className="px-4 py-3">Person</th>
                <th className="px-4 py-3">Role</th>
                <th className="px-4 py-3">Dashboard</th>
                <th className="px-4 py-3">Action</th>
                <th className="px-4 py-3">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-700">
              {!loading && rows.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-12 text-center text-slate-500">No activity matches these filters yet.</td>
                </tr>
              )}
              {rows.map((r) => (
                <tr key={r.id} className="align-top">
                  <td className="whitespace-nowrap px-4 py-3">{formatWhen(r.time)}</td>
                  <td className="px-4 py-3 font-medium text-slate-800 dark:text-slate-100">{r.person}</td>
                  <td className="px-4 py-3 capitalize">{r.role || "—"}</td>
                  <td className="px-4 py-3">{r.dashboard}</td>
                  <td className="px-4 py-3 capitalize">{r.action}</td>
                  <td className="px-4 py-3 text-slate-600 dark:text-slate-300">{r.details}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {hasMore && (
          <div className="border-t border-slate-100 p-3 text-center dark:border-slate-700">
            <button type="button" disabled={loading} onClick={() => load(rows.length)} className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-600 dark:text-slate-200">
              {loading ? "Loading…" : "Load more"}
            </button>
          </div>
        )}
      </div>
    </section>
  );
}
