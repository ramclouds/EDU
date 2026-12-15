import { useEffect, useState } from "react";
import TenantDomains from "./TenantDomains";
import TenantDatabase from "./TenantDatabase";
import SchoolBrandingEditor from "./SchoolBrandingEditor";
import SchoolMailPanel from "./SchoolMailPanel";
import PlanEditor from "./PlanEditor";

// Settings for one school, split into named sections. One section is shown at a time, so
// the drawer stays short and each area has a single clear purpose.

export const SETTINGS_SECTIONS = [
  { key: "general", label: "General", description: "The school's name, contact details and logo." },
  { key: "subscription", label: "Subscription", description: "Plan, paid period, trial, and whether the school can sign in." },
  { key: "domains", label: "Domains", description: "Web addresses that open this school's sign-in page." },
  { key: "branding", label: "Branding", description: "Colours and images shown to this school's users." },
  { key: "email", label: "Email", description: "How this school's outgoing email is sent." },
  { key: "database", label: "Database", description: "Where the school's data is stored. Optional: move it to the school's own database server." },
  { key: "danger", label: "Danger zone", description: "Suspend or archive the school. Its users lose access." },
];

const card = "rounded-2xl border border-gray-100 bg-white p-5 shadow-sm dark:border-slate-700 dark:bg-slate-800";
const input = "mt-1 w-full rounded-lg border px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900 dark:text-gray-100";
const btn = "rounded-lg border px-3 py-2 text-xs font-medium sm:py-1.5 dark:border-slate-600 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-slate-700 disabled:opacity-50";
const primary = "rounded-lg bg-gradient-to-r from-indigo-600 to-purple-600 px-4 py-2 text-sm font-medium text-white shadow-md hover:opacity-90 disabled:opacity-50";
const danger = "rounded-lg border border-red-200 px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50 disabled:opacity-50 dark:border-red-900 dark:text-red-300 dark:hover:bg-red-950";

const fmtDate = (iso) => (iso ? new Date(iso).toLocaleDateString() : "—");
const toEdit = (d) => (d ? { name: d.name, contact_email: d.contact_email || "", contact_phone: d.contact_phone || "", address: d.address || "" } : null);

function SectionCard({ title, description, children }) {
  return (
    <section className={`${card} space-y-4`}>
      <header>
        <h3 className="text-sm font-semibold text-gray-800 dark:text-gray-100">{title}</h3>
        {description && <p className="mt-0.5 text-xs text-gray-500 dark:text-gray-400">{description}</p>}
      </header>
      {children}
    </section>
  );
}

function Field({ label, children }) {
  return (
    <label className="block text-sm font-medium text-gray-700 dark:text-gray-200">
      {label}
      {children}
    </label>
  );
}

