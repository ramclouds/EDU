import { useState } from "react";

// The fields for a school's own database server. Used by the create-school wizard and by
// the school's Database panel, so both collect and check the same things.
//
// Required: host and database name. User and password are optional (some servers have none).
// Everything else is optional and defaults safely:
//  - network is detected from the host address,
//  - the connection is always verified (TLS), against the CA certificate if one is given,
//    otherwise against the server's standard trusted CAs,
//  - consent is optional, but if any consent field is filled, all of it must be.

export const EMPTY_EXTERNAL = {
  network: "auto",
  host: "",
  port: "3306",
  database_name: "",
  username: "",
  password: "",
  ssl_mode: "VERIFY_IDENTITY",
  ca_pem: "",
  compressed: false,
  comment: "",
  consent_name: "",
  consent_reference: "",
  consent_confirmed: false,
};

// True when the required fields are filled in. User, password, consent and TLS are optional.
export function externalReady(v) {
  return Boolean(v.host.trim() && v.database_name.trim());
}

const CONTROL = "input w-full min-w-0";

// Full class names, so Tailwind can see them (it cannot read classes built at runtime).
const SPAN = { 2: "sm:col-span-2", 3: "sm:col-span-3", 4: "sm:col-span-4", 6: "sm:col-span-6" };

function Field({ label, hint, span = 6, required = false, children }) {
  return (
    <div className={`flex min-w-0 flex-col gap-1.5 ${SPAN[span]}`}>
      <span className="text-xs font-medium text-gray-700 dark:text-gray-300">
        {label}
        {required && <span className="ml-0.5 text-red-500" aria-hidden="true">*</span>}
      </span>
      {children}
      {hint && <span className="text-[11px] leading-snug text-gray-500 dark:text-gray-400">{hint}</span>}
    </div>
  );
}

function PasswordInput({ value, onChange, placeholder, autoComplete = "new-password", required = false }) {
  const [shown, setShown] = useState(false);
  return (
    <div className="relative">
      <input
        className={`${CONTROL} pr-16`}
        type={shown ? "text" : "password"}
        value={value}
        onChange={onChange}
        placeholder={placeholder}
        autoComplete={autoComplete}
        required={required}
      />
      <button
        type="button"
        onClick={() => setShown((v) => !v)}
        className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md px-2 py-1 text-[11px] font-medium text-indigo-600 hover:bg-indigo-50 dark:text-indigo-300 dark:hover:bg-slate-700"
        aria-label={shown ? "Hide password" : "Show password"}
      >
        {shown ? "Hide" : "Show"}
      </button>
    </div>
  );
}

