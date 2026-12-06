import { useEffect, useState } from "react";

// Period times for the timetable. Each school defines its own: 1-hour periods, 45-minute
// periods with breaks, half-hour periods, and so on. Lectures take their times from here.

const PRESETS = [
  { label: "1-hour periods", start: "09:00", length: 60, count: 6, gap: 0 },
  { label: "45-minute periods", start: "08:00", length: 45, count: 8, gap: 5 },
  { label: "30-minute periods", start: "08:30", length: 30, count: 12, gap: 0 },
];

const toMinutes = (t) => {
  const [h, m] = String(t || "").split(":").map(Number);
  return Number.isFinite(h) && Number.isFinite(m) ? h * 60 + m : null;
};
const toHHMM = (n) => `${String(Math.floor(n / 60)).padStart(2, "0")}:${String(n % 60).padStart(2, "0")}`;

// Same rules as the server: builds rows from a start time, a length, a count and a gap.
function buildRows(start, length, count, gap) {
  const startMin = toMinutes(start);
  const rows = [];
  let cursor = startMin;
  for (let i = 0; i < count; i += 1) {
    rows.push({
      period_no: i + 1,
      label: `Period ${i + 1}`,
      start: toHHMM(cursor),
      end: toHHMM(cursor + length),
      is_break: false,
    });
    cursor += length + gap;
  }
  return rows;
}

const inputCls = "w-full min-w-0 rounded-lg border px-2.5 py-2 text-sm dark:border-slate-600 dark:bg-slate-900 dark:text-gray-100";
const btn = "rounded-lg border px-3 py-2 text-xs font-medium dark:border-slate-600 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-slate-700 disabled:opacity-50";
const primary = "rounded-lg bg-gradient-to-r from-indigo-600 to-purple-600 px-4 py-2 text-sm font-medium text-white shadow-md hover:opacity-90 disabled:opacity-50";

