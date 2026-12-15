import { useCallback, useEffect, useRef, useState } from "react";
import { BASE_URL } from "../../config/appConfig";

export const FEE_CATEGORIES = [
  "Tuition",
  "Admission",
  "Transport",
  "Hostel",
  "Exam",
  "Library",
  "Lab",
  "Sports",
  "Miscellaneous",
];

export const PLAN_TYPES = [
  { value: "Annual", label: "Annual (one payment)", hasCount: false },
  { value: "Midterm", label: "Midterm (two payments)", hasCount: true },
  { value: "Monthly", label: "Monthly", hasCount: true },
  { value: "Installments", label: "Installments", hasCount: true },
];

export const SCOPES = [
  { value: "school", label: "Whole school" },
  { value: "class", label: "A class" },
  { value: "section", label: "A class and section" },
  { value: "student", label: "One student" },
];

const EMPTY_FORM = {
  name: "",
  fee_category: "Tuition",
  batch_id: "",
  scope: "class",
  division_id: "",
  section_id: "",
  student_id: "",
  student_label: "",
  plan_type: "Annual",
  amount: "",
  due_date: "",
  installment_count: "",
  interval_months: "",
  description: "",
};

const EMPTY_PREVIEW = {
  loading: false,
  error: null,
  total: 0,
  schedule: [],
  target_count: 0,
  sample_students: [],
};