export default function SchoolSettings({ schoolId, detail, api, busy, act, reload, onChanged, logo, section, onSection }) {
  const [edit, setEdit] = useState(() => toEdit(detail));
  const [subPlan, setSubPlan] = useState("Basic");
  const [subEnd, setSubEnd] = useState("");
  const tomorrow = new Date(Date.now() + 86400000).toISOString().slice(0, 10);

  useEffect(() => setEdit(toEdit(detail)), [detail]);

  const current = SETTINGS_SECTIONS.find((s) => s.key === section) || SETTINGS_SECTIONS[0];

  return (
    <div className="space-y-4">
      {/* Section switcher */}
      <nav aria-label="Settings sections" className="flex gap-1 overflow-x-auto pb-1">
        {SETTINGS_SECTIONS.map((s) => (
          <button
            key={s.key}
            type="button"
            aria-current={s.key === current.key ? "page" : undefined}
            onClick={() => onSection(s.key)}
            className={`shrink-0 rounded-full px-3 py-1.5 text-xs font-medium transition ${
              s.key === current.key
                ? "bg-indigo-600 text-white shadow-sm"
                : s.key === "danger"
                  ? "text-red-600 hover:bg-red-50 dark:text-red-300 dark:hover:bg-red-950/40"
                  : "text-gray-600 hover:bg-gray-100 dark:text-gray-300 dark:hover:bg-slate-700"
            }`}
          >
            {s.label}
          </button>
        ))}
      </nav>
      <p className="text-xs text-gray-500 dark:text-gray-400">{current.description}</p>

      {current.key === "general" && edit && (
        <div className="space-y-4">
          {logo}
          <SectionCard title="School details" description="Shown on reports and on the school's sign-in page.">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Field label="Name">
                <input className={input} value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} />
              </Field>
              <Field label="Contact email">
                <input className={input} value={edit.contact_email} onChange={(e) => setEdit({ ...edit, contact_email: e.target.value })} />
              </Field>
              <Field label="Contact phone">
                <input className={input} value={edit.contact_phone} onChange={(e) => setEdit({ ...edit, contact_phone: e.target.value })} />
              </Field>
              <Field label="Address">
                <input className={input} value={edit.address} onChange={(e) => setEdit({ ...edit, address: e.target.value })} />
              </Field>
            </div>
            <div className="flex justify-end">
              <button type="button" disabled={busy} className={primary} onClick={() => act(() => api.updateSchool(schoolId, { ...edit }))}>
                Save details
              </button>
            </div>
          </SectionCard>
        </div>
      )}

      {current.key === "subscription" && (
        <div className="space-y-4">
          <SectionCard
            title="Current subscription"
            description={`Status ${detail.status} · plan ${detail.plan}${detail.subscription_ends_at ? ` · paid until ${fmtDate(detail.subscription_ends_at)}` : " · no paid subscription"}`}
          >
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Field label="Plan">
                <select className={input} value={subPlan} onChange={(e) => setSubPlan(e.target.value)}>
                  {["Basic", "Pro", "Enterprise"].map((p) => <option key={p}>{p}</option>)}
                </select>
              </Field>
              <Field label="Subscription ends">
                <input type="date" min={tomorrow} className={input} value={subEnd} onChange={(e) => setSubEnd(e.target.value)} />
              </Field>
            </div>
            <div className="flex justify-end">
              <button type="button" disabled={busy || !subEnd} className={primary} onClick={() => act(() => api.activateSubscription(schoolId, subPlan, subEnd))}>
                Activate or renew
              </button>
            </div>
            {!detail.subscription_ends_at && (
              <div className="flex flex-wrap items-center gap-2 border-t border-gray-100 pt-3 dark:border-slate-700">
                <span className="text-xs text-gray-500 dark:text-gray-400">Extend trial:</span>
                {[7, 14, 30].map((d) => (
                  <button key={d} type="button" disabled={busy} className={btn} onClick={() => act(() => api.extendTrial(schoolId, d))}>+{d} days</button>
                ))}
              </div>
            )}
          </SectionCard>
          <PlanEditor schoolId={detail.id} school={detail} api={api} onSaved={reload} />
        </div>
      )}

      {current.key === "domains" && <TenantDomains schoolId={detail.id} api={api} />}
      {current.key === "branding" && <SchoolBrandingEditor schoolId={detail.id} schoolName={detail.name} api={api} />}
      {current.key === "email" && <SchoolMailPanel schoolId={detail.id} schoolName={detail.name} api={api} />}
      {current.key === "database" && <TenantDatabase schoolId={detail.id} api={api} />}

      {current.key === "danger" && (
        <SectionCard title="Access" description="Suspending blocks sign-in for every user of this school. Reactivating restores it.">
          <div className="flex flex-wrap gap-2">
            {detail.status === "Suspended" ? (
              <button type="button" disabled={busy} className={btn} onClick={() => act(() => api.setSchoolStatus(schoolId, "reactivate"))}>Reactivate school</button>
            ) : (
              <button type="button" disabled={busy} className={btn} onClick={() => act(() => api.setSchoolStatus(schoolId, "suspend"))}>Suspend school</button>
            )}
            {!detail.is_archived && (
              <button
                type="button"
                disabled={busy}
                className={danger}
                onClick={() => {
                  if (window.confirm("Archive this school? Its users will be locked out.")) act(() => api.setSchoolStatus(schoolId, "archive"));
                }}
              >
                Archive school
              </button>
            )}
          </div>
          <p className="text-xs text-gray-500 dark:text-gray-400">Every change here is recorded in the audit log.</p>
        </SectionCard>
      )}
    </div>
  );
}
