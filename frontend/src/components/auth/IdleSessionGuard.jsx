import { useCallback, useEffect, useRef, useState } from "react";
import { BASE_URL } from "../../config/appConfig";

// Signs a school user out after the idle time set for their role. Activity in any tab keeps the
// session alive, and the user is warned shortly before the end. Mounted once for the whole app
// and does nothing on the sign-in pages or for developers (they have their own sessions).

const ACTIVITY_KEY = "edu_last_activity";
// Developers (the developer console, /developer/...) and school users have separate sessions.
// The same guard covers both, choosing the sign-in flag, endpoints and sign-in page for the area.
const isDeveloperArea = () => window.location.pathname.startsWith("/developer");
const areaConfig = () =>
  isDeveloperArea()
    ? { flag: "dev_signed_in", session: `${BASE_URL}/developer/session`, logout: `${BASE_URL}/developer/logout`, signIn: "/developer/login" }
    : { flag: "signed_in", session: `${BASE_URL}/me/session`, logout: `${BASE_URL}/logout`, signIn: "/" };
const HEARTBEAT_MS = 60 * 1000;
const EVENTS = ["pointerdown", "keydown", "scroll", "touchstart", "wheel"];

export default function IdleSessionGuard() {
  const [policy, setPolicy] = useState(null); // { idle_minutes, warning_seconds }
  const [warning, setWarning] = useState(false);
  const [secondsLeft, setSecondsLeft] = useState(0);
  const lastLocal = useRef(Date.now());
  const lastHeartbeat = useRef(0);
  const signingOut = useRef(false);

  const signedIn = () => Boolean(localStorage.getItem(areaConfig().flag));
  const onSignInPage = () => ["/", "/Login", "/developer/login"].includes(window.location.pathname);

  const markActive = useCallback(() => {
    const now = Date.now();
    lastLocal.current = now;
    localStorage.setItem(ACTIVITY_KEY, String(now));
  }, []);

  const signOut = useCallback(async (reason) => {
    if (signingOut.current) return;
    signingOut.current = true;
    try {
      await fetch(areaConfig().logout, { method: "POST", credentials: "include" });
    } catch {
      // The server ends an idle session on its own; clearing this browser is what matters here.
    }
    localStorage.removeItem(areaConfig().flag);
    localStorage.removeItem(ACTIVITY_KEY);
    window.location.assign(`${areaConfig().signIn}?reason=${reason}`);
  }, []);

  // Load this user's policy (also renews the server session).
  useEffect(() => {
    if (!signedIn() || onSignInPage()) return undefined;
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch(areaConfig().session, { credentials: "include" });
        if (res.ok && !cancelled) {
          const data = await res.json();
          setPolicy(data);
          lastHeartbeat.current = Date.now();
        }
      } catch {
        // Offline: the server will still end an idle session.
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  // Activity from this tab and from other tabs.
  useEffect(() => {
    if (!policy) return undefined;
    EVENTS.forEach((e) => window.addEventListener(e, markActive, { passive: true }));
    window.addEventListener("mousemove", markActive, { passive: true });
    return () => {
      EVENTS.forEach((e) => window.removeEventListener(e, markActive));
      window.removeEventListener("mousemove", markActive);
    };
  }, [policy, markActive]);

  // Check the idle time once a second. Uses timestamps, so it is correct after a laptop sleeps.
  useEffect(() => {
    if (!policy) return undefined;
    const idleMs = policy.idle_minutes * 60 * 1000;
    const warnMs = policy.warning_seconds * 1000;
    const timer = setInterval(() => {
      if (!signedIn()) return;
      const last = Math.max(lastLocal.current, Number(localStorage.getItem(ACTIVITY_KEY) || 0));
      const idle = Date.now() - last;
      if (idle >= idleMs) {
        clearInterval(timer);
        signOut("inactive");
        return;
      }
      const inWarning = idle >= idleMs - warnMs;
      setWarning(inWarning);
      if (inWarning) setSecondsLeft(Math.max(0, Math.ceil((idleMs - idle) / 1000)));

      // Keep the server session alive while the person is working.
      if (!inWarning && Date.now() - lastHeartbeat.current >= HEARTBEAT_MS && last > lastHeartbeat.current) {
        lastHeartbeat.current = Date.now();
        fetch(areaConfig().session, { credentials: "include" }).catch(() => {});
      }
    }, 1000);
    return () => clearInterval(timer);
  }, [policy, signOut]);

  if (!warning) return null;

  return (
    <div className="fixed inset-0 z-[200] flex items-center justify-center bg-black/50 p-4" role="alertdialog" aria-modal="true" aria-labelledby="idle-title">
      <div className="w-full max-w-md rounded-2xl bg-white p-6 text-center shadow-2xl dark:bg-slate-800">
        <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-amber-100 text-amber-600">
          <i className="bi bi-clock-history text-xl" />
        </div>
        <h2 id="idle-title" className="text-lg font-semibold text-gray-900 dark:text-white">Still there?</h2>
        <p className="mt-2 text-sm text-gray-600 dark:text-gray-300">
          You have not been active for a while. You will be signed out in <strong>{secondsLeft}</strong> seconds to keep your account safe.
        </p>
        <div className="mt-5 flex justify-center gap-3">
          <button type="button" onClick={markActive} className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700">
            Stay signed in
          </button>
          <button type="button" onClick={() => signOut("signed-out")} className="rounded-lg border border-gray-300 px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 dark:border-slate-600 dark:text-gray-200">
            Sign out now
          </button>
        </div>
      </div>
    </div>
  );
}
