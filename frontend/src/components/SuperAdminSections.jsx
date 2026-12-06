import { useCallback, useEffect, useState } from "react";
import toast from "react-hot-toast";
import { BASE_URL } from "../config/appConfig";

// Shared plumbing

function authHeaders(json = false) {
  const headers = { Authorization: `Bearer ${localStorage.getItem("signed_in")}` };
  if (json) headers["Content-Type"] = "application/json";
  return headers;
}

function useSectionData(path) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (!path) return;
    let cancelled = false;
    setLoading(true);
    setError("");

    fetch(`${BASE_URL}${path}`, { headers: authHeaders() })
      .then(async (res) => {
        const body = await res.json().catch(() => ({}));
        if (cancelled) return;
        if (!res.ok) {
          setError(body.error || `Failed to load (${res.status})`);
          setData(null);
        } else {
          setData(body);
        }
      })
      .catch(() => {
        if (!cancelled) setError("Could not reach the server");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [path, version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  return { data, loading, error, reload };
}

async function sendJson(method, path, payload) {
  const res = await fetch(`${BASE_URL}${path}`, {
    method,
    headers: authHeaders(payload !== undefined),
    body: payload !== undefined ? JSON.stringify(payload) : undefined,
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.error || "Request failed");
  return body;
}

const card =
  "rounded-2xl border border-gray-200/70 bg-white p-5 shadow-sm ring-1 ring-black/[0.02] dark:border-slate-700 dark:bg-slate-800 dark:ring-0";
// Field styling comes from css/field-theme.css (scoped to .field-theme). This class is only a marker.
const inputCls = "sa-input";
const primaryBtn =
  "inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-purple-600 px-4 py-2.5 text-sm font-semibold text-white shadow-md shadow-indigo-500/20 transition hover:shadow-lg hover:brightness-110 active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50";
const dangerBtn =
  "rounded-lg border border-red-200 bg-red-50 px-3 py-1.5 text-xs font-medium text-red-700 transition hover:bg-red-100 dark:border-red-900 dark:bg-red-950 dark:text-red-300";

const money = (n) =>
  n === null || n === undefined || n === ""
    ? "—"
    : Number(n).toLocaleString(undefined, { maximumFractionDigits: 2 });

function SectionHeader({ title, subtitle, action }) {
  return (
    <div className={`${card} flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between`}>
      <div>
        <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-100">{title}</h2>
        {subtitle && <p className="text-sm text-gray-500 dark:text-gray-400">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

function Stat({ label, value }) {
  return (
    <div className={card}>
      <p className="text-xs uppercase tracking-wide text-gray-400">{label}</p>
      <p className="mt-1 text-2xl font-semibold text-gray-800 dark:text-gray-100">
        {value ?? "—"}
      </p>
    </div>
  );
}

function Table({ columns, rows, empty }) {
  if (!rows || rows.length === 0) {
    return <div className="p-10 text-center text-gray-400">{empty}</div>;
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-gray-100 bg-gray-50/70 text-left text-[11px] font-semibold uppercase tracking-wider text-gray-500 dark:border-slate-700 dark:bg-slate-900/40 dark:text-gray-400">
            {columns.map((c) => (
              <th key={c.key} className="px-5 py-3">{c.label}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={row.id ?? i} className="border-b border-gray-100 transition-colors last:border-0 hover:bg-indigo-50/40 dark:border-slate-700/60 dark:hover:bg-slate-700/30">
              {columns.map((c) => (
                <td key={c.key} className="px-5 py-3 text-gray-700 dark:text-gray-200">
                  {c.render ? c.render(row) : row[c.key] ?? "—"}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Panel({ loading, error, children }) {
  if (loading) return <div className={`${card} p-10 text-center text-gray-400`}>Loading…</div>;
  if (error) return <div className={`${card} p-10 text-center text-red-500`}>{error}</div>;
  return children;
}

// STAFF — /api/admin/staff
export function StaffSection() {
  const { data, loading, error } = useSectionData("/admin/staff");
  const [search, setSearch] = useState("");
  const rows = (data?.staff || []).filter((s) =>
    `${s.name} ${s.staff_code} ${s.designation} ${s.department}`
      .toLowerCase()
      .includes(search.toLowerCase()),
  );
  const stats = data?.stats || {};

  return (
    <section className="space-y-6">
      <SectionHeader
        title="Staff"
        subtitle="Teaching and non-teaching staff across this school."
        action={
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search name, code, dept…"
            className={inputCls + " sm:w-64"}
          />
        }
      />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Total" value={stats.total} />
        <Stat label="Teaching" value={stats.teaching} />
        <Stat label="Non-teaching" value={stats.non_teaching} />
        <Stat label="Active" value={stats.active} />
      </div>
      <div className={card + " p-0"}>
        <Panel loading={loading} error={error}>
          <Table
            rows={rows}
            empty="No staff recorded yet."
            columns={[
              { key: "name", label: "Name" },
              { key: "staff_code", label: "Code" },
              { key: "designation", label: "Designation" },
              { key: "department", label: "Department" },
              { key: "status", label: "Status" },
              { key: "mobile", label: "Mobile" },
            ]}
          />
        </Panel>
      </div>
    </section>
  );
}

// NOTICES — /api/announcements/manage, POST /api/announcements,
const AUDIENCES = ["All", "Students", "Teachers", "Admins", "Staff"];
const CATEGORIES = ["Academic", "Examination", "Holiday", "Event", "General"];
const PRIORITIES = ["High", "Medium", "Low"];

export function NoticesSection() {
  const { data, loading, error, reload } = useSectionData("/announcements/manage");
  const [showForm, setShowForm] = useState(false);
  const [saving, setSaving] = useState(false);
  const blank = {
    title: "", description: "", notice_date: new Date().toISOString().slice(0, 10),
    expiry_date: "", category: "General", priority: "Medium", audience: "All",
  };
  const [form, setForm] = useState(blank);
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      await sendJson("POST", "/announcements", {
        ...form,
        expiry_date: form.expiry_date || undefined,
      });
      toast.success("Notice published");
      setForm(blank);
      setShowForm(false);
      reload();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSaving(false);
    }
  };

  const remove = async (id) => {
    if (!window.confirm("Remove this notice? Students and staff will no longer see it.")) return;
    try {
      await sendJson("DELETE", `/announcements/${id}`);
      toast.success("Notice removed");
      reload();
    } catch (err) {
      toast.error(err.message);
    }
  };

  return (
    <section className="space-y-6">
      <SectionHeader
        title="Notices"
        subtitle="Announcements published to students, teachers, admins and staff."
        action={
          <button type="button" onClick={() => setShowForm((v) => !v)} className={primaryBtn}>
            {showForm ? "Close" : "New notice"}
          </button>
        }
      />

      {showForm && (
        <form onSubmit={submit} className={`${card} grid grid-cols-1 gap-3 sm:grid-cols-2`}>
          <label className="sm:col-span-2 text-sm font-medium">Title
            <input required value={form.title} onChange={set("title")} className={inputCls} />
          </label>
          <label className="sm:col-span-2 text-sm font-medium">Message
            <textarea required rows={3} value={form.description} onChange={set("description")} className={inputCls} />
          </label>
          <label className="text-sm font-medium">Date
            <input required type="date" value={form.notice_date} onChange={set("notice_date")} className={inputCls} />
          </label>
          <label className="text-sm font-medium">Expires (optional)
            <input type="date" value={form.expiry_date} onChange={set("expiry_date")} className={inputCls} />
          </label>
          <label className="text-sm font-medium">Audience
            <select value={form.audience} onChange={set("audience")} className={inputCls}>
              {AUDIENCES.map((a) => <option key={a}>{a}</option>)}
            </select>
          </label>
          <label className="text-sm font-medium">Category
            <select value={form.category} onChange={set("category")} className={inputCls}>
              {CATEGORIES.map((c) => <option key={c}>{c}</option>)}
            </select>
          </label>
          <label className="text-sm font-medium">Priority
            <select value={form.priority} onChange={set("priority")} className={inputCls}>
              {PRIORITIES.map((p) => <option key={p}>{p}</option>)}
            </select>
          </label>
          <div className="flex justify-end sm:col-span-2">
            <button type="submit" disabled={saving} className={primaryBtn}>
              {saving ? "Publishing…" : "Publish notice"}
            </button>
          </div>
        </form>
      )}

      <div className={card + " p-0"}>
        <Panel loading={loading} error={error}>
          <Table
            rows={data?.notices || []}
            empty="No notices published yet."
            columns={[
              { key: "title", label: "Title" },
              { key: "audience", label: "Audience" },
              { key: "category", label: "Category" },
              { key: "priority", label: "Priority" },
              { key: "notice_date", label: "Date" },
              {
                key: "actions",
                label: "",
                render: (n) => (
                  <button type="button" onClick={() => remove(n.id)} className={dangerBtn}>Delete</button>
                ),
              },
            ]}
          />
        </Panel>
      </div>
    </section>
  );
}

// FEES — /api/accounts/fees/summary, /fee-structures, /fees/pending
export function FeesSection({ onOpenAccounts }) {
  const summary = useSectionData("/accounts/fees/summary");
  const structures = useSectionData("/accounts/fee-structures");
  const pending = useSectionData("/accounts/fees/pending");
  const s = summary.data?.summary || {};
  const pendingSummary = pending.data?.summary || {};

  return (
    <section className="space-y-6">
      <SectionHeader
        title="Fee Overview"
        subtitle="Collections, fee structures and pending dues. Fee structures are created and applied in the Accounts Dashboard."
        action={
          onOpenAccounts && (
            <button type="button" onClick={onOpenAccounts} className={primaryBtn}>
              Open Accounts Dashboard
            </button>
          )
        }
      />

      <Panel loading={summary.loading} error={summary.error}>
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <Stat label="Collected this month" value={money(s.collected_this_month)} />
          <Stat label="Total outstanding" value={money(s.total_outstanding)} />
          <Stat label="Overdue installments" value={s.overdue_installments} />
          <Stat label="Students with dues" value={pending.data ? pendingSummary.count : undefined} />
        </div>
      </Panel>

      <div className={`${card} p-0`}>
        <div className="border-b border-gray-100 p-5 dark:border-slate-700">
          <h3 className="font-semibold text-gray-800 dark:text-gray-100">Fee structures</h3>
          <p className="text-xs text-gray-500 dark:text-gray-400">Read only. Edit and apply them in the Accounts Dashboard.</p>
        </div>
        <Panel loading={structures.loading} error={structures.error}>
          <Table
            rows={structures.data?.fee_structures || []}
            empty="No fee structures yet."
            columns={[
              { key: "name", label: "Name" },
              { key: "fee_category", label: "Category" },
              { key: "academic_year", label: "Year" },
              { key: "scope_label", label: "Applies to", render: (r) => r.scope_label || "—" },
              { key: "plan_type", label: "Plan", render: (r) => r.plan_type || "Annual" },
              { key: "amount", label: "Amount per student", render: (r) => money(r.amount) },
              { key: "due_date", label: "First due" },
              {
                key: "applied_count",
                label: "Billed",
                render: (r) => `${r.applied_count ?? 0} / ${r.target_count ?? 0}`,
              },
            ]}
          />
        </Panel>
      </div>

      <div className={`${card} p-0`}>
        <div className="border-b border-gray-100 p-5 dark:border-slate-700">
          <h3 className="font-semibold text-gray-800 dark:text-gray-100">Pending dues</h3>
        </div>
        <Panel loading={pending.loading} error={pending.error}>
          <Table
            rows={pending.data?.pending_fees || []}
            empty="No pending dues."
            columns={[
              { key: "student_name", label: "Student", render: (r) => r.student_name || "—" },
              { key: "student_code", label: "Student ID", render: (r) => r.student_code || "—" },
              { key: "class_class_name", label: "Class", render: (r) => r.class_class_name || "Not assigned" },
              { key: "title", label: "Installment" },
              { key: "balance", label: "Balance", render: (r) => money(r.balance) },
              { key: "due_date", label: "Due" },
              { key: "status", label: "Status" },
            ]}
          />
        </Panel>
      </div>
    </section>
  );
}

// PARENTS — /api/admin/parents (guardian details on each student)
export function ParentsSection() {
  const [search, setSearch] = useState("");
  const path = `/admin/parents${search ? `?search=${encodeURIComponent(search)}` : ""}`;
  const { data, loading, error } = useSectionData(path);
  const stats = data?.stats || {};

  return (
    <section className="space-y-6">
      <SectionHeader
        title="Parents"
        subtitle="Guardian details recorded for each student."
        action={
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search student or guardian…"
            className={inputCls + " sm:w-64"}
          />
        }
      />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-3">
        <Stat label="Students" value={stats.students} />
        <Stat label="With guardian" value={stats.with_guardian} />
        <Stat label="Missing guardian" value={stats.without_guardian} />
      </div>
      <div className={card + " p-0"}>
        <Panel loading={loading} error={error}>
          <Table
            rows={data?.parents || []}
            empty="No students with guardian details yet."
            columns={[
              { key: "student_name", label: "Student" },
              { key: "student_id", label: "Student ID" },
              { key: "father_name", label: "Father" },
              { key: "father_mobile", label: "Father mobile" },
              { key: "mother_name", label: "Mother" },
              { key: "parent_email", label: "Email" },
            ]}
          />
        </Panel>
      </div>
    </section>
  );
}

// EVENTS — /api/admin/events (GET, POST) and /api/admin/events/<id> (DEL
const EVENT_CATEGORIES = ["Academic", "Sports", "Cultural", "Holiday", "Meeting", "Other"];

export function EventsSection() {
  const { data, loading, error, reload } = useSectionData("/admin/events");
  const [showForm, setShowForm] = useState(false);
  const [saving, setSaving] = useState(false);
  const blank = { title: "", event_date: new Date().toISOString().slice(0, 10), location: "", category: "Other", description: "" };
  const [form, setForm] = useState(blank);
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      await sendJson("POST", "/admin/events", form);
      toast.success("Event added");
      setForm(blank);
      setShowForm(false);
      reload();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSaving(false);
    }
  };

  const remove = async (id) => {
    if (!window.confirm("Delete this event?")) return;
    try {
      await sendJson("DELETE", `/admin/events/${id}`);
      toast.success("Event deleted");
      reload();
    } catch (err) {
      toast.error(err.message);
    }
  };

  return (
    <section className="space-y-6">
      <SectionHeader
        title="Events"
        subtitle="School calendar: sports days, meetings, holidays and more."
        action={
          <button type="button" onClick={() => setShowForm((v) => !v)} className={primaryBtn}>
            {showForm ? "Close" : "New event"}
          </button>
        }
      />

      {showForm && (
        <form onSubmit={submit} className={`${card} grid grid-cols-1 gap-3 sm:grid-cols-2`}>
          <label className="sm:col-span-2 text-sm font-medium">Title
            <input required value={form.title} onChange={set("title")} className={inputCls} />
          </label>
          <label className="text-sm font-medium">Date
            <input required type="date" value={form.event_date} onChange={set("event_date")} className={inputCls} />
          </label>
          <label className="text-sm font-medium">Category
            <select value={form.category} onChange={set("category")} className={inputCls}>
              {EVENT_CATEGORIES.map((c) => <option key={c}>{c}</option>)}
            </select>
          </label>
          <label className="sm:col-span-2 text-sm font-medium">Location (optional)
            <input value={form.location} onChange={set("location")} className={inputCls} />
          </label>
          <label className="sm:col-span-2 text-sm font-medium">Details (optional)
            <textarea rows={2} value={form.description} onChange={set("description")} className={inputCls} />
          </label>
          <div className="flex justify-end sm:col-span-2">
            <button type="submit" disabled={saving} className={primaryBtn}>
              {saving ? "Saving…" : "Add event"}
            </button>
          </div>
        </form>
      )}

      <div className={card + " p-0"}>
        <Panel loading={loading} error={error}>
          <Table
            rows={data?.events || []}
            empty="No events scheduled."
            columns={[
              { key: "title", label: "Title" },
              { key: "event_date", label: "Date" },
              { key: "category", label: "Category" },
              { key: "location", label: "Location" },
              {
                key: "actions",
                label: "",
                render: (ev) => (
                  <button type="button" onClick={() => remove(ev.id)} className={dangerBtn}>Delete</button>
                ),
              },
            ]}
          />
        </Panel>
      </div>
    </section>
  );
}

// SCHOOL OVERVIEW — the Super Admin's Dashboard section
const LEVEL_STYLE = {
  warning: "border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300",
  info: "border-sky-200 bg-sky-50 text-sky-800 dark:border-sky-500/30 dark:bg-sky-500/10 dark:text-sky-300",
};
const STATUS_BADGE = {
  Active: "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300",
  Trial: "bg-amber-100 text-amber-700 dark:bg-amber-950 dark:text-amber-300",
  Suspended: "bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300",
  Expired: "bg-gray-200 text-gray-700 dark:bg-slate-700 dark:text-gray-300",
};

function Bar({ percent }) {
  const w = Math.max(0, Math.min(100, percent || 0));
  return (
    <div className="h-2 w-full rounded-full bg-gray-100 dark:bg-slate-700">
      <div className="h-2 rounded-full bg-indigo-500" style={{ width: `${w}%` }} />
    </div>
  );
}

function AreaCard({ title, icon, children }) {
  return (
    <div className={card + " p-5"}>
      <h3 className="mb-3 flex items-center gap-2 font-semibold text-gray-800 dark:text-gray-100">
        <i className={`bi ${icon} text-indigo-500`} />
        {title}
      </h3>
      <div className="space-y-2 text-sm text-gray-600 dark:text-gray-300">{children}</div>
    </div>
  );
}

function Row({ label, value }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <span>{label}</span>
      <span className="font-semibold text-gray-800 dark:text-gray-100">{value ?? "—"}</span>
    </div>
  );
}

export function SchoolOverviewSection() {
  const { data, loading, error, reload } = useSectionData("/admin/school-overview");

  // Refresh every minute so the figures stay current while the page is open.
  useEffect(() => {
    const id = setInterval(reload, 60000);
    return () => clearInterval(id);
  }, [reload]);

  if (loading && !data) {
    return <div className={`${card} p-10 text-center text-gray-400`}>Loading school overview…</div>;
  }
  if (error && !data) {
    return (
      <div className={`${card} p-10 text-center text-red-500`}>
        {error}
        <div className="mt-4">
          <button type="button" onClick={reload} className={primaryBtn}>Try again</button>
        </div>
      </div>
    );
  }

  const o = data.overview;
  const s = o.school || {};
  const pct = (n) => (n === null || n === undefined ? "—" : `${n}%`);
  const updated = o.generated_at ? new Date(o.generated_at + "Z").toLocaleTimeString() : "";

  return (
    <section className="space-y-6">
      {/* header */}
      <div className={`${card} flex flex-col gap-3 p-5 sm:flex-row sm:items-center sm:justify-between`}>
        <div>
          <h1 className="text-xl font-bold text-gray-900 dark:text-gray-100">{s.name || "Your school"}</h1>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-gray-500 dark:text-gray-400">
            <span className="font-mono">{s.school_code}</span>
            <span>· Plan {s.plan}</span>
            {s.status && <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${STATUS_BADGE[s.status] || ""}`}>{s.status}</span>}
            {s.trial_days_left !== null && s.trial_days_left !== undefined && <span>· {s.trial_days_left} trial day(s) left</span>}
            {s.subscription_ends_at && <span>· paid until {s.subscription_ends_at}</span>}
          </p>
        </div>
        <div className="flex items-center gap-3 text-sm text-gray-500">
          <span>Updated {updated}</span>
          <button type="button" onClick={reload} className={primaryBtn}><i className="bi bi-arrow-clockwise mr-1" />Refresh</button>
        </div>
      </div>

      {/* alerts */}
      {o.alerts.length > 0 && (
        <div className="space-y-2">
          {o.alerts.map((a, i) => (
            <div key={i} className={`rounded-xl border px-4 py-3 text-sm ${LEVEL_STYLE[a.level] || LEVEL_STYLE.info}`}>
              <i className={`bi ${a.level === "warning" ? "bi-exclamation-triangle" : "bi-info-circle"} mr-2`} />
              {a.text}
            </div>
          ))}
        </div>
      )}

      {/* headline numbers */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Active students" value={o.people.students_active} />
        <Stat label="Active teachers" value={o.people.teachers_active} />
        <Stat label="Attendance today" value={pct(o.attendance_today.students.percent_present)} />
        <Stat label="Fees collected this month" value={money(o.fees.collected_this_month)} />
      </div>

      {/* area cards */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 xl:grid-cols-3">
        <AreaCard title="People" icon="bi-people">
          <Row label="Students (active / total)" value={`${o.people.students_active} / ${o.people.students_total}`} />
          <Row label="Teachers (active / total)" value={`${o.people.teachers_active} / ${o.people.teachers_total}`} />
          <Row label="Non-teaching staff (active)" value={o.people.staff_active} />
          <Row label="Admins (active)" value={o.people.admins_active} />
          <p className="text-xs text-gray-400">{o.people.students_active} active students</p>
        </AreaCard>

        <AreaCard title="Attendance today" icon="bi-calendar-check">
          <Row label="Students marked" value={o.attendance_today.students.marked} />
          <Row label="Present / absent / late" value={`${o.attendance_today.students.present} / ${o.attendance_today.students.absent} / ${o.attendance_today.students.late}`} />
          <Row label="Teachers marked" value={o.attendance_today.teachers.marked} />
          <Row label="Teachers present / absent" value={`${o.attendance_today.teachers.present} / ${o.attendance_today.teachers.absent}`} />
        </AreaCard>

        <AreaCard title="Fees" icon="bi-cash-coin">
          <Row label="Collected this month" value={money(o.fees.collected_this_month)} />
          <Row label="Still outstanding" value={money(o.fees.outstanding)} />
          <Row label="Overdue instalments" value={o.fees.overdue_instalments} />
        </AreaCard>

        <AreaCard title="Payroll (this month)" icon="bi-wallet2">
          <Row label="Payslips created" value={o.payroll.payslips_this_month} />
          <Row label="Paid" value={`${o.payroll.paid_count} · ${money(o.payroll.paid_amount)}`} />
          <Row label="Pending" value={`${o.payroll.pending_count} · ${money(o.payroll.pending_amount)}`} />
        </AreaCard>

        <AreaCard title="Academics" icon="bi-mortarboard">
          <Row label="Current batch" value={o.academics.current_batch} />
          <Row label="Classes / subjects" value={`${o.academics.classes} / ${o.academics.subjects}`} />
          <Row label="Exams (published / total)" value={`${o.academics.exams_published} / ${o.academics.exams_total}`} />
          <Row label="Awaiting verification" value={o.academics.exams_awaiting_verification} />
        </AreaCard>

        <AreaCard title="Exam performance" icon="bi-clipboard-data">
          {(o.exam_performance || []).length === 0 && (
            <p className="text-sm text-slate-500 dark:text-slate-400">No published exams yet.</p>
          )}
          {(o.exam_performance || []).map((e) => (
            <Row
              key={e.exam_id}
              label={`${e.exam_name}${e.verified ? "" : " (not verified)"}`}
              value={
                e.average_percent == null
                  ? "No marks yet"
                  : `${e.average_percent}% average · ${e.pass_rate ?? "—"}% pass · ${e.students} student${e.students === 1 ? "" : "s"}`
              }
            />
          ))}
        </AreaCard>

        <AreaCard title="Library" icon="bi-book">
          <Row label="Titles / copies" value={`${o.library.titles} / ${o.library.copies}`} />
          <Row label="Books issued now" value={o.library.issued_now} />
          <Row label="Overdue" value={o.library.overdue} />
          <Row label="Due in 3 days" value={o.library.due_in_3_days} />
        </AreaCard>

        <AreaCard title="Hostel" icon="bi-building">
          <Row label="Active hostels" value={o.hostel.hostels} />
          <Row label="Beds occupied / total" value={`${o.hostel.beds_occupied} / ${o.hostel.beds_total}`} />
          <Bar percent={o.hostel.occupancy_percent} />
          <Row label="Leave requests pending" value={o.hostel.leave_requests_pending} />
          <Row label="Open complaints / maintenance" value={`${o.hostel.complaints_open} / ${o.hostel.maintenance_open}`} />
        </AreaCard>

        <AreaCard title="Leave requests" icon="bi-calendar-x">
          <Row label="Teachers waiting" value={o.leave.teacher_pending} />
          <Row label="Students waiting" value={o.leave.student_pending} />
        </AreaCard>

        <AreaCard title="Notices, events and work" icon="bi-megaphone">
          <Row label="Active notices" value={o.communication.active_notices} />
          <Row label="Notices in the last 7 days" value={o.communication.notices_last_7_days} />
          <Row label="Events in the next 30 days" value={o.communication.events_next_30_days} />
          <Row label="Assignments due in 7 days" value={o.communication.assignments_due_7_days} />
          <Row label="Timetable lectures" value={o.communication.timetable_lectures} />
          {o.communication.next_events.length > 0 && (
            <ul className="mt-2 space-y-1 border-t border-gray-100 pt-2 dark:border-slate-700">
              {o.communication.next_events.map((e, i) => (
                <li key={i} className="flex justify-between"><span>{e.title}</span><span className="text-gray-400">{e.date}</span></li>
              ))}
            </ul>
          )}
        </AreaCard>

        <AreaCard title="Assets" icon="bi-box-seam">
          <Row label="Total assets" value={o.assets.total} />
          {Object.entries(o.assets.by_status).map(([k, v]) => <Row key={k} label={k} value={v} />)}
        </AreaCard>

        <AreaCard title="Recent activity" icon="bi-clock-history">
          {o.recent_activity.length === 0 && <p className="text-gray-400">No activity yet.</p>}
          {o.recent_activity.map((a, i) => (
            <div key={i} className="border-b border-gray-50 pb-2 last:border-0 dark:border-slate-700/50">
              <p className="text-gray-700 dark:text-gray-200">{a.description || a.action}</p>
              <p className="text-xs text-gray-400">{a.role} · {a.time ? new Date(a.time + "Z").toLocaleString() : ""}</p>
            </div>
          ))}
        </AreaCard>
      </div>
    </section>
  );
}
