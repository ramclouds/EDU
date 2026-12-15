// Loading states for the developer dashboard. Each component respects prefers-reduced-motion
// through the rules in css/loading.css, so the animation stops for users who ask for less motion.

export function Skeleton({ className = "" }) {
  return <div aria-hidden="true" className={`skeleton rounded-md ${className}`} />;
}

export function SkeletonStat() {
  return (
    <div role="status" aria-label="Loading" className="rounded-2xl border border-gray-100 bg-white p-4 shadow-sm dark:border-slate-700 dark:bg-slate-800">
      <Skeleton className="h-3 w-20" />
      <Skeleton className="mt-3 h-7 w-16" />
    </div>
  );
}

// Table-shaped placeholder: a header row and a number of body rows.
export function SkeletonRows({ rows = 5, cols = 5 }) {
  return (
    <div role="status" aria-label="Loading" className="space-y-3 py-2">
      <div className="flex gap-4 border-b border-gray-100 pb-3 dark:border-slate-700">
        {Array.from({ length: cols }).map((_, i) => (
          <Skeleton key={`h${i}`} className="h-3 flex-1" />
        ))}
      </div>
      {Array.from({ length: rows }).map((_, r) => (
        <div key={r} className="flex items-center gap-4" style={{ animationDelay: `${r * 90}ms` }}>
          {Array.from({ length: cols }).map((_, c) => (
            <Skeleton key={c} className={`h-4 flex-1 ${c === 0 ? "max-w-[10rem]" : ""}`} />
          ))}
        </div>
      ))}
    </div>
  );
}

// A whole panel placeholder: title, a line of text, and a block of content.
export function SkeletonPanel({ title }) {
  return (
    <div role="status" aria-label="Loading" className="space-y-4 p-6">
      {title && <p className="text-sm text-gray-400 dark:text-gray-500">{title}</p>}
      <Skeleton className="h-6 w-1/3" />
      <Skeleton className="h-4 w-2/3" />
      <div className="grid grid-cols-1 gap-3 pt-2 sm:grid-cols-2">
        <Skeleton className="h-20" />
        <Skeleton className="h-20" />
        <Skeleton className="h-20" />
        <Skeleton className="h-20" />
      </div>
    </div>
  );
}

// Small inline spinner for buttons and inline actions.
export function Spinner({ className = "" }) {
  return <span aria-hidden="true" className={`spin-ring inline-block h-3.5 w-3.5 align-[-2px] ${className}`} />;
}

// Centered loading message with animated dots, for full-area waits.
export function LoadingBlock({ label = "Loading" }) {
  return (
    <div role="status" className="flex flex-col items-center justify-center gap-3 py-12 text-sm text-gray-500 dark:text-gray-400">
      <div className="flex gap-1.5" aria-hidden="true">
        <span className="dot-bounce h-2 w-2 rounded-full bg-indigo-500" />
        <span className="dot-bounce h-2 w-2 rounded-full bg-indigo-500" style={{ animationDelay: "150ms" }} />
        <span className="dot-bounce h-2 w-2 rounded-full bg-purple-500" style={{ animationDelay: "300ms" }} />
      </div>
      <span>{label}…</span>
    </div>
  );
}
