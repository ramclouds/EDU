import { SkeletonRows, SkeletonPanel } from "../ui/Loading";
import { useCallback, useEffect, useState } from "react";
import { ADMIN_TYPES } from "../../controllers/AdminSide/useAdminManagement";

const card = "rounded-2xl border border-gray-100 bg-white shadow-sm dark:border-slate-700 dark:bg-slate-800";
const input = "mt-1 w-full rounded-lg border px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900 dark:text-gray-100";
const btn = "rounded-lg border px-3 py-2 text-xs font-medium sm:py-1.5 dark:border-slate-600 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-slate-700 disabled:opacity-50";
const primary = "rounded-lg bg-gradient-to-r from-indigo-600 to-purple-600 px-4 py-2 text-sm font-medium text-white shadow-md hover:opacity-90 disabled:opacity-50";
const danger = "rounded-lg border border-red-200 px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50 dark:border-red-900 dark:text-red-300 dark:hover:bg-red-950 disabled:opacity-50";

const STATUS_STYLES = {
  Active: "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300",
  Inactive: "bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300",
};

const EMPTY_CREATE = {
  first_name: "", middle_name: "", last_name: "", email: "", username: "", mobile: "",
  admin_type: ADMIN_TYPES?.[0] || "Academic Admin", designation: "", department: "", joining_date: "",
  password: "", role_ids: [],
};

function Modal({ title, subtitle, onClose, wide, children }) {
  return (
    <div className="fixed inset-0 z-[100] flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4">
      <div className={`max-h-[90vh] w-full ${wide ? "max-w-2xl" : "max-w-lg"} overflow-y-auto rounded-t-2xl bg-white p-5 shadow-xl dark:bg-slate-800 sm:rounded-2xl sm:p-6`}>
        <h3 className="text-lg font-semibold text-gray-800 dark:text-gray-100">{title}</h3>
        {subtitle && <p className="mb-4 mt-1 text-sm text-gray-500 dark:text-gray-400">{subtitle}</p>}
        {children}
        <div className="mt-4 flex justify-end">
          <button type="button" onClick={onClose} className={btn}>Close</button>
        </div>
      </div>
    </div>
  );
}

function Field({ label, children, hint }) {
  return (
    <div>
      <label className="text-sm font-medium text-gray-700 dark:text-gray-300">{label}</label>
      {children}
      {hint && <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">{hint}</p>}
    </div>
  );
}

function AdminCreateForm({ api, schoolId, roles, onClose, onSaved }) {
  const [form, setForm] = useState(EMPTY_CREATE);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const update = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }));
  const toggleRole = (id) => setForm((f) => ({
    ...f,
    role_ids: f.role_ids.includes(id) ? f.role_ids.filter((r) => r !== id) : [...f.role_ids, id],
  }));

  const submit = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    const r = await api.createSchoolAdmin(schoolId, form);
    setSaving(false);
    if (!r.ok) {
      setError(r.error || "Could not add the admin.");
      return;
    }
    onSaved("Admin added.");
    onClose();
  };

  return (
    <Modal title="Add school admin" subtitle="The admin signs in with the username and password you set here." onClose={onClose} wide>
      <form onSubmit={submit} className="space-y-3">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <Field label="First name"><input className={input} value={form.first_name} onChange={update("first_name")} required /></Field>
          <Field label="Middle name"><input className={input} value={form.middle_name} onChange={update("middle_name")} /></Field>
          <Field label="Last name"><input className={input} value={form.last_name} onChange={update("last_name")} required /></Field>
          <Field label="Email"><input type="email" className={input} value={form.email} onChange={update("email")} required /></Field>
          <Field label="Username"><input className={input} value={form.username} onChange={update("username")} required /></Field>
          <Field label="Mobile"><input className={input} value={form.mobile} onChange={update("mobile")} /></Field>
          <Field label="Admin type">
            <select className={input} value={form.admin_type} onChange={update("admin_type")}>
              {ADMIN_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
          </Field>
          <Field label="Designation"><input className={input} value={form.designation} onChange={update("designation")} /></Field>
          <Field label="Department"><input className={input} value={form.department} onChange={update("department")} /></Field>
          <Field label="Joining date"><input type="date" className={input} value={form.joining_date} onChange={update("joining_date")} /></Field>
          <Field label="Initial password" hint="At least 12 characters, with a letter and a number.">
            <input type="password" className={input} value={form.password} onChange={update("password")} required />
          </Field>
        </div>
        {roles.length > 0 && (
          <Field label="Roles">
            <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
              {roles.map((r) => (
                <label key={r.id} className="flex items-center gap-2 text-sm text-gray-700 dark:text-gray-300">
                  <input type="checkbox" checked={form.role_ids.includes(r.id)} onChange={() => toggleRole(r.id)} />
                  {r.name}
                </label>
              ))}
            </div>
          </Field>
        )}
        {error && <p className="text-sm text-red-600 dark:text-red-400">{error}</p>}
        <div className="flex justify-end pt-2">
          <button type="submit" disabled={saving} className={primary}>{saving ? "Saving…" : "Add admin"}</button>
        </div>
      </form>
    </Modal>
  );
}

