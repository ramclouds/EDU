// Printable payment receipt. Opens a clean page with the school's name, the student, the
// payment and the fees it settled, then starts the browser's print dialog (Save as PDF works).

const escapeHtml = (value) =>
  String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");

const money = (value) =>
  `₹${Number(value || 0).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export function printPaymentReceipt({ schoolName, student, payment, allocations = [], remainingPending = null }) {
  const win = window.open("", "_blank", "width=800,height=900");
  if (!win) {
    window.alert("Allow pop-ups for this site to print the receipt.");
    return;
  }

  const rows = allocations.length
    ? allocations
        .map(
          (a) =>
            `<tr><td>${escapeHtml(a.title)}</td><td class="num">${money(a.amount)}</td><td class="num">${money(a.balance)}</td></tr>`,
        )
        .join("")
    : `<tr><td colspan="3">Payment ${escapeHtml(payment.receipt_number)}</td></tr>`;

  win.document.write(`<!doctype html><html><head><meta charset="utf-8"><title>Receipt ${escapeHtml(payment.receipt_number)}</title>
<style>
  body{font-family:system-ui,Segoe UI,Arial,sans-serif;color:#111;margin:40px;}
  h1{font-size:20px;margin:0;} .muted{color:#666;font-size:12px;}
  .head{display:flex;justify-content:space-between;align-items:flex-start;border-bottom:2px solid #111;padding-bottom:12px;}
  .grid{display:grid;grid-template-columns:1fr 1fr;gap:8px 24px;margin:20px 0;font-size:14px;}
  table{width:100%;border-collapse:collapse;font-size:14px;margin-top:8px;}
  th,td{border-bottom:1px solid #ddd;padding:8px;text-align:left;} th{background:#f5f5f5;}
  .num{text-align:right;} .total{font-size:18px;font-weight:700;text-align:right;margin-top:12px;}
  .foot{margin-top:40px;font-size:12px;color:#666;}
  @media print{ body{margin:16px;} }
</style></head><body>
  <div class="head">
    <div><h1>${escapeHtml(schoolName)}</h1><div class="muted">Fee receipt</div></div>
    <div style="text-align:right"><strong>Receipt ${escapeHtml(payment.receipt_number)}</strong><div class="muted">${escapeHtml(payment.payment_date)}</div></div>
  </div>
  <div class="grid">
    <div><strong>Student:</strong> ${escapeHtml(student?.name || "—")}</div>
    <div><strong>Student ID:</strong> ${escapeHtml(student?.student_id || "—")}</div>
    <div><strong>Class:</strong> ${escapeHtml(student?.class_name || "—")}</div>
    <div><strong>Payment mode:</strong> ${escapeHtml(payment.payment_mode)}</div>
    ${payment.transaction_ref ? `<div><strong>Reference:</strong> ${escapeHtml(payment.transaction_ref)}</div>` : ""}
  </div>
  <table><thead><tr><th>Fee</th><th class="num">Paid now</th><th class="num">Balance after</th></tr></thead>
  <tbody>${rows}</tbody></table>
  <div class="total">Amount received: ${money(payment.amount)}</div>
  ${remainingPending !== null ? `<div class="muted" style="text-align:right">Pending fees after this payment: ${money(remainingPending)}</div>` : ""}
  <div class="foot">This is a computer-generated receipt. Keep it for your records.</div>
  <script>window.onload=function(){window.print();};</script>
</body></html>`);
  win.document.close();
}
