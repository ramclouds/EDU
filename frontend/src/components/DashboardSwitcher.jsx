import { useEffect } from "react";
import toast from "react-hot-toast";
import { useLocation, useNavigate } from "react-router-dom";
import { useDashboardAccess } from "../controllers/Auth/useDashboardAccess";

// "MY DASHBOARDS": every dashboard this user may open, each with its own icon. Placed in the
// sidebar footer, below the scrolling sections, so it is always visible. Used by every
// dashboard, so the group looks and behaves the same everywhere.

const ICONS = {
  "super-admin-dashboard": "bi-shield-lock",
  "academic-admin-dashboard": "bi-mortarboard",
  "accounts-admin-dashboard": "bi-bank",
  "library-admin-dashboard": "bi-journal-bookmark",
  "hostel-admin-dashboard": "bi-building",
  "hr-admin-dashboard": "bi-people",
  "teacher-dashboard": "bi-person-workspace",
  "student-dashboard": "bi-person-badge",
};

export default function DashboardSwitcher({ expanded = true }) {
  const { dashboards, refresh } = useDashboardAccess();
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const current = "/" + (location.pathname.split("/").filter(Boolean)[0] || "");
  const others = dashboards.filter((d) => d.route !== current && (d.can_view || d.plan_locked));
  if (others.length === 0) return null;

  return (
    <div className="space-y-1" aria-label="My dashboards">
      {expanded && (
        <p className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wide text-gray-400 dark:text-gray-500">
          My dashboards
        </p>
      )}
      {others.map((d) => {
        const icon = ICONS[d.key] || "bi-grid";
        const locked = Boolean(d.plan_locked);
        return (
          <button
            key={d.key}
            type="button"
            onClick={() => (locked ? toast.error(d.plan_message, { duration: 7000 }) : navigate(d.route))}
            title={locked ? `${d.label}: not in your plan` : d.label}
            aria-label={d.label}
            className={`flex w-full items-center gap-3 rounded-xl px-3 py-2 text-left text-sm transition ${
              locked
                ? "text-gray-400 hover:bg-gray-100 dark:text-gray-500 dark:hover:bg-slate-700"
                : "text-gray-700 hover:bg-indigo-50 hover:text-indigo-700 dark:text-gray-200 dark:hover:bg-slate-700 dark:hover:text-indigo-300"
            }`}
          >
            <i className={`bi ${locked ? "bi-lock" : icon} w-5 shrink-0 text-center text-base`} aria-hidden="true" />
            {expanded && <span className="truncate">{d.label}</span>}
          </button>
        );
      })}
    </div>
  );
}