export default function ExternalDatabaseFields({ value, onChange, hasSavedPassword = false, hasSavedCa = false }) {
  const set = (key) => (e) => onChange({ [key]: e.target.value });
  const setBool = (key) => (e) => onChange({ [key]: e.target.checked });

  return (
    <div className="space-y-4">
      {/* The four required fields */}
      <div className="grid grid-cols-1 gap-x-4 gap-y-4 sm:grid-cols-6">
        <Field label="Hostname / IP" span={4} required hint="The database server's name or IP address. No http:// and no port.">
          <input className={CONTROL} value={value.host} onChange={set("host")} placeholder="db.school.example.org" autoComplete="off" required />
        </Field>
        <Field label="Port" span={2}>
          <input className={CONTROL} inputMode="numeric" value={value.port} onChange={set("port")} />
        </Field>

        <Field label="Username" span={3} hint="Optional. Leave empty only if the server has no user account for this connection.">
          <input className={CONTROL} value={value.username} onChange={set("username")} autoComplete="off" />
        </Field>
        <Field
          label="Password"
          span={3}
          hint={
            hasSavedPassword && !value.password
              ? "A password is saved. Leave empty to keep it."
              : !value.password
                ? "Optional. Empty means the server has no password. Production databases should have one."
                : "Stored encrypted. It is never shown again."
          }
        >
          <PasswordInput value={value.password} onChange={set("password")} placeholder={hasSavedPassword ? "•••••••• saved" : ""} />
        </Field>

        <Field label="Database name" span={6} required hint="One database per school. Its tables are created here if it is empty.">
          <input className={CONTROL} value={value.database_name} onChange={set("database_name")} placeholder="school_db" autoComplete="off" required />
        </Field>
      </div>

      <p className="flex items-start gap-2 rounded-xl bg-emerald-50 p-3 text-xs text-emerald-800 dark:bg-emerald-950/30 dark:text-emerald-200">
        <span aria-hidden="true">🔒</span>
        <span>
          The connection is always verified. Standard certificates are checked automatically. Amazon RDS and some other
          managed databases need their provider's CA bundle, which you paste under Advanced options.
        </span>
      </p>

      {/* Everything optional, collapsed by default */}
      <details className="group rounded-xl border border-gray-100 p-4 dark:border-slate-700">
        <summary className="flex cursor-pointer list-none items-center justify-between gap-3 text-sm font-semibold text-gray-700 dark:text-gray-200">
          <span>Advanced options <span className="font-normal text-gray-500 dark:text-gray-400">(optional)</span></span>
          <span className="text-xs text-indigo-600 group-open:hidden dark:text-indigo-300">Show</span>
          <span className="hidden text-xs text-indigo-600 group-open:inline dark:text-indigo-300">Hide</span>
        </summary>

        <div className="mt-4 space-y-5">
          <div className="grid grid-cols-1 gap-x-4 gap-y-4 sm:grid-cols-6">
            <Field label="Network access" span={3} hint="Auto-detect works for almost every school. Choose it only if the host name is ambiguous.">
              <select className={CONTROL} value={value.network} onChange={set("network")}>
                <option value="auto">Detect automatically (recommended)</option>
                <option value="private">Private network (VPN or private address)</option>
                <option value="public">Public internet</option>
              </select>
            </Field>
            <Field label="Encryption (TLS)" span={3} hint="Verified by default. Disable only on a private network you control.">
              <select className={CONTROL} value={value.ssl_mode} onChange={set("ssl_mode")}>
                <option value="VERIFY_IDENTITY">Verify identity (recommended)</option>
                <option value="VERIFY_CA">Verify certificate authority only</option>
                {value.network === "private" && <option value="DISABLED">Disabled (private network only)</option>}
              </select>
            </Field>
            {value.ssl_mode !== "DISABLED" && (
              <Field
                label="CA certificate (PEM)"
                span={6}
                hint={hasSavedCa ? "A certificate is saved. Paste one only to replace it." : "Needed for Amazon RDS and other providers that use their own CA: paste the provider's CA bundle (the whole PEM file). Leave empty for standard trusted CAs."}
              >
                <textarea className={`${CONTROL} min-h-[6rem] font-mono text-xs`} rows={4} value={value.ca_pem} onChange={set("ca_pem")} placeholder="-----BEGIN CERTIFICATE----- (optional)" />
              </Field>
            )}
          </div>

          <div className="grid grid-cols-1 gap-x-4 gap-y-4 sm:grid-cols-6">
            <div className="sm:col-span-6">
              <label className="flex items-start gap-2 text-sm text-gray-700 dark:text-gray-200">
                <input type="checkbox" className="mt-0.5" checked={Boolean(value.compressed)} onChange={setBool("compressed")} />
                <span>
                  Compressed client/server protocol
                  <span className="block text-[11px] text-gray-500 dark:text-gray-400">Useful on slow or metered links. Leave off on a fast local network.</span>
                </span>
              </label>
            </div>
            <Field label="Comment" span={6} hint="Internal note for the developer team, up to 255 characters.">
              <textarea className={`${CONTROL} min-h-[4.5rem]`} rows={2} maxLength={255} value={value.comment} onChange={set("comment")} placeholder="Optional" />
            </Field>
          </div>

          <fieldset className="space-y-3 rounded-xl border border-dashed border-gray-300 p-4 dark:border-slate-600">
            <legend className="px-1 text-[11px] font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400">
              Consent (optional)
            </legend>
            <p className="text-[11px] text-gray-500 dark:text-gray-400">
              Record the school's consent if you have it. If you fill in one of these fields, fill in both and confirm.
            </p>
            <div className="grid grid-cols-1 gap-x-4 gap-y-4 sm:grid-cols-2">
              <Field label="School representative who gave consent">
                <input className={CONTROL} value={value.consent_name} onChange={set("consent_name")} placeholder="Full name and role" />
              </Field>
              <Field label="Consent reference" hint="A letter, email or ticket number kept on file.">
                <input className={CONTROL} value={value.consent_reference} onChange={set("consent_reference")} placeholder="e.g. CONSENT-2026-014" />
              </Field>
            </div>
            <label className="flex items-start gap-2 text-xs text-gray-700 dark:text-gray-200">
              <input
                type="checkbox"
                className="mt-0.5"
                checked={Boolean(value.consent_confirmed)}
                onChange={setBool("consent_confirmed")}
              />
              <span>
                The school has given written consent for this database to be connected and for the developer to access the
                data in it. Recorded in the audit log.
              </span>
            </label>
          </fieldset>
        </div>
      </details>
    </div>
  );
}
