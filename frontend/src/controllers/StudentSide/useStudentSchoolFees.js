import { useCallback, useEffect, useState } from "react";
import { BASE_URL } from "../../config/appConfig";

const EMPTY_SUMMARY = {
  total_billed: 0,
  total_paid: 0,
  total_pending: 0,
  overdue_installments: 0,
  installment_count: 0,
};

// Student dashboard > School Fees. Read-only view of the student's own fees.
export function useStudentSchoolFees(fetchWithAuth, activeSection, showToast) {
  const [loading, setLoading] = useState(false);
  const [summary, setSummary] = useState(EMPTY_SUMMARY);
  const [nextDue, setNextDue] = useState(null);
  const [installments, setInstallments] = useState([]);
  const [payments, setPayments] = useState([]);
  const [loaded, setLoaded] = useState(false);

  const getStudentId = () => {
    try {
      const user = JSON.parse(localStorage.getItem("user"));
      return user?.id ?? null;
    } catch {
      return null;
    }
  };

  const load = useCallback(async () => {
    const studentId = getStudentId();
    if (!fetchWithAuth || !studentId) return;

    setLoading(true);
    try {
      const res = await fetchWithAuth(`${BASE_URL}/accounts/students/${studentId}/school-fees`);
      const data = await res.json().catch(() => null);

      if (!res.ok || !data?.success) {
        throw new Error(data?.error || "Failed to load school fees");
      }

      setSummary({ ...EMPTY_SUMMARY, ...(data.summary || {}) });
      setNextDue(data.next_due || null);
      setInstallments(Array.isArray(data.installments) ? data.installments : []);
      setPayments(Array.isArray(data.payments) ? data.payments : []);
      setLoaded(true);
    } catch (err) {
      console.error("useStudentSchoolFees:", err);
      showToast?.(err.message || "Failed to load school fees", "error");
    } finally {
      setLoading(false);
    }
  }, [fetchWithAuth, showToast]);

  useEffect(() => {
    if (activeSection !== "schoolfees") return;
    load();
  }, [activeSection, load]);

  return { loading, loaded, summary, nextDue, installments, payments, reload: load };
}

export default useStudentSchoolFees;
