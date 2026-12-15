// Shared time formatting for the accounts screens.
// Times are stored in UTC. Values without a timezone are read as UTC, so every user sees the
// correct local time. Records without a recorded time show the date and say so, instead of
// showing a midnight time that was never taken.

const PARTS = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?)?/;

function toDateUtc(value) {
  if (!value) return null;
  const m = String(value).match(PARTS);
  if (!m) return null;
  const [, y, mo, d, h = "0", mi = "0", s = "0"] = m;
  return new Date(Date.UTC(Number(y), Number(mo) - 1, Number(d), Number(h), Number(mi), Number(s)));
}

const FORMAT = { dateStyle: "medium", timeStyle: "short" };

export function formatWhen(value, fallback = "—") {
  const date = toDateUtc(value);
  if (!date || Number.isNaN(date.getTime())) return fallback;
  return date.toLocaleString("en-IN", FORMAT);
}

// A payment's time, or its date alone when the time was not recorded (older payments).
export function formatPaidAt(paidAt, paymentDate) {
  if (paidAt) return formatWhen(paidAt, paymentDate || "—");
  if (!paymentDate) return "—";
  const d = toDateUtc(paymentDate);
  if (!d) return paymentDate;
  return `${d.toLocaleDateString("en-IN", { dateStyle: "medium", timeZone: "UTC" })} · time not recorded`;
}
