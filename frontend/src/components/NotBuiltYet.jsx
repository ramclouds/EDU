// Shown for a menu item whose section is not built yet, so it never opens an empty page.
export default function NotBuiltYet({ title }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 rounded-2xl border border-dashed border-slate-300 bg-white px-6 py-16 text-center dark:border-slate-600 dark:bg-slate-800">
      <span className="flex h-12 w-12 items-center justify-center rounded-full bg-amber-100 text-amber-600">
        <i className="bi bi-tools text-xl" />
      </span>
      <h2 className="text-lg font-semibold text-slate-900 dark:text-white">{title} is not built yet</h2>
      <p className="max-w-md text-sm text-slate-500 dark:text-slate-400">
        This section is planned but not available in this version. Nothing is lost: the menu item will open it once it is built.
      </p>
    </div>
  );
}