function AdminEditForm({ api, schoolId, adminId, onClose, onSaved }) {
  const [form, setForm] = useState(null);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    (async () => {
      const r = await api.getSchoolAdmin(schoolId, adminId);
      if (r.ok) setForm({ ...r.body, joining_date: r.body.joining_date || "" });
      else setError(r.error || "Could not load the admin.");
    })();
  }, [api, schoolId, adminId]);

  const update = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    const { id, admin_id, user_id, name, roles, status, role, created_at, last_login, two_factor_enabled, ...payload } = form;
    const r = await api.updateSchoolAdmin(schoolId, adminId, payload);
    setSaving(false);
    if (!r.ok) {
      setError(r.error || "Could not save the admin.");
      return;
    }
    onSaved("Profile saved.");
    onClose();
  };

  return (
    <Modal title="Edit admin profile" subtitle="Changes are saved to this school's database." onClose={onClose} wide>
      {!form ? (
        <div>{error ? <p className="py-6 text-center text-sm text-red-600 dark:text-red-400">{error}</p> : <SkeletonPanel />}</div>
      ) : (
        <form onSubmit={submit} className="space-y-3">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <Field label="First name"><input className={input} value={form.first_name || ""} onChange={update("first_name")} required /></Field>
            <Field label="Middle name"><input className={input} value={form.middle_name || ""} onChange={update("middle_name")} /></Field>
            <Field label="Last name"><input className={input} value={form.last_name || ""} onChange={update("last_name")} required /></Field>
            <Field label="Email"><input type="email" className={input} value={form.email || ""} onChange={update("email")} required /></Field>
            <Field label="Username"><input className={input} value={form.username || ""} onChange={update("username")} required /></Field>
            <Field label="Mobile"><input className={input} value={form.mobile || ""} onChange={update("mobile")} /></Field>
            <Field label="Alternate mobile"><input className={input} value={form.alternate_mobile || ""} onChange={update("alternate_mobile")} /></Field>
            <Field label="Designation"><input className={input} value={form.designation || ""} onChange={update("designation")} /></Field>
            <Field label="Department"><input className={input} value={form.department || ""} onChange={update("department")} /></Field>
            <Field label="Qualification"><input className={input} value={form.qualification || ""} onChange={update("qualification")} /></Field>
            <Field label="Specialization"><input className={input} value={form.specialization || ""} onChange={update("specialization")} /></Field>
            <Field label="Joining date"><input type="date" className={input} value={form.joining_date || ""} onChange={update("joining_date")} /></Field>
            <Field label="City"><input className={input} value={form.city || ""} onChange={update("city")} /></Field>
            <Field label="State"><input className={input} value={form.state || ""} onChange={update("state")} /></Field>
            <Field label="Pincode"><input className={input} value={form.pincode || ""} onChange={update("pincode")} /></Field>
          </div>
          <Field label="Address">
            <textarea rows={2} className={input} value={form.address || ""} onChange={update("address")} />
          </Field>
          {error && <p className="text-sm text-red-600 dark:text-red-400">{error}</p>}
          <div className="flex justify-end pt-2">
            <button type="submit" disabled={saving} className={primary}>{saving ? "Saving…" : "Save changes"}</button>
          </div>
        </form>
      )}
    </Modal>
  );
}

