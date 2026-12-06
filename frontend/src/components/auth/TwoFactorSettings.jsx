import { useEffect, useState } from "react";
import QRCode from "qrcode";
import { BASE_URL } from "../../config/appConfig";

// Two-step sign-in with an authenticator app (Microsoft Authenticator, Google Authenticator,
// and others). Same for every user: set up, confirm, turn off. The QR code scans the setup
// link; the key below it works when scanning is not possible.

const card = "rounded-2xl border border-gray-200 bg-white p-5 dark:border-slate-700 dark:bg-slate-800";
const input = "w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900 dark:text-gray-100";
const primary = "rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50";
const quiet = "rounded-lg border border-gray-300 px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 dark:border-slate-600 dark:text-gray-200 dark:hover:bg-slate-700 disabled:opacity-50";

async function call(method, body) {
  const res = await fetch(`${BASE_URL}/me/2fa`, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  return { ok: res.ok, data };
}

// Desktop browsers cannot open otpauth:// links, so the link is offered on phones and tablets only.
const isTouch = typeof window !== "undefined" && window.matchMedia?.("(pointer: coarse)").matches;

export default function TwoFactorSettings() {
  const [status, setStatus] = useState(null); // { enabled, setup_started }
  const [setup, setSetup] = useState(null); // { secret, uri, qr }
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [disabling, setDisabling] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState(null); // { type, text }

  const load = async () => {
    const r = await call("GET");
    if (r.ok) setStatus(r.data);
    else setMessage({ type: "error", text: r.data.error || "Could not load two-step sign-in." });
  };

  useEffect(() => {
    load();
  }, []);

  const startSetup = async () => {
    setBusy(true);
    setMessage(null);
    const r = await call("POST");
    if (r.ok) {
      let qr = null;
      try {
        qr = await QRCode.toDataURL(r.data.uri, { width: 192, margin: 1 });
      } catch {
        qr = null;
      }
      setSetup({ secret: r.data.secret, uri: r.data.uri, qr });
      setCode("");
      setStatus({ enabled: false, setup_started: true });
    } else {
      setMessage({ type: "error", text: r.data.error || "Could not start setup." });
    }
    setBusy(false);
  };

  const confirmSetup = async () => {
    setBusy(true);
    const r = await call("PUT", { code: code.replace(/\s/g, "") });
    if (r.ok) {
      setSetup(null);
      setCode("");
      setMessage({ type: "success", text: "Two-step sign-in is on. You will be asked for a code when you sign in." });
      await load();
    } else {
      setMessage({ type: "error", text: r.data.error || "That code is not right." });
    }
    setBusy(false);
  };

  const turnOff = async () => {
    setBusy(true);
    const r = await fetch(`${BASE_URL}/me/2fa`, {
      method: "DELETE",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password, code: code.replace(/\s/g, "") }),
    });
    const data = await r.json().catch(() => ({}));
    if (r.ok) {
      setDisabling(false);
      setPassword("");
      setCode("");
      setMessage({ type: "success", text: "Two-step sign-in is off." });
      await load();
    } else {
      setMessage({ type: "error", text: data.error || "Could not turn it off." });
    }
    setBusy(false);
  };

  if (!status) {
    return <section className={card}><p className="text-sm text-gray-500">Loading two-step sign-in…</p></section>;
  }

  return (
    <section className={`${card} space-y-4`} aria-labelledby="two-step-title">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 id="two-step-title" className="text-base font-semibold text-gray-900 dark:text-gray-100">Two-step sign-in</h3>
          <p className="mt-1 text-sm text-gray-600 dark:text-gray-400">
            Protect your account with a code from an authenticator app, in addition to your password.
          </p>
        </div>
        <span className={`rounded-full px-3 py-1 text-xs font-semibold ${status.enabled ? "bg-emerald-100 text-emerald-700" : "bg-gray-100 text-gray-600 dark:bg-slate-700 dark:text-gray-300"}`}>
          {status.enabled ? "On" : "Off"}
        </span>
      </div>

      {message && (
        <p role="status" className={`rounded-lg px-3 py-2 text-sm ${message.type === "error" ? "bg-red-50 text-red-700" : "bg-emerald-50 text-emerald-800"}`}>
          {message.text}
        </p>
      )}

      {!status.enabled && !setup && (
        <button type="button" disabled={busy} onClick={startSetup} className={primary}>
          Set up two-step sign-in
        </button>
      )}

      {setup && (
        <div className="grid gap-5 sm:grid-cols-[auto_1fr]">
          <div className="flex flex-col items-center gap-2">
            {setup.qr ? (
              <img src={setup.qr} alt="QR code: scan with your authenticator app" className="h-48 w-48 rounded-lg border border-gray-200 bg-white p-2" />
            ) : (
              <div className="flex h-48 w-48 items-center justify-center rounded-lg border border-dashed border-gray-300 p-3 text-center text-xs text-gray-500">
                QR code unavailable. Use the key on the right.
              </div>
            )}
            {isTouch && (
              <a href={setup.uri} className="text-xs text-indigo-600 hover:underline dark:text-indigo-300">Open in an app on this phone</a>
            )}
          </div>
          <div className="space-y-4">
            <ol className="list-decimal space-y-1 pl-5 text-sm text-gray-700 dark:text-gray-300">
              <li>Open your authenticator app and add an account.</li>
              <li>Scan the QR code, or enter this key manually.</li>
              <li>Type the 6-digit code the app shows.</li>
            </ol>
            <div>
              <p className="text-xs font-medium text-gray-500">Setup key</p>
              <code className="block break-all rounded-lg bg-gray-100 px-3 py-2 font-mono text-sm dark:bg-slate-900">{setup.secret}</code>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <input
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={7}
                value={code}
                onChange={(e) => setCode(e.target.value)}
                placeholder="6-digit code"
                aria-label="6-digit code from your app"
                className={`${input} max-w-[10rem] tracking-[0.3em]`}
              />
              <button type="button" disabled={busy || code.replace(/\s/g, "").length !== 6} onClick={confirmSetup} className={primary}>
                Turn on
              </button>
            </div>
          </div>
        </div>
      )}

      {status.enabled && !disabling && (
        <button type="button" onClick={() => setDisabling(true)} className={quiet}>Turn off two-step sign-in</button>
      )}

      {status.enabled && disabling && (
        <div className="space-y-3 rounded-xl border border-gray-200 p-4 dark:border-slate-700">
          <p className="text-sm text-gray-700 dark:text-gray-300">To turn it off, enter your password and a current code from your app.</p>
          <div className="grid gap-3 sm:grid-cols-2">
            <input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Password" className={input} />
            <input inputMode="numeric" autoComplete="one-time-code" maxLength={7} value={code} onChange={(e) => setCode(e.target.value)} placeholder="6-digit code" className={input} />
          </div>
          <div className="flex gap-2">
            <button type="button" disabled={busy || !password || code.replace(/\s/g, "").length !== 6} onClick={turnOff} className={primary}>Turn off</button>
            <button type="button" onClick={() => setDisabling(false)} className={quiet}>Cancel</button>
          </div>
        </div>
      )}
    </section>
  );
}
