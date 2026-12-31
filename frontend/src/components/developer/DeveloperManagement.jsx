import { SkeletonRows } from "../ui/Loading";
import { useCallback, useEffect, useState } from "react";

const card = "rounded-2xl border border-gray-100 bg-white shadow-sm dark:border-slate-700 dark:bg-slate-800";
const input = "mt-1 w-full rounded-lg border px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900 dark:text-gray-100";
const btn = "rounded-lg border px-3 py-2 text-xs font-medium sm:py-1.5 dark:border-slate-600 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-slate-700 disabled:opacity-50";
const primary = "rounded-lg bg-gradient-to-r from-indigo-600 to-purple-600 px-4 py-2 text-sm font-medium text-white shadow-md hover:opacity-90 disabled:opacity-50";
const danger = "rounded-lg border border-red-200 px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50 dark:border-red-900 dark:text-red-300 dark:hover:bg-red-950 disabled:opacity-50";

const ROLE_STYLES = {
  owner: "bg-indigo-100 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300",
  developer: "bg-gray-100 text-gray-700 dark:bg-slate-700 dark:text-gray-300",
};
const STATUS_STYLES = {
  Active: "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300",
  Inactive: "bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300",
};

const EMPTY_FORM = { first_name: "", last_name: "", email: "", username: "", role: "developer", password: "" };

