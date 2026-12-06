import { useCallback, useEffect, useState } from "react";
import { BASE_URL } from "../../config/appConfig";
import { formatPaidAt } from "../../lib/formatWhen";

// Full profiles for a staff member and a student, opened from the Accounts dashboard.
// Each drawer loads one profile, shows it in tabs, and puts the actions in its header.

const money = (v) =>
  `₹${Number(v || 0).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const input = "w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm outline-none transition focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100 dark:border-slate-600 dark:bg-slate-900 dark:text-gray-100";
const btnPrimary = "rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:opacity-50";
const btnGhost = "rounded-xl border border-white/40 bg-white/10 px-3 py-2 text-sm font-medium text-white backdrop-blur transition hover:bg-white/20 disabled:opacity-50";
const TABS_STAFF = [["overview", "Overview"], ["salary", "Salary"], ["payslips", "Payslips"], ["bank", "Bank account"], ["attendance", "Attendance"]];
const TABS_STUDENT = [["overview", "Overview"], ["fees", "Fees"], ["payments", "Payments"]];

function Shell({ title, subtitle, initials, badges, actions, tabs, tab, setTab, onClose, children }) {
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-[120] flex justify-end bg-slate-900/40 backdrop-blur-sm" onClick={onClose} role="dialog" aria-modal="true" aria-label={title}>
      <aside className="flex h-full w-full max-w-2xl flex-col overflow-hidden bg-slate-50 shadow-2xl dark:bg-slate-900" onClick={(e) => e.stopPropagation()}>
        <header className="relative overflow-hidden bg-gradient-to-br from-indigo-600 via-violet-600 to-fuchsia-600 px-6 pb-5 pt-5 text-white">
          <div className="pointer-events-none absolute -right-16 -top-16 h-56 w-56 rounded-full bg-white/10" />
          <div className="relative flex items-start justify-between gap-4">
            <div className="flex min-w-0 items-center gap-4">
              <span className="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-white/20 text-xl font-bold shadow-inner">{initials}</span>
              <div className="min-w-0">
                <h2 className="truncate text-xl font-bold tracking-tight">{title}</h2>
                <p className="truncate text-sm text-white/80">{subtitle}</p>
                <div className="mt-2 flex flex-wrap gap-2">{badges}</div>
              </div>
            </div>
            <button type="button" onClick={onClose} aria-label="Close" className="rounded-xl bg-white/15 p-2 transition hover:bg-white/25">
              <i className="bi bi-x-lg" />
            </button>
          </div>
          <div className="relative mt-4 flex flex-wrap gap-2">{actions}</div>
        </header>
        <nav className="flex gap-1 overflow-x-auto border-b border-slate-200 bg-white px-4 dark:border-slate-700 dark:bg-slate-800">
          {tabs.map(([key, label]) => (
            <button key={key} type="button" onClick={() => setTab(key)}
              className={`whitespace-nowrap border-b-2 px-3 py-3 text-sm font-medium transition ${tab === key ? "border-indigo-600 text-indigo-600 dark:text-indigo-300" : "border-transparent text-slate-500 hover:text-slate-800 dark:text-slate-400"}`}>
              {label}
            </button>
          ))}
        </nav>
        <div className="flex-1 space-y-5 overflow-y-auto p-6">{children}</div>
      </aside>
    </div>
  );
}

function Stat({ label, value, tone = "text-slate-900 dark:text-white" }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-700 dark:bg-slate-800">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">{label}</p>
      <p className={`mt-1 text-xl font-bold ${tone}`}>{value}</p>
    </div>
  );
}

function Card({ title, children }) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-700 dark:bg-slate-800">
      {title && <h3 className="mb-3 text-sm font-semibold text-slate-800 dark:text-slate-100">{title}</h3>}
      {children}
    </section>
  );
}

function Field({ label, value }) {
  return (
    <div>
      <p className="text-xs text-slate-500 dark:text-slate-400">{label}</p>
      <p className="mt-0.5 text-sm font-medium text-slate-800 dark:text-slate-100">{value || "—"}</p>
    </div>
  );
}

function Loading() {
  return <div className="py-16 text-center text-sm text-slate-500">Loading profile…</div>;
}

// ------------------------------------------------------------------ staff
export function StaffProfileDrawer({ fetchWithAuth, showToast, recordType, recordId, canWrite, onClose, onOpenSalary, onChanged }) {
  const [data, setData] = useState(null);
  const [tab, setTab] = useState("overview");
  const [statusDraft, setStatusDraft] = useState("Active");
  const [bank, setBank] = useState({ bank_name: "", account_holder: "", account_number: "", ifsc: "", branch: "" });
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const res = await fetchWithAuth(`${BASE_URL}/accounts/staff/${recordType}/${recordId}/profile`);
    const body = await res.json().catch(() => null);
    if (res.ok && body?.success) {
      setData(body);
      setStatusDraft(body.person.status || "Active");
    } else {
      showToast?.(body?.error || "Could not load this profile", "error");
    }
  }, [fetchWithAuth, recordType, recordId, showToast]);

  useEffect(() => { load(); }, [load]);

  const saveStatus = async () => {
    setBusy(true);
    const res = await fetchWithAuth(`${BASE_URL}/accounts/staff/${recordType}/${recordId}/status`, {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status: statusDraft }),
    });
    const body = await res.json().catch(() => null);
    setBusy(false);
    if (res.ok && body?.success) { showToast?.("Status updated", "success"); await load(); onChanged?.(); }
    else showToast?.(body?.error || "Could not update the status", "error");
  };

  const saveBank = async (e) => {
    e.preventDefault();
    setBusy(true);
    const res = await fetchWithAuth(`${BASE_URL}/accounts/staff/${recordType}/${recordId}/bank`, {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(bank),
    });
    const body = await res.json().catch(() => null);
    setBusy(false);
    if (res.ok && body?.success) {
      showToast?.("Bank details saved", "success");
      setBank({ bank_name: "", account_holder: "", account_number: "", ifsc: "", branch: "" });
      await load();
    } else showToast?.(body?.error || "Could not save the bank details", "error");
  };

  const person = data?.person;
  const statusTone = person?.status === "Active" ? "bg-emerald-400/20 text-emerald-50" : person?.status === "Suspended" ? "bg-amber-400/25 text-amber-50" : "bg-rose-400/25 text-rose-50";

  return (
    <Shell
      title={person?.name || "Staff member"}
      subtitle={person ? [person.staff_code, person.designation, person.department].filter(Boolean).join(" · ") : ""}
      initials={person?.initials || "…"}
      badges={person && <>
        <span className="rounded-full bg-white/20 px-2.5 py-1 text-xs font-medium uppercase tracking-wide">{person.record_type === "teacher" ? "Teaching" : person.record_type === "staff" ? "Non-teaching" : "Admin"}</span>
        <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${statusTone}`}>{person.status}</span>
      </>}
      actions={person && <>
        <button type="button" className={btnGhost} onClick={() => onOpenSalary?.(person.record_type, person.id)}><i className="bi bi-cash-stack mr-1" />Salary editor</button>
        <button type="button" className={btnGhost} onClick={() => setTab("bank")}><i className="bi bi-bank mr-1" />Bank details</button>
        <button type="button" className={btnGhost} onClick={load}><i className="bi bi-arrow-clockwise mr-1" />Refresh</button>
      </>}
      tabs={TABS_STAFF} tab={tab} setTab={setTab} onClose={onClose}
    >
      {!data ? <Loading /> : (
        <>
          {tab === "overview" && (
            <>
              <div className="grid grid-cols-2 gap-3">
                <Stat label="Net salary" value={data.salary ? money(data.salary.net) : "Not set"} tone="text-indigo-600 dark:text-indigo-300" />
                <Stat label="Gross salary" value={data.salary ? money(data.salary.gross) : "—"} />
              </div>
              <Card title="Contact">
                <div className="grid grid-cols-2 gap-4">
                  <Field label="Email" value={person.email} />
                  <Field label="Mobile" value={person.mobile} />
                  <Field label="Department" value={person.department} />
                  <Field label="Designation" value={person.designation} />
                </div>
              </Card>
              {data.attendance?.available && (
                <Card title="Attendance, last 30 days">
                  <div className="grid grid-cols-3 gap-3 text-center">
                    <Stat label="Present" value={data.attendance.last_30_days.Present} tone="text-emerald-600" />
                    <Stat label="Absent" value={data.attendance.last_30_days.Absent} tone="text-rose-600" />
                    <Stat label="Attendance" value={data.attendance.last_30_days.attendance_percent == null ? "—" : `${data.attendance.last_30_days.attendance_percent}%`} />
                  </div>
                </Card>
              )}
            </>
          )}

          {tab === "salary" && (
            <Card title="Salary structure">
              {!data.salary ? (
                <p className="text-sm text-slate-500">No salary structure is set up yet. Use the Salary editor to set one.</p>
              ) : (
                <div className="space-y-4">
                  <div className="grid grid-cols-2 gap-4 text-sm">
                    <div className="rounded-xl bg-emerald-50 p-4 dark:bg-emerald-500/10">
                      <p className="text-xs text-emerald-700 dark:text-emerald-300">Earnings</p>
                      <dl className="mt-2 space-y-1">
                        {[["Basic", data.salary.basic], ["HRA", data.salary.hra], ["DA", data.salary.da], ["Conveyance", data.salary.conveyance_allowance], ["Medical", data.salary.medical_allowance], ["Other", data.salary.other_allowance]].map(([k, v]) => (
                          <div key={k} className="flex justify-between"><dt>{k}</dt><dd>{money(v)}</dd></div>
                        ))}
                      </dl>
                    </div>
                    <div className="rounded-xl bg-rose-50 p-4 dark:bg-rose-500/10">
                      <p className="text-xs text-rose-700 dark:text-rose-300">Deductions</p>
                      <dl className="mt-2 space-y-1">
                        {[["Provident fund", data.salary.provident_fund], ["Professional tax", data.salary.professional_tax], ["Income tax", data.salary.income_tax], ["Other", data.salary.other_deduction]].map(([k, v]) => (
                          <div key={k} className="flex justify-between"><dt>{k}</dt><dd>{money(v)}</dd></div>
                        ))}
                      </dl>
                    </div>
                  </div>
                  <div className="flex items-center justify-between rounded-xl bg-indigo-600 px-4 py-3 text-white">
                    <span className="text-sm">Net pay per month</span>
                    <span className="text-lg font-bold">{money(data.salary.net)}</span>
                  </div>
                  <p className="text-xs text-slate-500">Effective from {data.salary.effective_from}</p>
                </div>
              )}
            </Card>
          )}

          {tab === "payslips" && (
            <Card title="Recent payslips">
              {data.payslips.length === 0 ? (
                <p className="text-sm text-slate-500">No payslips yet.</p>
              ) : (
                <ul className="divide-y divide-slate-100 dark:divide-slate-700">
                  {data.payslips.map((p) => (
                    <li key={p.id} className="flex items-center justify-between py-3 text-sm">
                      <div>
                        <p className="font-medium">{p.month}/{p.year}</p>
                        <p className="text-xs text-slate-500">{p.payment_date ? `Paid ${p.payment_date}` : "Not paid"}{p.payment_mode ? ` · ${p.payment_mode}` : ""}</p>
                      </div>
                      <div className="text-right">
                        <p className="font-semibold">{money(p.net_salary)}</p>
                        <span className={`text-xs ${p.status === "Paid" ? "text-emerald-600" : "text-amber-600"}`}>{p.status}</span>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          )}

          {tab === "bank" && (
            <>
              <Card title="Bank account on file">
                {!data.bank ? (
                  <p className="text-sm text-slate-500">No bank details saved yet.</p>
                ) : (
                  <div className="grid grid-cols-2 gap-4">
                    <Field label="Bank" value={data.bank.bank_name} />
                    <Field label="Account holder" value={data.bank.account_holder} />
                    <Field label="Account number" value={data.bank.account_masked} />
                    <Field label="IFSC" value={data.bank.ifsc} />
                    <Field label="Branch" value={data.bank.branch} />
                    <Field label="Last updated" value={formatPaidAt(data.bank.updated_at, null)} />
                  </div>
                )}
                <p className="mt-3 text-xs text-slate-500">The full account number is stored encrypted and is never shown again.</p>
              </Card>
              {canWrite && (
                <form onSubmit={saveBank} className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-700 dark:bg-slate-800">
                  <h3 className="text-sm font-semibold">{data.bank ? "Replace bank details" : "Add bank details"}</h3>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <input required className={input} placeholder="Bank name" value={bank.bank_name} onChange={(e) => setBank({ ...bank, bank_name: e.target.value })} />
                    <input required className={input} placeholder="Account holder name" value={bank.account_holder} onChange={(e) => setBank({ ...bank, account_holder: e.target.value })} />
                    <input required inputMode="numeric" autoComplete="off" className={input} placeholder="Account number" value={bank.account_number} onChange={(e) => setBank({ ...bank, account_number: e.target.value })} />
                    <input className={input} placeholder="IFSC, for example HDFC0001234" value={bank.ifsc} onChange={(e) => setBank({ ...bank, ifsc: e.target.value })} />
                    <input className={`${input} sm:col-span-2`} placeholder="Branch (optional)" value={bank.branch} onChange={(e) => setBank({ ...bank, branch: e.target.value })} />
                  </div>
                  <button type="submit" disabled={busy} className={btnPrimary}>{busy ? "Saving…" : "Save bank details"}</button>
                </form>
              )}
            </>
          )}

          {tab === "attendance" && (
            <>
              {!data.attendance?.available ? (
                <Card><p className="text-sm text-slate-500">{data.attendance?.note}</p></Card>
              ) : (
                <>
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                    <Stat label="Present (month)" value={data.attendance.this_month.Present} tone="text-emerald-600" />
                    <Stat label="Absent (month)" value={data.attendance.this_month.Absent} tone="text-rose-600" />
                    <Stat label="Late (month)" value={data.attendance.this_month.Late} tone="text-amber-600" />
                    <Stat label="Attendance (month)" value={data.attendance.this_month.attendance_percent == null ? "—" : `${data.attendance.this_month.attendance_percent}%`} />
                  </div>
                  <Card title="Recent days">
                    {data.attendance.recent.length === 0 ? <p className="text-sm text-slate-500">No attendance marked yet.</p> : (
                      <ul className="divide-y divide-slate-100 text-sm dark:divide-slate-700">
                        {data.attendance.recent.map((r) => (
                          <li key={r.date} className="flex justify-between py-2">
                            <span>{r.date}</span>
                            <span className={r.status === "Present" ? "text-emerald-600" : r.status === "Absent" ? "text-rose-600" : "text-amber-600"}>{r.status}{r.reason ? ` · ${r.reason}` : ""}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </Card>
                </>
              )}
            </>
          )}

          {canWrite && tab === "overview" && (
            <Card title="Employment status">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
                <select className={`${input} sm:w-56`} value={statusDraft} onChange={(e) => setStatusDraft(e.target.value)}>
                  <option value="Active">Active</option>
                  <option value="Suspended">Suspended</option>
                  <option value="Inactive">Inactive</option>
                </select>
                <button type="button" disabled={busy || statusDraft === person.status} onClick={saveStatus} className={btnPrimary}>Update status</button>
              </div>
              <p className="mt-2 text-xs text-slate-500">Suspended and inactive staff stay on record and cannot be paid until reactivated.</p>
            </Card>
          )}
        </>
      )}
    </Shell>
  );
}

// ------------------------------------------------------------------ student
export function StudentProfileDrawer({ fetchWithAuth, showToast, studentId, canWrite, onClose, onRecordPayment, onOpenFees }) {
  const [data, setData] = useState(null);
  const [tab, setTab] = useState("overview");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const res = await fetchWithAuth(`${BASE_URL}/accounts/students/${studentId}/profile`);
    const body = await res.json().catch(() => null);
    if (res.ok && body?.success) setData(body);
    else showToast?.(body?.error || "Could not load this student", "error");
  }, [fetchWithAuth, studentId, showToast]);

  useEffect(() => { load(); }, [load]);

  const remind = async () => {
    setBusy(true);
    const res = await fetchWithAuth(`${BASE_URL}/accounts/students/${studentId}/reminder`, { method: "POST" });
    const body = await res.json().catch(() => null);
    setBusy(false);
    if (res.ok && body?.success) showToast?.(body.message, "success");
    else showToast?.(body?.error || "Could not send the reminder", "error");
  };

  const s = data?.student;
  const sum = data?.summary;

  return (
    <Shell
      title={s?.name || "Student"}
      subtitle={s ? [s.student_id, s.class_name].filter(Boolean).join(" · ") : ""}
      initials={s?.initials || "…"}
      badges={s && <>
        <span className="rounded-full bg-white/20 px-2.5 py-1 text-xs font-medium">{s.status}</span>
        {sum && sum.total_pending > 0 && <span className="rounded-full bg-amber-400/25 px-2.5 py-1 text-xs font-semibold text-amber-50">{money(sum.total_pending)} pending</span>}
      </>}
      actions={s && <>
        {canWrite && <button type="button" className={btnGhost} onClick={() => onRecordPayment?.(studentId)}><i className="bi bi-cash-coin mr-1" />Record payment</button>}
        {canWrite && <button type="button" className={btnGhost} disabled={busy || !sum || sum.total_pending <= 0} onClick={remind}><i className="bi bi-bell mr-1" />Send reminder</button>}
        <button type="button" className={btnGhost} onClick={() => onOpenFees?.(studentId)}><i className="bi bi-receipt mr-1" />Full fee ledger</button>
      </>}
      tabs={TABS_STUDENT} tab={tab} setTab={setTab} onClose={onClose}
    >
      {!data ? <Loading /> : (
        <>
          {tab === "overview" && (
            <>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <Stat label="Billed" value={money(sum.total_billed)} />
                <Stat label="Paid" value={money(sum.total_paid)} tone="text-emerald-600" />
                <Stat label="Pending" value={money(sum.total_pending)} tone={sum.total_pending > 0 ? "text-amber-600" : "text-slate-900 dark:text-white"} />
                <Stat label="Overdue" value={sum.overdue_installments} tone={sum.overdue_installments > 0 ? "text-rose-600" : "text-slate-900 dark:text-white"} />
              </div>
              <Card title="Next payment">
                <p className="text-sm">{sum.next_due_date ? `Due on ${sum.next_due_date}` : sum.open_installments === 0 ? "No open fees." : "Due date not set."}</p>
              </Card>
              <Card title="Student">
                <div className="grid grid-cols-2 gap-4">
                  <Field label="Student ID" value={s.student_id} />
                  <Field label="Class" value={s.class_name} />
                  <Field label="Email" value={s.email} />
                  <Field label="Mobile" value={s.mobile} />
                  <Field label="Guardian" value={s.guardian} />
                  <Field label="Guardian mobile" value={s.guardian_mobile} />
                </div>
              </Card>
            </>
          )}

          {tab === "fees" && (
            <Card title="Fee position">
              <dl className="space-y-2 text-sm">
                <div className="flex justify-between"><dt>Open installments</dt><dd>{sum.open_installments}</dd></div>
                <div className="flex justify-between"><dt>Overdue installments</dt><dd>{sum.overdue_installments}</dd></div>
                <div className="flex justify-between"><dt>Total pending</dt><dd className="font-semibold">{money(sum.total_pending)}</dd></div>
              </dl>
              <button type="button" onClick={() => onOpenFees?.(studentId)} className={`${btnPrimary} mt-4`}>Open the full fee ledger</button>
            </Card>
          )}

          {tab === "payments" && (
            <Card title="Recent payments">
              {data.payments.length === 0 ? <p className="text-sm text-slate-500">No payments recorded yet.</p> : (
                <ul className="divide-y divide-slate-100 dark:divide-slate-700">
                  {data.payments.map((p) => (
                    <li key={p.id} className="flex items-center justify-between py-3 text-sm">
                      <div>
                        <p className="font-medium">{formatPaidAt(p.paid_at, p.payment_date)}</p>
                        <p className="text-xs text-slate-500">{p.receipt} · {p.payment_mode}</p>
                      </div>
                      <span className="font-semibold text-emerald-600">{money(p.amount)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          )}
        </>
      )}
    </Shell>
  );
}