export default function TimetablePeriodsManager({ open, onClose, periods, saving, onSave }) {
  const [rows, setRows] = useState([]);
  const [errors, setErrors] = useState([]);
  const [gen, setGen] = useState({ start: "08:00", length: 45, count: 8, gap: 5 });
  const [dirty, setDirty] = useState(false);

  useEffect(() => {
    if (!open) return;
    setRows(
      (periods || []).map((p) => ({
        period_no: p.period_no,
        label: p.label,
        start: p.start,
        end: p.end,
        is_break: Boolean(p.is_break),
      })),
    );
    setErrors([]);
    setDirty(false);
  }, [open, periods]);

  if (!open) return null;

  const update = (index, patch) => {
    setRows((list) => list.map((r, i) => (i === index ? { ...r, ...patch } : r)));
    setDirty(true);
  };
  const remove = (index) => {
    setRows((list) => list.filter((_, i) => i !== index));
    setDirty(true);
  };
  const addRow = () => {
    const last = rows[rows.length - 1];
    const start = last ? last.end : "09:00";
    const startMin = toMinutes(start) ?? 540;
    setRows((list) => [
      ...list,
      {
        period_no: list.length ? Math.max(...list.map((r) => Number(r.period_no) || 0)) + 1 : 1,
        label: "",
        start,
        end: toHHMM(Math.min(startMin + 60, 1439)),
        is_break: false,
      },
    ]);
    setDirty(true);
  };
  const applyGenerated = (values) => {
    setRows(buildRows(values.start, Number(values.length), Number(values.count), Number(values.gap)));
    setGen(values);
    setErrors([]);
    setDirty(true);
  };

  const save = async () => {
    setErrors([]);
    const result = await onSave(
      rows.map((r) => ({
        period_no: Number(r.period_no),
        label: r.label,
        start: r.start,
        end: r.end,
        is_break: Boolean(r.is_break),
      })),
    );
    if (!result.ok) setErrors(result.errors || ["Could not save the periods"]);
    else onClose();
  };

  return (
    <div className="fixed inset-0 z-[120] flex items-center justify-center bg-black/50 p-4" role="dialog" aria-modal="true" aria-labelledby="periods-title">
      <div className="flex max-h-[90vh] w-full max-w-3xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl dark:bg-slate-800">
        <header className="border-b border-gray-100 p-5 dark:border-slate-700">
          <h2 id="periods-title" className="text-lg font-semibold text-gray-900 dark:text-white">Period times</h2>
          <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
            Define the time slots once. Lectures take their times from these periods. Changing a period's times updates the
            lectures that use it. A period that still has lectures cannot be removed.
          </p>
        </header>

        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          {/* Generator */}
          <section className="space-y-3 rounded-xl border border-gray-100 p-4 dark:border-slate-700">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm font-semibold text-gray-800 dark:text-gray-100">Generate a regular timetable</p>
              <div className="flex flex-wrap gap-1.5">
                {PRESETS.map((preset) => (
                  <button key={preset.label} type="button" className={btn} onClick={() => applyGenerated({ start: preset.start, length: preset.length, count: preset.count, gap: preset.gap })}>
                    {preset.label}
                  </button>
                ))}
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
              <label className="space-y-1 text-xs text-gray-600 dark:text-gray-300">First starts
                <input type="time" className={inputCls} value={gen.start} onChange={(e) => setGen({ ...gen, start: e.target.value })} />
              </label>
              <label className="space-y-1 text-xs text-gray-600 dark:text-gray-300">Length (min)
                <input type="number" min={5} max={480} className={inputCls} value={gen.length} onChange={(e) => setGen({ ...gen, length: e.target.value })} />
              </label>
              <label className="space-y-1 text-xs text-gray-600 dark:text-gray-300">Count
                <input type="number" min={1} max={30} className={inputCls} value={gen.count} onChange={(e) => setGen({ ...gen, count: e.target.value })} />
              </label>
              <label className="space-y-1 text-xs text-gray-600 dark:text-gray-300">Gap (min)
                <input type="number" min={0} className={inputCls} value={gen.gap} onChange={(e) => setGen({ ...gen, gap: e.target.value })} />
              </label>
              <div className="flex items-end">
                <button type="button" className={`${btn} w-full`} onClick={() => applyGenerated(gen)}>Generate</button>
              </div>
            </div>
            <p className="text-[11px] text-gray-500 dark:text-gray-400">Generating replaces the rows below. You can then adjust any row.</p>
          </section>

          {/* Rows */}
          <section className="space-y-2">
            <div className="hidden grid-cols-12 gap-2 px-1 text-[11px] font-semibold uppercase tracking-wide text-gray-500 sm:grid dark:text-gray-400">
              <span className="col-span-1">No.</span>
              <span className="col-span-4">Label</span>
              <span className="col-span-2">Starts</span>
              <span className="col-span-2">Ends</span>
              <span className="col-span-2">Break</span>
              <span className="col-span-1" />
            </div>
            {rows.length === 0 && (
              <p className="rounded-xl border border-dashed border-gray-300 p-6 text-center text-xs text-gray-500 dark:border-slate-600">
                No periods yet. Generate a regular timetable above, or add periods one by one.
              </p>
            )}
            {rows.map((r, index) => (
              <div key={index} className="grid grid-cols-2 items-center gap-2 rounded-xl border border-gray-100 p-2 sm:grid-cols-12 dark:border-slate-700">
                <input type="number" min={1} max={30} aria-label="Period number" className={`${inputCls} sm:col-span-1`} value={r.period_no} onChange={(e) => update(index, { period_no: e.target.value })} />
                <input aria-label="Label" className={`${inputCls} sm:col-span-4`} value={r.label} placeholder={`Period ${r.period_no || index + 1}`} onChange={(e) => update(index, { label: e.target.value })} />
                <input type="time" aria-label="Starts" className={`${inputCls} sm:col-span-2`} value={r.start} onChange={(e) => update(index, { start: e.target.value })} />
                <input type="time" aria-label="Ends" className={`${inputCls} sm:col-span-2`} value={r.end} onChange={(e) => update(index, { end: e.target.value })} />
                <label className="flex items-center gap-2 text-xs text-gray-600 sm:col-span-2 dark:text-gray-300">
                  <input type="checkbox" checked={r.is_break} onChange={(e) => update(index, { is_break: e.target.checked })} />
                  Break
                </label>
                <button type="button" className="text-xs font-medium text-red-600 hover:underline sm:col-span-1 dark:text-red-300" onClick={() => remove(index)}>Remove</button>
              </div>
            ))}
            <button type="button" className={btn} onClick={addRow}>+ Add period</button>
          </section>

          {errors.length > 0 && (
            <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">
              <p className="font-semibold">Fix these before saving:</p>
              <ul className="mt-1 list-disc space-y-0.5 pl-5">
                {errors.map((e) => <li key={e}>{e}</li>)}
              </ul>
            </div>
          )}
        </div>

        <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-gray-100 p-4 dark:border-slate-700">
          <span className="text-xs text-gray-500 dark:text-gray-400">{dirty ? "Unsaved changes" : `${rows.length} period(s)`}</span>
          <div className="flex gap-2">
            <button type="button" className={btn} onClick={onClose} disabled={saving}>Cancel</button>
            <button type="button" className={primary} onClick={save} disabled={saving || rows.length === 0}>
              {saving ? "Saving…" : "Save periods"}
            </button>
          </div>
        </footer>
      </div>
    </div>
  );
}
