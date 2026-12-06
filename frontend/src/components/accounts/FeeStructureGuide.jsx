import { useEffect } from "react";

// Step-by-step guide for creating a fee structure. Opened from the info button in the
// Fee Structure section of the Accounts dashboard.

const FIELDS = [
  ["Name", "What the fee is called on the student's dashboard. Example: Tuition 2026-27."],
  ["Fee category", "The type of fee: Tuition, Transport, Hostel, Exam, and so on. It only groups fees for reports."],
  ["Academic year", "The year this fee belongs to. Choose the batch you created in Academic."],
  ["Who pays", "Whole school, one class, one class and section, or one student. For one student, search the name, then pick the student."],
  ["Plan type", "Annual: one payment. Midterm: two payments. Monthly: one payment each month. Installments: a set number of payments you choose."],
  ["Total amount", "The full amount each student owes for this fee, in rupees. Example: 12000."],
  ["First due date", "The date the first payment is due. Later payments follow from it."],
  ["Number of payments and months between", "Used by Midterm, Monthly and Installments. Example: 12 payments, 1 month apart. Leave empty to use the default for the plan."],
  ["Custom split (optional)", "Set each payment's amount and date yourself. The amounts must add up to the total."],
];

const STEPS = [
  "Click + New Fee Structure, then fill in the fields below.",
  "Check the Schedule preview. It shows every payment, its date and amount, and how many students it will bill.",
  "Click Save fee structure. This only saves the template. Nobody is billed yet.",
  "In the Fee structures list, click Apply. Only then do the students see the fee on their dashboard.",
];

export default function FeeStructureGuide({ open, onClose }) {
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-[120] flex items-center justify-center bg-black/50 p-4" role="dialog" aria-modal="true" aria-labelledby="fee-guide-title" onClick={onClose}>
      <div className="flex max-h-[90vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl dark:bg-slate-800" onClick={(e) => e.stopPropagation()}>
        <header className="flex items-start justify-between gap-4 border-b border-gray-100 p-5 dark:border-slate-700">
          <div>
            <h2 id="fee-guide-title" className="text-lg font-semibold text-gray-900 dark:text-white">How to create a fee structure</h2>
            <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">Creating a fee and billing students are two separate steps.</p>
          </div>
          <button type="button" onClick={onClose} aria-label="Close" className="rounded-lg p-2 text-gray-500 hover:bg-gray-100 dark:hover:bg-slate-700">
            <i className="bi bi-x-lg" />
          </button>
        </header>

        <div className="space-y-6 overflow-y-auto p-5">
          <section>
            <h3 className="mb-2 text-sm font-semibold text-gray-800 dark:text-gray-100">Steps</h3>
            <ol className="list-decimal space-y-1.5 pl-5 text-sm text-gray-700 dark:text-gray-300">
              {STEPS.map((s) => <li key={s}>{s}</li>)}
            </ol>
          </section>

          <section>
            <h3 className="mb-2 text-sm font-semibold text-gray-800 dark:text-gray-100">What to fill in</h3>
            <dl className="divide-y divide-gray-100 rounded-xl border border-gray-100 dark:divide-slate-700 dark:border-slate-700">
              {FIELDS.map(([label, text]) => (
                <div key={label} className="grid gap-1 p-3 sm:grid-cols-[11rem_1fr]">
                  <dt className="text-sm font-medium text-gray-800 dark:text-gray-100">{label}</dt>
                  <dd className="text-sm text-gray-600 dark:text-gray-400">{text}</dd>
                </div>
              ))}
            </dl>
          </section>

          <section className="rounded-xl bg-indigo-50 p-4 text-sm text-indigo-900 dark:bg-indigo-950/40 dark:text-indigo-200">
            <p className="font-semibold">Example: one student, paid monthly</p>
            <ul className="mt-2 list-disc space-y-1 pl-5">
              <li>Name: Tuition 2026-27</li>
              <li>Who pays: One student, Ali Khan</li>
              <li>Plan type: Monthly</li>
              <li>Total amount: 12000</li>
              <li>First due date: 05 Apr 2026</li>
              <li>Number of payments: 12, 1 month apart</li>
            </ul>
            <p className="mt-2">Result: 12 payments of 1000 each, due on the 5th of each month, starting in April 2026. Ali sees all 12 on the school fees page after you click Apply.</p>
          </section>

          <p className="text-xs text-gray-500 dark:text-gray-400">
            Tip: a structure that has already been applied can't change its amount or schedule. Create a new one instead, or deactivate the old one.
          </p>
        </div>

        <footer className="flex justify-end border-t border-gray-100 p-4 dark:border-slate-700">
          <button type="button" onClick={onClose} className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700">Got it</button>
        </footer>
      </div>
    </div>
  );
}