export const formatMoney = (value) =>
  `₹${Number(value || 0).toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;

async function readJson(res) {
  return res.json().catch(() => null);
}

// Accounts Admin > Fee Structure section
export function useFeeStructures({ fetchWithAuth, showToast }) {
  const [structures, setStructures] = useState([]);
  const [targets, setTargets] = useState({
    batches: [],
    divisions: [],
    sections: [],
    classes: [],
  });
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [applyingId, setApplyingId] = useState(null);
  const [busyId, setBusyId] = useState(null);

  const [showStructureForm, setShowStructureForm] = useState(false);
  const [editingStructure, setEditingStructure] = useState(null);
  const [structureForm, setStructureForm] = useState(EMPTY_FORM);
  const [useCustomSplit, setUseCustomSplit] = useState(false);
  const [customRows, setCustomRows] = useState([{ amount: "", due_date: "" }]);
  const [preview, setPreview] = useState(EMPTY_PREVIEW);
  const [studentQuery, setStudentQuery] = useState("");
  const [studentResults, setStudentResults] = useState([]);

  const fetchedRef = useRef(false);
  const previewRequestRef = useRef(0);

  const loadStructures = useCallback(async () => {
    if (!fetchWithAuth) return;

    setLoading(true);
    try {
      const res = await fetchWithAuth(`${BASE_URL}/accounts/fee-structures`);
      const data = await readJson(res);

      if (!res.ok || !data?.success) {
        throw new Error(data?.error || "Failed to load fee structures");
      }

      setStructures(Array.isArray(data.fee_structures) ? data.fee_structures : []);
    } catch (err) {
      console.error("useFeeStructures:", err);
      showToast?.(err.message || "Failed to load fee structures", "error");
    } finally {
      setLoading(false);
    }
  }, [fetchWithAuth, showToast]);

  const loadTargets = useCallback(async () => {
    if (!fetchWithAuth) return;

    try {
      const res = await fetchWithAuth(`${BASE_URL}/accounts/fee-targets`);
      const data = await readJson(res);

      if (res.ok && data?.success) {
        setTargets({
          batches: data.batches || [],
          divisions: data.divisions || [],
          sections: data.sections || [],
          classes: data.classes || [],
        });
      }
    } catch (err) {
      console.error("useFeeStructures (targets):", err);
    }
  }, [fetchWithAuth]);

  useEffect(() => {
    if (!fetchWithAuth) return;
    if (fetchedRef.current) return;
    fetchedRef.current = true;

    loadStructures();
    loadTargets();
  }, [fetchWithAuth, loadStructures, loadTargets]);

  // Sections that really exist for the chosen class (from the class combinations).
  const divisionIdNum = Number(structureForm.division_id);
  const sectionOptions = (() => {
    if (!divisionIdNum) return [];
    const ids = new Set(
      targets.classes
        .filter((c) => c.division_id === divisionIdNum && c.section_id)
        .map((c) => c.section_id),
    );
    return targets.sections.filter((s) => ids.has(s.id));
  })();

  // ---------- form state ----------
  const updateStructureForm = useCallback((key, value) => {
    setStructureForm((form) => {
      const next = { ...form, [key]: value };

      // Changing the scope clears the ids that no longer apply.
      if (key === "scope") {
        if (value === "school") {
          next.division_id = "";
          next.section_id = "";
          next.student_id = "";
          next.student_label = "";
        } else if (value === "class") {
          next.section_id = "";
          next.student_id = "";
          next.student_label = "";
        } else if (value === "section") {
          next.student_id = "";
          next.student_label = "";
        } else if (value === "student") {
          next.division_id = "";
          next.section_id = "";
        }
      }
      if (key === "division_id") {
        next.section_id = "";
      }
      if (key === "plan_type" && value === "Annual") {
        next.installment_count = "";
        next.interval_months = "";
      }
      return next;
    });
  }, []);

  const updateCustomRow = useCallback((index, key, value) => {
    setCustomRows((rows) =>
      rows.map((row, i) => (i === index ? { ...row, [key]: value } : row)),
    );
  }, []);

  const addCustomRow = useCallback(() => {
    setCustomRows((rows) => [...rows, { amount: "", due_date: "" }]);
  }, []);

  const removeCustomRow = useCallback((index) => {
    setCustomRows((rows) =>
      rows.length > 1 ? rows.filter((_, i) => i !== index) : rows,
    );
  }, []);

  const customTotal = customRows.reduce(
    (sum, row) => sum + (Number(row.amount) || 0),
    0,
  );

  const resetForm = useCallback(() => {
    setStructureForm(EMPTY_FORM);
    setUseCustomSplit(false);
    setCustomRows([{ amount: "", due_date: "" }]);
    setStudentQuery("");
    setStudentResults([]);
    setPreview(EMPTY_PREVIEW);
    setEditingStructure(null);
  }, []);

  const openNewForm = useCallback(() => {
    resetForm();
    setShowStructureForm(true);
  }, [resetForm]);

  const closeForm = useCallback(() => {
    resetForm();
    setShowStructureForm(false);
  }, [resetForm]);

  const startEdit = useCallback((structure) => {
    const scopeValue =
      structure.scope_type === "student" ? "student"
        : structure.scope_type === "section" ? "section"
          : structure.scope_type === "class" ? "class"
            : "school";

    setEditingStructure(structure);
    setStructureForm({
      name: structure.name || "",
      fee_category: structure.fee_category || "Tuition",
      batch_id: structure.batch_id ? String(structure.batch_id) : "",
      scope: scopeValue,
      division_id: structure.division_id ? String(structure.division_id) : "",
      section_id: structure.section_id ? String(structure.section_id) : "",
      student_id: structure.student_id ? String(structure.student_id) : "",
      student_label: structure.student_id ? structure.scope_label : "",
      plan_type: structure.plan_type || "Annual",
      amount: String(structure.amount ?? ""),
      due_date: structure.due_date || "",
      installment_count: "",
      interval_months: "",
      description: structure.description || "",
    });

    const items = Array.isArray(structure.items) ? structure.items : [];
    setUseCustomSplit(items.length > 1);
    setCustomRows(
      items.length
        ? items.map((item) => ({ amount: String(item.amount), due_date: item.due_date }))
        : [{ amount: "", due_date: "" }],
    );
    setShowStructureForm(true);
  }, []);

  // Builds the request body from the form. Custom rows, when on, set the amounts.
  const buildPayload = useCallback(() => {
    const f = structureForm;
    const plan = PLAN_TYPES.find((p) => p.value === f.plan_type);
    const custom = useCustomSplit && f.plan_type !== "Annual";

    const payload = {
      name: f.name.trim(),
      fee_category: f.fee_category,
      plan_type: f.plan_type,
      description: f.description.trim() || null,
      batch_id: f.batch_id ? Number(f.batch_id) : null,
      division_id:
        f.scope === "class" || f.scope === "section" ? Number(f.division_id) || null : null,
      section_id: f.scope === "section" ? Number(f.section_id) || null : null,
      student_id: f.scope === "student" ? Number(f.student_id) || null : null,
      due_date: f.due_date || null,
      amount: custom ? customTotal : f.amount === "" ? null : Number(f.amount),
    };

    if (plan?.hasCount && !custom && f.installment_count) {
      payload.installment_count = Number(f.installment_count);
    }
    if (plan?.hasCount && !custom && f.interval_months) {
      payload.interval_months = Number(f.interval_months);
    }
    if (custom) {
      payload.installments = customRows
        .filter((row) => row.amount !== "" || row.due_date)
        .map((row) => ({ amount: Number(row.amount) || 0, due_date: row.due_date }));
    }
    return payload;
  }, [structureForm, useCustomSplit, customRows, customTotal]);

  // ---------- live schedule preview (same rules as the server) ----------
  useEffect(() => {
    if (!showStructureForm || !fetchWithAuth) return undefined;

    const payload = buildPayload();
    const ready =
      Boolean(payload.due_date) &&
      payload.amount > 0 &&
      (!payload.installments ||
        payload.installments.every((r) => r.due_date && r.amount > 0));

    if (!ready) {
      setPreview(EMPTY_PREVIEW);
      return undefined;
    }

    const requestId = ++previewRequestRef.current;
    setPreview((p) => ({ ...p, loading: true, error: null }));

    const timer = setTimeout(async () => {
      try {
        const res = await fetchWithAuth(`${BASE_URL}/accounts/fee-structures/preview`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const data = await readJson(res);
        if (requestId !== previewRequestRef.current) return;

        if (!res.ok || !data?.success) {
          setPreview({ ...EMPTY_PREVIEW, error: data?.error || "Cannot build schedule" });
          return;
        }
        setPreview({
          loading: false,
          error: null,
          total: data.total,
          schedule: data.schedule || [],
          target_count: data.target_count,
          sample_students: data.sample_students || [],
        });
      } catch (err) {
        if (requestId !== previewRequestRef.current) return;
        setPreview({ ...EMPTY_PREVIEW, error: "Could not reach the server" });
      }
    }, 350);

    return () => clearTimeout(timer);
  }, [showStructureForm, buildPayload, fetchWithAuth]);

  // ---------- student search for a one-student plan ----------
  useEffect(() => {
    if (!showStructureForm || structureForm.scope !== "student" || !fetchWithAuth) {
      return undefined;
    }
    const q = studentQuery.trim();
    if (q.length < 2) {
      setStudentResults([]);
      return undefined;
    }
    const timer = setTimeout(async () => {
      try {
        const params = new URLSearchParams({ q });
        if (structureForm.batch_id) params.set("batch_id", structureForm.batch_id);
        const res = await fetchWithAuth(
          `${BASE_URL}/accounts/fee-targets/students?${params.toString()}`,
        );
        const data = await readJson(res);
        if (res.ok && data?.success) setStudentResults(data.students || []);
      } catch (err) {
        console.error("useFeeStructures (student search):", err);
      }
    }, 300);
    return () => clearTimeout(timer);
  }, [studentQuery, structureForm.scope, structureForm.batch_id, showStructureForm, fetchWithAuth]);

  const pickStudent = useCallback((student) => {
    setStructureForm((f) => ({
      ...f,
      student_id: String(student.id),
      student_label: `${student.name} (${student.student_id})`,
    }));
    setStudentQuery("");
    setStudentResults([]);
  }, []);

  // ---------- server actions ----------
  const validateLocally = (payload) => {
    if (!payload.name) return "Name is required";
    if (!payload.due_date) return "First due date is required";
    if (!(payload.amount > 0)) return "Enter a total amount greater than 0";
    if (payload.installments && payload.installments.some((r) => !r.due_date || !(r.amount > 0))) {
      return "Every installment needs an amount and a due date";
    }
    if (structureForm.scope === "class" && !payload.division_id) return "Choose the class";
    if (structureForm.scope === "section" && !payload.section_id) return "Choose the section";
    if (structureForm.scope === "student" && !payload.student_id) return "Choose the student";
    return null;
  };

  const submitStructure = useCallback(async () => {
    if (!fetchWithAuth) return false;

    const isEdit = Boolean(editingStructure);
    let payload = buildPayload();

    // An applied structure is locked: only its label, category and notes can change.
    if (isEdit && editingStructure.is_applied) {
      payload = {
        name: payload.name,
        fee_category: payload.fee_category,
        description: payload.description,
      };
    } else {
      const problem = validateLocally(payload);
      if (problem) {
        showToast?.(problem, "error");
        return false;
      }
    }

    setSaving(true);
    try {
      const res = await fetchWithAuth(
        isEdit
          ? `${BASE_URL}/accounts/fee-structures/${editingStructure.id}`
          : `${BASE_URL}/accounts/fee-structures`,
        {
          method: isEdit ? "PUT" : "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        },
      );
      const data = await readJson(res);

      if (!res.ok || !data?.success) {
        throw new Error(data?.error || "Failed to save fee structure");
      }

      showToast?.(isEdit ? "Fee structure updated" : "Fee structure created", "success");
      await loadStructures();
      closeForm();
      return true;
    } catch (err) {
      showToast?.(err.message || "Failed to save fee structure", "error");
      return false;
    } finally {
      setSaving(false);
    }
  }, [fetchWithAuth, editingStructure, buildPayload, showToast, loadStructures, closeForm]);

  const toggleStructureActive = useCallback(
    async (structure) => {
      if (!fetchWithAuth) return false;
      setBusyId(structure.id);
      try {
        const res = await fetchWithAuth(`${BASE_URL}/accounts/fee-structures/${structure.id}`, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ is_active: !structure.is_active }),
        });
        const data = await readJson(res);
        if (!res.ok || !data?.success) {
          throw new Error(data?.error || "Failed to update fee structure");
        }
        showToast?.(
          structure.is_active ? "Fee structure deactivated" : "Fee structure activated",
          "success",
        );
        await loadStructures();
        return true;
      } catch (err) {
        showToast?.(err.message || "Failed to update fee structure", "error");
        return false;
      } finally {
        setBusyId(null);
      }
    },
    [fetchWithAuth, showToast, loadStructures],
  );

  const deleteStructure = useCallback(
    async (structureId) => {
      if (!fetchWithAuth) return false;

      setBusyId(structureId);
      try {
        const res = await fetchWithAuth(`${BASE_URL}/accounts/fee-structures/${structureId}`, {
          method: "DELETE",
        });
        const data = await readJson(res);

        if (!res.ok || !data?.success) {
          throw new Error(data?.error || "Failed to delete fee structure");
        }

        showToast?.("Fee structure deleted", "success");
        await loadStructures();
        return true;
      } catch (err) {
        showToast?.(err.message || "Failed to delete fee structure", "error");
        return false;
      } finally {
        setBusyId(null);
      }
    },
    [fetchWithAuth, showToast, loadStructures],
  );

  const applyStructure = useCallback(
    async (structureId) => {
      if (!fetchWithAuth) return false;

      setApplyingId(structureId);
      try {
        const res = await fetchWithAuth(
          `${BASE_URL}/accounts/fee-structures/${structureId}/apply`,
          { method: "POST" },
        );
        const data = await readJson(res);

        if (!res.ok || !data?.success) {
          throw new Error(data?.error || "Failed to apply fee structure");
        }

        const parts = [data.message];
        if (data.skipped_count) parts.push(`${data.skipped_count} already billed`);
        showToast?.(parts.join(" - "), "success");
        await loadStructures();
        return true;
      } catch (err) {
        showToast?.(err.message || "Failed to apply fee structure", "error");
        return false;
      } finally {
        setApplyingId(null);
      }
    },
    [fetchWithAuth, showToast, loadStructures],
  );

  return {
    structures,
    targets,
    batches: targets.batches,
    loading,
    saving,
    applyingId,
    busyId,
    reload: loadStructures,

    showStructureForm,
    editingStructure,
    structureForm,
    updateStructureForm,
    useCustomSplit,
    setUseCustomSplit,
    customRows,
    updateCustomRow,
    addCustomRow,
    removeCustomRow,
    customTotal,
    sectionOptions,
    preview,
    studentQuery,
    setStudentQuery,
    studentResults,
    pickStudent,

    openNewForm,
    closeForm,
    startEdit,
    submitStructure,
    toggleStructureActive,
    deleteStructure,
    applyStructure,
  };
}

export default useFeeStructures;