function AdminProfileView({ api, schoolId, adminId, onClose, onEdit }) {
  const [profile, setProfile] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    (async () => {
      const r = await api.getSchoolAdmin(schoolId, adminId);
      if (r.ok) setProfile(r.body);
      else setError(r.error || "Could not load the admin.");
    })();
  }, [api, schoolId, adminId]);

  const rows = profile ? [
    ["Admin ID", profile.admin_id], ["Name", profile.name], ["Email", profile.email],
    ["Username", profile.username], ["Mobile", profile.mobile], ["Alternate mobile", profile.alternate_mobile],
    ["Gender", profile.gender], ["Date of birth", profile.date_of_birth], ["Blood group", profile.blood_group],
    ["Admin type", profile.admin_type], ["Role", profile.role], ["Status", profile.status],
    ["Designation", profile.designation], ["Department", profile.department],
    ["Qualification", profile.qualification], ["Specialization", profile.specialization],
    ["Experience (years)", profile.experience_years], ["Joining date", profile.joining_date],
    ["Employment type", profile.employment_type], ["Shift", profile.shift],
    ["Address", profile.address], ["City", profile.city], ["State", profile.state],
    ["Country", profile.country], ["Pincode", profile.pincode],
    ["Two-factor sign-in", profile.two_factor_enabled ? "On" : "Off"],
    ["Last login", profile.last_login ? new Date(profile.last_login).toLocaleString() : "Never"],
    ["Roles", profile.roles?.map((r) => r.name).join(", ") || "None"],
  ] : [];

  return (
    <Modal title={profile ? profile.name : "Admin profile"} subtitle={profile?.username} onClose={onClose} wide>
      {!profile ? (
        <div>{error ? <p className="py-6 text-center text-sm text-red-600 dark:text-red-400">{error}</p> : <SkeletonPanel />}</div>
      ) : (
        <>
          <dl className="grid grid-cols-1 gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
            {rows.map(([label, value]) => (
              <div key={label}>
                <dt className="text-xs uppercase tracking-wide text-gray-400">{label}</dt>
                <dd className="text-gray-800 dark:text-gray-100">{value === null || value === undefined || value === "" ? "—" : String(value)}</dd>
              </div>
            ))}
          </dl>
          <div className="mt-4 flex justify-end">
            <button type="button" onClick={onEdit} className={primary}>Edit profile</button>
          </div>
        </>
      )}
    </Modal>
  );
}

function AdminRolesForm({ api, schoolId, admin, roles, onClose, onSaved }) {
  const [selected, setSelected] = useState((admin.roles || []).map((r) => r.id));
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const toggle = (id) => setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));

  const submit = async () => {
    setSaving(true);
    setError("");
    const r = await api.setSchoolAdminRoles(schoolId, admin.id, selected);
    setSaving(false);
    if (!r.ok) {
      setError(r.error || "Could not save roles.");
      return;
    }
    onSaved(`Roles updated for ${admin.username}.`);
    onClose();
  };

  return (
    <Modal title={`Roles for ${admin.username}`} subtitle="Choose the roles this admin holds in this school." onClose={onClose}>
      <div className="space-y-2">
        {roles.length === 0 && <p className="text-sm text-gray-500">This school has no roles yet.</p>}
        {roles.map((r) => (
          <label key={r.id} className="flex items-start gap-2 text-sm text-gray-700 dark:text-gray-300">
            <input type="checkbox" className="mt-1" checked={selected.includes(r.id)} onChange={() => toggle(r.id)} />
            <span><span className="font-medium">{r.name}</span>{r.description && <span className="block text-xs text-gray-500">{r.description}</span>}</span>
          </label>
        ))}
      </div>
      {error && <p className="mt-3 text-sm text-red-600 dark:text-red-400">{error}</p>}
      <div className="mt-4 flex justify-end">
        <button type="button" disabled={saving} onClick={submit} className={primary}>{saving ? "Saving…" : "Save roles"}</button>
      </div>
    </Modal>
  );
}

