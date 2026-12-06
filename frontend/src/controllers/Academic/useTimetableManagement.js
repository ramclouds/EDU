import { useState, useMemo, useEffect, useRef, useCallback } from "react";
import { BASE_URL } from "../../config/appConfig";

export function useTimeTableManagement({ showToast, fetchWithAuth, activeSection, }) {
    const [lectureModalOpen, setLectureModalOpen] = useState(false);
    const [lectures, setLectures] = useState([]);
    const [loadingTimeTable, setLoading] = useState(false);
    const [filters, setFilters] = useState({
        academic_class_id: "",
        subject_id: "",
        teacher_id: "",
    });

    const [lectureForm, setLectureForm] = useState({
        id: null,

        batch_id: "",
        academic_class_id: "",
        division_id: "",
        section_id: "",
        period_no: "",

        day: "",

        start_time: "",
        end_time: "",

        subject_id: "",
        subject_name: "",

        teacher_id: "",
        teacher_name: "",

        room_id: "",
        room_name: "",

        lecture_type: "Theory",

        remarks: "",
    });

    const [teachers, setTeachers] = useState([]);
    const [subjects, setSubjects] = useState([]);
    const [classes, setClasses] = useState([]);
    const [divisions, setDivisions] = useState([]);
    const [sections, setSections] = useState([]);
    const [rooms, setRooms] = useState([]);

    // MODAL
    // Period times are defined per school (Periods manager). Breaks cannot hold a lecture,
    // so the lecture form only offers teaching periods.
    const [periodDefs, setPeriodDefs] = useState([]);
    const [periodsLoading, setPeriodsLoading] = useState(false);
    const periods = useMemo(
        () =>
            periodDefs
                .filter((p) => !p.is_break)
                .map((p) => ({ no: p.period_no, start: p.start, end: p.end, label: p.label })),
        [periodDefs],
    );

    const openLectureModal = (lecture = null) => {
        if (lecture) {
            setLectureForm({
                id: lecture.id,
                academic_class_id:
                    lecture.academic_class_id || "",
                division_id:
                    lecture.division_id || "",
                section_id:
                    lecture.section_id || "",
                period_no:
                    lecture.period_no || "",
                day:
                    lecture.day || "",
                start_time:
                    lecture.start_time || "",
                end_time:
                    lecture.end_time || "",

                subject_id:
                    lecture.subject_id || "",
                subject_name:
                    lecture.subject_name || "",

                teacher_id:
                    lecture.teacher_id || "",
                teacher_name:
                    lecture.teacher_name || "",

                room_no:
                    lecture.room_no || "",

                lecture_type:
                    lecture.lecture_type || "Theory",

                remarks:
                    lecture.remarks || "",
            });
        } else {
            resetLectureForm();
        }

        setLectureModalOpen(true);
    };

    const closeLectureModal = () => {
        resetLectureForm();
        setLectureModalOpen(false);
    };

    const resetLectureForm = () => {
        setLectureForm({
            id: null,

            batch_id: "",
            academic_class_id: "",
            division_id: "",
            section_id: "",
            period_no: "",

            day: "",

            start_time: "",
            end_time: "",

            subject_id: "",
            subject_name: "",

            teacher_id: "",
            teacher_name: "",

            room_id: "",
            lecture_type: "Theory",
            remarks: "",
        });
    };

    const updateFilter = (
        field,
        value
    ) => {
        setFilters((prev) => ({
            ...prev,
            [field]: value,
        }));
    };

    // FORM CHANGE
    const updateLectureForm = (field, value) => {
        setLectureForm((prev) => ({
            ...prev,
            [field]: value,
        }));
    };

    // VALIDATION
    const validateLecture = () => {
        if (!lectureForm.day) {
            showToast?.("Select Day", "error");
            return false;
        }

        if (!lectureForm.start_time) {
            showToast?.("Select Start Time", "error");
            return false;
        }

        if (!lectureForm.end_time) {
            showToast?.("Select End Time", "error");
            return false;
        }

        if (
            lectureForm.start_time >=
            lectureForm.end_time
        ) {
            showToast?.(
                "End time must be greater than start time",
                "error"
            );

            return false;
        }

        if (!lectureForm.teacher_id) {
            showToast?.(
                "Select Teacher",
                "error"
            );
            return false;
        }

        if (!lectureForm.subject_id) {
            showToast?.(
                "Select Subject",
                "error"
            );
            return false;
        }

        return true;
    };

    // CONFLICT CHECK
    const hasTeacherConflict = () => {
        return lectures.some((lecture) => {
            if (
                lecture.teacher_id !==
                lectureForm.teacher_id
            )
                return false;

            if (
                lecture.day !== lectureForm.day
            )
                return false;

            if (
                lecture.id === lectureForm.id
            )
                return false;

            return (
                lectureForm.start_time <
                lecture.end_time &&
                lectureForm.end_time >
                lecture.start_time
            );
        });
    };

    const hasRoomConflict = () => {
        return lectures.some((lecture) => {
            if (
                lecture.room_no !==
                lectureForm.room_no
            )
                return false;

            if (
                lecture.day !== lectureForm.day
            )
                return false;

            if (
                lecture.id === lectureForm.id
            )
                return false;

            return (
                lectureForm.start_time <
                lecture.end_time &&
                lectureForm.end_time >
                lecture.start_time
            );
        });
    };

    // SAVE
    const saveLecture = async () => {

        if (!validateLecture()) {
            return;
        }

        if (hasTeacherConflict()) {

            showToast?.(
                "Teacher already assigned during this time",
                "error"
            );

            return;
        }

        if (hasRoomConflict()) {

            showToast?.(
                "Room already occupied",
                "error"
            );

            return;
        }

        try {

            const method =
                lectureForm.id
                    ? "PUT"
                    : "POST";

            const url =
                lectureForm.id
                    ? `${BASE_URL}/admin/timetable/${lectureForm.id}`
                    : `${BASE_URL}/admin/timetable`;

            const response =
                await fetchWithAuth(
                    url,
                    {
                        method,
                        headers: {
                            "Content-Type":
                                "application/json",
                        },
                        body: JSON.stringify(
                            lectureForm
                        ),
                    }
                );

            const result =
                await response.json();

            if (!response.ok) {

                showToast?.(
                    result.error ||
                    "Failed to save timetable",
                    "error"
                );

                return;
            }

            showToast?.(
                lectureForm.id
                    ? "Lecture Updated"
                    : "Lecture Scheduled",
                "success"
            );

            await loadTimetable(
                lectureForm.academic_class_id
            );
            closeLectureModal();

        } catch (error) {

            console.error(error);

            showToast?.(
                "Failed to save lecture",
                "error"
            );
        }
    };

    // DELETE
    const deleteLecture = async (
        lectureId
    ) => {

        try {

            const response =
                await fetchWithAuth(
                    `${BASE_URL}/admin/timetable/${lectureId}`,
                    {
                        method: "DELETE",
                    }
                );

            const result =
                await response.json();

            if (!response.ok) {

                showToast?.(
                    result.error,
                    "error"
                );

                return;
            }

            setLectures((prev) =>
                prev.filter(
                    (item) =>
                        item.id !== lectureId
                )
            );

            showToast?.(
                "Lecture Deleted",
                "success"
            );

        } catch (error) {

            console.error(error);

            showToast?.(
                "Delete failed",
                "error"
            );
        }
    };

    // FILTERED DATA
    const filteredLectures = useMemo(() => {
        return lectures.filter((lecture) => {
            if (
                filters.academic_class_id &&
                String(
                    lecture.academic_class_id
                ) !==
                String(
                    filters.academic_class_id
                )
            ) {
                return false;
            }

            if (
                filters.subject_id &&
                String(
                    lecture.subject_id
                ) !==
                String(
                    filters.subject_id
                )
            ) {
                return false;
            }

            if (
                filters.teacher_id &&
                String(
                    lecture.teacher_id
                ) !==
                String(
                    filters.teacher_id
                )
            ) {
                return false;
            }

            return true;
        });
    }, [lectures, filters]);

    // STATS
    const stats = useMemo(() => {
        return {
            totalLectures:
                lectures.length,

            totalSubjects:
                new Set(
                    lectures.map(
                        (x) => x.subject_id
                    )
                ).size,

            totalTeachers:
                new Set(
                    lectures.map(
                        (x) => x.teacher_id
                    )
                ).size,

            totalRooms:
                new Set(
                    lectures.map(
                        (x) => x.room_no
                    )
                ).size,

            weeklyLoad:
                lectures.length,
        };
    }, [lectures]);

    // TIMETABLE GRID
    const days = [
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
    ];

    const timeSlots = useMemo(() => {
        return [...new Set(

            lectures
                .sort((a, b) =>
                    a.period_no - b.period_no
                )
                .map(x =>
                    `${x.start_time}-${x.end_time}`
                )
        )];

    }, [lectures]);

    const getLecturesForSlot = (
        day,
        slot
    ) => {
        return filteredLectures.filter(
            (lecture) =>
                lecture.day === day &&
                `${lecture.start_time}-${lecture.end_time}` ===
                slot
        );
    };

    const exportTimetablePDF = async () => {
        if (!filters.academic_class_id) {
            showToast(
                "Select class",
                "error"
            );
            return;
        }
        window.open(
            `${BASE_URL}/admin/timetable/pdf?academic_class_id=${filters.academic_class_id}`,
            "_blank"
        );
    };

    const loadTimetable = useCallback(async (academicClassId = "") => {
        try {
            setLoading(true);

            const response = await fetchWithAuth(
                academicClassId
                    ? `${BASE_URL}/admin/timetable?academic_class_id=${academicClassId}`
                    : `${BASE_URL}/admin/timetable`
            );

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.error || "Failed to load timetable");
            }

            setLectures(Array.isArray(data) ? data : []);

        } catch (error) {
            console.error(error);
            showToast?.(error.message, "error");
        } finally {
            setLoading(false);
        }
    }, [fetchWithAuth, showToast]);

    const loadTimetableOptions = useCallback(async () => {
        try {
            const [optionsResponse, periodsResponse] = await Promise.all([
                fetchWithAuth(`${BASE_URL}/admin/timetable/options`),
                fetchWithAuth(`${BASE_URL}/admin/timetable/periods`),
            ]);

            const data = await optionsResponse.json().catch(() => ({}));
            if (!optionsResponse.ok) {
                throw new Error(data.error || "Failed to load options");
            }

            setTeachers(data.teachers || []);
            setSubjects(data.subjects || []);
            setClasses(data.classes || []);
            setDivisions(data.divisions || []);
            setSections(data.sections || []);
            setRooms(data.rooms || []);

            const periodData = await periodsResponse.json().catch(() => ({}));
            if (periodsResponse.ok) {
                setPeriodDefs(periodData.periods || []);
            }
        } catch (error) {
            console.error(error);
            showToast?.("Failed to load timetable options", "error");
        }
    }, [fetchWithAuth, showToast]);

    // Save the whole period list. Returns { ok, errors } so the editor can show every problem.
    const savePeriods = useCallback(
        async (rows) => {
            setPeriodsLoading(true);
            try {
                const response = await fetchWithAuth(`${BASE_URL}/admin/timetable/periods`, {
                    method: "PUT",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ periods: rows }),
                });
                const data = await response.json().catch(() => ({}));
                if (!response.ok) {
                    return { ok: false, errors: data.errors || [data.error || "Could not save the periods"] };
                }
                setPeriodDefs(data.periods || []);
                showToast?.("Periods saved", "success");
                // Lecture times follow their period, so reload the grid.
                await loadTimetable(filters.academic_class_id);
                return { ok: true };
            } catch (error) {
                console.error(error);
                return { ok: false, errors: ["Could not reach the server"] };
            } finally {
                setPeriodsLoading(false);
            }
        },
        // eslint-disable-next-line react-hooks/exhaustive-deps
        [fetchWithAuth, showToast, filters.academic_class_id, loadTimetable],
    );

    // Reload the options, periods and lectures each time the section opens, so records created
    // in other sections appear without a page reload. The latest loaders are read through a ref,
    // so the effect runs only when the section changes. Depending on the loaders directly would
    // re-run it on every render, because the page recreates them each time.
    const latestLoaders = useRef({});
    latestLoaders.current = {
        loadTimetableOptions,
        loadTimetable,
        classId: filters.academic_class_id,
    };

    useEffect(() => {
        if (activeSection !== "timetable") return;
        const { loadTimetableOptions: loadOptionsNow, loadTimetable: loadLecturesNow, classId } = latestLoaders.current;
        loadOptionsNow();
        loadLecturesNow(classId);
    }, [activeSection]);

    // REFRESH
    const refreshTimetable = async () => {

        await Promise.all([loadTimetable(filters.academic_class_id), loadTimetableOptions()]);

        showToast?.(
            "Timetable Refreshed",
            "success"
        );
    };

    return {
        loadingTimeTable,
        lectureModalOpen,
        loadTimetable,
        lectureForm,
        updateLectureForm,
        periods,
        periodDefs,
        periodsLoading,
        savePeriods,
        loadTimetableOptions,
        classes,
        divisions,
        sections,
        subjects,
        teachers,
        rooms,
        filters,
        updateFilter,
        setFilters,
        lectures,
        filteredLectures,
        stats,
        days,
        timeSlots,
        getLecturesForSlot,
        openLectureModal,
        closeLectureModal,
        saveLecture,
        deleteLecture,
        refreshTimetable,
        exportTimetablePDF,
    };
}