import { useState } from "react";

const input = "mt-1 w-full rounded-lg border px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900 dark:text-gray-100";
const primary = "rounded-lg bg-gradient-to-r from-indigo-600 to-purple-600 px-4 py-2 text-sm font-medium text-white shadow-md hover:opacity-90 disabled:opacity-50";
const danger = "rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white shadow-md hover:bg-red-700 disabled:cursor-not-allowed disabled:opacity-50";

// Permanent school deletion. Two steps, both required:
//   1. download the school's full backup (the delete is refused without a recent one)
//   2. type the school code, enter your own password, and confirm the data cannot be recovered
export default function SchoolDangerZone({ school, api, onDeleted }) {
  const [exportId, setExportId] = useState(null);
  const [backupName, setBackupName] = useState("");
  const [exporting, setExporting] = useState(false);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [acknowledged, setAcknowledged] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const downloadBackup = async () => {
    setExporting(true);
    setError("");
    setNotice("");
    const r = await api.downloadSchoolExport(school.id);
    setExporting(false);
    if (!r.ok) {
      setError(r.error || "The backup could not be created.");
      return;
    }
    setExportId(r.exportId);
    setBackupName(r.fileName);
    setNotice("Backup downloaded. Keep it somewhere safe before you delete the school.");
  };

  const ready = Boolean(exportId) && code.trim() === school.school_code && password.length > 0 && acknowledged && !busy;

  const submit = async () => {
    if (!window.confirm(`Permanently delete ${school.name}? This cannot be undone.`)) return;
    setBusy(true);
    setError("");
    const r = await api.deleteSchool(school.id, { confirm_code: code.trim(), password, export_id: exportId });
    setBusy(false);
    if (!r.ok) {
      if (r.body?.error_code === "EXPORT_REQUIRED") {
        setExportId(null);
        setBackupName("");
      }
      setError(r.error || "The school could not be deleted.");
      return;
    }
    onDeleted(r.body?.message);
  };

  return (
    <section className="rounded-2xl border border-red-200 bg-red-50/40 p-5 dark:border-red-900 dark:bg-red-950/30">
      <h3 className="text-base font-semibold text-red-700 dark:text-red-300">Danger zone</h3>
      <p className="mt-2 text-sm text-gray-700 dark:text-gray-300">
        Deleting <strong>{school.name}</strong> permanently removes its database, including every student, staff
        member, admin, fee, attendance and academic record, and its platform settings and domains.
        <strong> This cannot be undone.</strong>
      </p>

      <div className="mt-4 rounded-xl border border-gray-200 bg-white p-4 dark:border-slate-700 dark:bg-slate-800">
        <p className="text-sm font-medium text-gray-800 dark:text-gray-100">Step 1 · Download a full backup</p>
        <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
          A zip file with every table of this school. Passwords and session secrets are not included.
          The backup must be made within the last hour of deletion.
        </p>
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <button type="button" onClick={downloadBackup} disabled={exporting || busy} className={primary}>
            {exporting ? "Preparing backup…" : exportId ? "Download a new backup" : "Download backup"}
          </button>
          {exportId && <span className="text-xs text-emerald-700 dark:text-emerald-300">Ready: {backupName}</span>}
        </div>
        {notice && <p className="mt-2 text-sm text-emerald-700 dark:text-emerald-300">{notice}</p>}
      </div>

      <div className={`mt-4 space-y-3 rounded-xl border border-gray-200 bg-white p-4 dark:border-slate-700 dark:bg-slate-800 ${exportId ? "" : "opacity-50"}`}>
        <p className="text-sm font-medium text-gray-800 dark:text-gray-100">Step 2 · Confirm deletion</p>
        <div>
          <label className="text-sm font-medium text-gray-700 dark:text-gray-300">
            Type <code className="font-mono">{school.school_code}</code> to confirm
          </label>
          <input className={input} value={code} onChange={(e) => setCode(e.target.value)} autoComplete="off" disabled={!exportId} />
        </div>
        <div>
          <label className="text-sm font-medium text-gray-700 dark:text-gray-300">Your developer password</label>
          <input type="password" className={input} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" disabled={!exportId} />
        </div>
        <label className="flex items-start gap-2 text-sm text-gray-700 dark:text-gray-300">
          <input type="checkbox" className="mt-1" checked={acknowledged} onChange={(e) => setAcknowledged(e.target.checked)} disabled={!exportId} />
          <span>I have the backup, and I understand the school's data cannot be recovered after deletion.</span>
        </label>
        {error && <p className="text-sm text-red-600 dark:text-red-400">{error}</p>}
        <div className="pt-1">
          <button type="button" disabled={!ready} onClick={submit} className={danger}>
            {busy ? "Deleting…" : "Delete school permanently"}
          </button>
        </div>
      </div>
    </section>
  );
}