function AdminPasswordForm({ api, schoolId, admin, onClose, onDone }) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    const r = await api.resetSchoolAdminPassword(schoolId, admin.id, password);
    setSaving(false);
    if (!r.ok) {
      setError(r.error || "Could not reset the password.");
      return;
    }
    onDone(r.body?.message || "Password updated.");
    onClose();
  };

  return (
    <Modal title={`Reset password for ${admin.username}`} subtitle="The admin is signed out immediately." onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        <Field label="New password" hint="At least 12 characters, with a letter and a number.">
          <input type="password" className={input} value={password} onChange={(e) => setPassword(e.target.value)} required />
        </Field>
        {error && <p className="text-sm text-red-600 dark:text-red-400">{error}</p>}
        <div className="flex justify-end pt-2">
          <button type="submit" disabled={saving} className={primary}>{saving ? "Saving…" : "Set new password"}</button>
        </div>
      </form>
    </Modal>
  );
}

export default function SchoolAdminManagement({ api, schools }) {
  const [schoolId, setSchoolId] = useState(schools[0]?.id ?? null);
  const [roles, setRoles] = useState([]);
  const [admins, setAdmins] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [search, setSearch] = useState("");
  const [modal, setModal] = useState(null); // { type, admin? }

  const school = schools.find((s) => s.id === schoolId);

  const load = useCallback(async (id, query = "") => {
    if (!id) return;
    setLoading(true);
    setError("");
    const [adminResult, roleResult] = await Promise.all([
      api.loadSchoolAdmins(id, query),
      api.loadSchoolRoles(id),
    ]);
    setLoading(false);
    if (adminResult.ok) setAdmins(adminResult.body);
    else if (!adminResult.unauthorized) setError(adminResult.error || "Could not load admins.");
    if (roleResult.ok) setRoles(roleResult.body);
  }, [api]);

  useEffect(() => {
    if (schoolId === null && schools.length > 0) setSchoolId(schools[0].id);
  }, [schools, schoolId]);

  useEffect(() => {
    setSearch("");
    load(schoolId, "");
  }, [schoolId, load]);

  const toggleStatus = async (admin) => {
    const next = admin.status === "Active" ? "Inactive" : "Active";
    if (next === "Inactive" && !window.confirm(`Deactivate ${admin.username}? They will be signed out and cannot sign in until reactivated.`)) return;
    const r = await api.setSchoolAdminStatus(schoolId, admin.id, next);
    if (r.ok) {
      setNotice(`${admin.username} is now ${next.toLowerCase()}.`);
      load(schoolId, search.trim());
    } else {
      setError(r.error || "Could not change the status.");
    }
  };

  if (schools.length === 0) {
    return <div className={`${card} p-4 sm:p-6 text-sm text-gray-500 dark:text-gray-400`}>Create a school first, then manage its admins here.</div>;
  }

  return (
    <div className={`${card} p-4 sm:p-6`}>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-100">School admins</h2>
          <p className="text-sm text-gray-500 dark:text-gray-400">Admins of the selected school. Changes are made in that school's database.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select className="w-full rounded-lg border px-3 py-2 text-sm sm:w-auto sm:py-1.5 dark:border-slate-600 dark:bg-slate-900 dark:text-gray-100" value={schoolId ?? ""} onChange={(e) => setSchoolId(Number(e.target.value))}>
            {schools.map((s) => <option key={s.id} value={s.id}>{s.name} ({s.school_code})</option>)}
          </select>
          <input
            className="w-full rounded-lg border px-3 py-2 text-sm sm:w-auto sm:py-1.5 dark:border-slate-600 dark:bg-slate-900 dark:text-gray-100"
            placeholder="Search name, email or username"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") load(schoolId, search.trim()); }}
          />
          <button type="button" className={btn} onClick={() => load(schoolId, search.trim())}>Search</button>
          <button type="button" className={primary} onClick={() => setModal({ type: "add" })}>Add admin</button>
        </div>
      </div>

      {notice && (
        <div className="mb-3 flex items-center justify-between rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300">
          <span>{notice}</span>
          <button type="button" className="text-xs underline" onClick={() => setNotice("")}>Dismiss</button>
        </div>
      )}
      {error && <div className="mb-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700 dark:bg-red-950 dark:text-red-300">{error}</div>}

      {loading ? (
        <SkeletonRows rows={5} cols={6} />
      ) : admins.length === 0 ? (
        <p className="py-8 text-center text-sm text-gray-500">No admins match. {school ? `${school.name} has no admins yet.` : ""}</p>
      ) : (
        <div className="overflow-x-auto animate-fade-up">
          <table className="min-w-full text-left text-sm">
            <thead className="text-xs uppercase tracking-wide text-gray-500 dark:text-gray-400">
              <tr>
                <th className="py-2 pr-4">Name</th>
                <th className="py-2 pr-4">Username</th>
                <th className="hidden py-2 pr-4 md:table-cell">Email</th>
                <th className="hidden py-2 pr-4 lg:table-cell">Admin type</th>
                <th className="py-2 pr-4">Status</th>
                <th className="py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 dark:divide-slate-700">
              {admins.map((a) => (
                <tr key={a.id} className="text-gray-700 dark:text-gray-200">
                  <td className="py-3 pr-4 font-medium">{a.name}</td>
                  <td className="py-3 pr-4 font-mono text-xs">{a.username}</td>
                  <td className="hidden py-3 pr-4 md:table-cell">{a.email}</td>
                  <td className="hidden py-3 pr-4 lg:table-cell">{a.admin_type}</td>
                  <td className="py-3 pr-4"><span className={`rounded-full px-2 py-0.5 text-xs font-medium ${STATUS_STYLES[a.status] || "bg-gray-100 text-gray-600 dark:bg-slate-700 dark:text-gray-300"}`}>{a.status}</span></td>
                  <td className="py-3">
                    <div className="flex flex-wrap justify-end gap-1">
                      <button type="button" className={btn} onClick={() => setModal({ type: "view", admin: a })}>View</button>
                      <button type="button" className={btn} onClick={() => setModal({ type: "edit", admin: a })}>Edit</button>
                      <button type="button" className={btn} onClick={() => setModal({ type: "roles", admin: a })}>Roles</button>
                      <button type="button" className={btn} onClick={() => setModal({ type: "password", admin: a })}>Reset password</button>
                      <button type="button" className={a.status === "Active" ? danger : btn} onClick={() => toggleStatus(a)}>
                        {a.status === "Active" ? "Deactivate" : "Activate"}
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {modal?.type === "add" && (
        <AdminCreateForm api={api} schoolId={schoolId} roles={roles} onClose={() => setModal(null)}
          onSaved={(message) => { setNotice(message); load(schoolId, search.trim()); }} />
      )}
      {modal?.type === "view" && (
        <AdminProfileView api={api} schoolId={schoolId} adminId={modal.admin.id} onClose={() => setModal(null)}
          onEdit={() => setModal({ type: "edit", admin: modal.admin })} />
      )}
      {modal?.type === "edit" && (
        <AdminEditForm api={api} schoolId={schoolId} adminId={modal.admin.id} onClose={() => setModal(null)}
          onSaved={(message) => { setNotice(message); load(schoolId, search.trim()); }} />
      )}
      {modal?.type === "roles" && (
        <AdminRolesForm api={api} schoolId={schoolId} admin={modal.admin} roles={roles} onClose={() => setModal(null)}
          onSaved={(message) => { setNotice(message); load(schoolId, search.trim()); }} />
      )}
      {modal?.type === "password" && (
        <AdminPasswordForm api={api} schoolId={schoolId} admin={modal.admin} onClose={() => setModal(null)}
          onDone={(message) => setNotice(message)} />
      )}
    </div>
  );
}