function Badge({ text, styles }) {
  return <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${styles}`}>{text}</span>;
}

function Modal({ title, subtitle, onClose, children }) {
  return (
    <div className="fixed inset-0 z-[100] flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4">
      <div className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-t-2xl bg-white p-5 shadow-xl dark:bg-slate-800 sm:rounded-2xl sm:p-6">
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

// Add or edit a developer. Passwords are only set when adding (or via the reset action).
function DeveloperForm({ api, existing, onClose, onSaved, isOwner }) {
  const [form, setForm] = useState(existing ? { ...EMPTY_FORM, ...existing, password: "" } : EMPTY_FORM);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const update = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    const payload = existing
      ? { first_name: form.first_name, last_name: form.last_name, email: form.email, username: form.username }
      : { ...form };
    const r = existing ? await api.updateDeveloper(existing.id, payload) : await api.createDeveloper(payload);
    setSaving(false);
    if (!r.ok) {
      setError(r.error || "Could not save.");
      return;
    }
    if (existing && isOwner && form.role !== existing.role) {
      const roleResult = await api.setDeveloperRole(existing.id, form.role);
      if (!roleResult.ok) {
        setError(roleResult.error || "Profile saved, but the role could not be changed.");
        onSaved();
        return;
      }
    }
    onSaved();
    onClose();
  };

  return (
    <Modal
      title={existing ? "Edit developer" : "Add developer"}
      subtitle={existing ? "Update the profile. Role and sign-in status have their own actions." :
        "Creates a developer who can sign in to this dashboard with the password you set."}
      onClose={onClose}
    >
      <form onSubmit={submit} className="space-y-3">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label className="text-sm font-medium text-gray-700 dark:text-gray-300">First name</label>
            <input className={input} value={form.first_name} onChange={update("first_name")} required />
          </div>
          <div>
            <label className="text-sm font-medium text-gray-700 dark:text-gray-300">Last name</label>
            <input className={input} value={form.last_name} onChange={update("last_name")} />
          </div>
          <div>
            <label className="text-sm font-medium text-gray-700 dark:text-gray-300">Email</label>
            <input type="email" className={input} value={form.email} onChange={update("email")} required />
          </div>
          <div>
            <label className="text-sm font-medium text-gray-700 dark:text-gray-300">Username</label>
            <input className={input} value={form.username} onChange={update("username")} required />
          </div>
          {isOwner && (
            <div>
              <label className="text-sm font-medium text-gray-700 dark:text-gray-300">Role</label>
              <select className={input} value={form.role} onChange={update("role")}>
                <option value="developer">Developer</option>
                <option value="owner">Owner</option>
              </select>
            </div>
          )}
          {!existing && (
            <div>
              <label className="text-sm font-medium text-gray-700 dark:text-gray-300">Initial password</label>
              <input type="password" className={input} value={form.password} onChange={update("password")} required />
              <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">At least 12 characters, with a letter and a number.</p>
            </div>
          )}
        </div>
        {error && <p className="text-sm text-red-600 dark:text-red-400">{error}</p>}
        <div className="flex justify-end gap-2 pt-2">
          <button type="submit" disabled={saving} className={primary}>{saving ? "Saving…" : "Save"}</button>
        </div>
      </form>
    </Modal>
  );
}

function ResetPasswordForm({ api, developer, onClose, onDone }) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    const r = await api.resetDeveloperPassword(developer.id, password);
    setSaving(false);
    if (!r.ok) {
      setError(r.error || "Could not reset the password.");
      return;
    }
    onDone(r.body?.message || "Password updated.");
    onClose();
  };

  return (
    <Modal
      title={`Reset password for ${developer.username}`}
      subtitle="The developer is signed out immediately. Share the new password through a secure channel."
      onClose={onClose}
    >
      <form onSubmit={submit} className="space-y-3">
        <div>
          <label className="text-sm font-medium text-gray-700 dark:text-gray-300">New password</label>
          <input type="password" className={input} value={password} onChange={(e) => setPassword(e.target.value)} required />
          <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">At least 12 characters, with a letter and a number.</p>
        </div>
        {error && <p className="text-sm text-red-600 dark:text-red-400">{error}</p>}
        <div className="flex justify-end pt-2">
          <button type="submit" disabled={saving} className={primary}>{saving ? "Saving…" : "Set new password"}</button>
        </div>
      </form>
    </Modal>
  );
}

export default function DeveloperManagement({ api, developer }) {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [forbidden, setForbidden] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [search, setSearch] = useState("");
  const [showAdd, setShowAdd] = useState(false);
  const [editing, setEditing] = useState(null);
  const [resetting, setResetting] = useState(null);

  const isOwner = developer?.role === "owner" || rows.some((r) => r.username === developer?.username && r.role === "owner");
  const me = developer?.username;

  const load = useCallback(async (query = "") => {
    setLoading(true);
    setError("");
    const r = await api.loadDevelopers(query);
    setLoading(false);
    if (r.ok) {
      setRows(r.body);
      setForbidden(false);
    } else if (r.body?.error_code === "OWNER_REQUIRED") {
      setForbidden(true);
      setRows([]);
    } else if (!r.unauthorized) {
      setError(r.error || "Could not load developers.");
    }
  }, [api]);

  useEffect(() => { load(""); }, [load]);

  const toggleStatus = async (dev) => {
    const next = dev.status === "Active" ? "inactive" : "active";
    if (next === "inactive" && !window.confirm(`Deactivate ${dev.username}? They will be signed out and cannot sign in until reactivated.`)) return;
    const r = await api.setDeveloperStatus(dev.id, next);
    if (r.ok) {
      setNotice(`${dev.username} is now ${r.body.status.toLowerCase()}.`);
      load(search);
    } else {
      setError(r.error || "Could not change the status.");
    }
  };

  const toggleRole = async (dev) => {
    const next = dev.role === "owner" ? "developer" : "owner";
    const message = next === "owner"
      ? `Make ${dev.username} a platform owner? Owners can manage every developer.`
      : `Remove owner access from ${dev.username}?`;
    if (!window.confirm(message)) return;
    const r = await api.setDeveloperRole(dev.id, next);
    if (r.ok) {
      setNotice(`${dev.username} is now ${next}.`);
      load(search);
    } else {
      setError(r.error || "Could not change the role.");
    }
  };

  if (forbidden) {
    return (
      <div className={`${card} p-4 sm:p-6`}>
        <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-100">Developers</h2>
        <p className="mt-2 text-sm text-gray-500 dark:text-gray-400">
          Only platform owners can manage developers. You can update your own profile from the menu at the top right.
        </p>
      </div>
    );
  }

  return (
    <div className={`${card} p-4 sm:p-6`}>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-gray-800 dark:text-gray-100">Developers</h2>
          <p className="text-sm text-gray-500 dark:text-gray-400">Platform owners and developers who sign in to this dashboard.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input
            className="w-full rounded-lg border px-3 py-2 text-sm sm:w-auto sm:py-1.5 dark:border-slate-600 dark:bg-slate-900 dark:text-gray-100"
            placeholder="Search name, email or username"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") load(search.trim()); }}
          />
          <button type="button" className={btn} onClick={() => load(search.trim())}>Search</button>
          <button type="button" className={primary} onClick={() => setShowAdd(true)}>Add developer</button>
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
      ) : rows.length === 0 ? (
        <p className="py-8 text-center text-sm text-gray-500">No developers match your search.</p>
      ) : (
        <div className="overflow-x-auto animate-fade-up">
          <table className="min-w-full text-left text-sm">
            <thead className="text-xs uppercase tracking-wide text-gray-500 dark:text-gray-400">
              <tr>
                <th className="py-2 pr-4">Name</th>
                <th className="py-2 pr-4">Username</th>
                <th className="hidden py-2 pr-4 md:table-cell">Email</th>
                <th className="py-2 pr-4">Role</th>
                <th className="py-2 pr-4">Status</th>
                <th className="hidden py-2 pr-4 lg:table-cell">2FA</th>
                <th className="py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 dark:divide-slate-700">
              {rows.map((dev) => {
                const self = dev.username === me;
                return (
                  <tr key={dev.id} className="text-gray-700 dark:text-gray-200">
                    <td className="py-3 pr-4 font-medium">{dev.name}{self && <span className="ml-2 text-xs text-gray-400">(you)</span>}</td>
                    <td className="py-3 pr-4 font-mono text-xs">{dev.username}</td>
                    <td className="hidden py-3 pr-4 md:table-cell">{dev.email}</td>
                    <td className="py-3 pr-4"><Badge text={dev.role} styles={ROLE_STYLES[dev.role] || ROLE_STYLES.developer} /></td>
                    <td className="py-3 pr-4"><Badge text={dev.status} styles={STATUS_STYLES[dev.status] || ""} /></td>
                    <td className="hidden py-3 pr-4 lg:table-cell">{dev.totp_enabled ? "On" : "Off"}</td>
                    <td className="py-3">
                      <div className="flex flex-wrap justify-end gap-1">
                        <button type="button" className={btn} onClick={() => setEditing(dev)}>Edit</button>
                        {!self && <button type="button" className={btn} onClick={() => toggleRole(dev)}>
                          {dev.role === "owner" ? "Remove owner" : "Make owner"}
                        </button>}
                        <button type="button" className={btn} onClick={() => setResetting(dev)}>Reset password</button>
                        {!self && (
                          <button type="button" className={dev.status === "Active" ? danger : btn} onClick={() => toggleStatus(dev)}>
                            {dev.status === "Active" ? "Deactivate" : "Activate"}
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {showAdd && (
        <DeveloperForm api={api} isOwner={isOwner} onClose={() => setShowAdd(false)} onSaved={() => { setNotice("Developer added."); load(search); }} />
      )}
      {editing && (
        <DeveloperForm api={api} existing={editing} isOwner={isOwner} onClose={() => setEditing(null)} onSaved={() => { setNotice("Profile saved."); load(search); }} />
      )}
      {resetting && (
        <ResetPasswordForm api={api} developer={resetting} onClose={() => setResetting(null)} onDone={(message) => setNotice(message)} />
      )}
    </div>
  );
}
