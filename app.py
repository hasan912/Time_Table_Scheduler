"""Smart Timetable Scheduler: Streamlit app. Run with:  streamlit run app.py"""

import os
import shutil
import time

import pandas as pd
import streamlit as st

from benchmark.fake_data import generate
from benchmark.scalability import SIZES, run_benchmark, save_results
from export.export_all import (DEFAULT_DIR, ExportRefused, export_all, export_program,
                               export_section)
from export.pdf_builder import days_in_use, time_rows
from export.zip_output import zip_folder
from scheduler.checker import check_timetable
from scheduler.workload import teacher_workload
from scheduler.exam_scheduler import build_exam_schedule, default_exam_slots
from scheduler.loader import LoadedData, ValidationError, load_data, load_folder
from scheduler.pipeline import run_pipeline

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE_DIR = os.path.join(HERE, "data")
ZIP_PATH = os.path.join(HERE, "output", "timetables.zip")
PAGES = ["Data", "Generate", "View", "Check", "Exam", "Export", "Scalability"]

st.set_page_config(page_title="Smart Timetable Scheduler", page_icon=":material/calendar_month:", layout="wide")

# Everything that must survive reruns lives in session_state.
st.session_state.setdefault("data", None)  # LoadedData
st.session_state.setdefault("result", None)  # PipelineResult
st.session_state.setdefault("check", None)  # CheckResult
st.session_state.setdefault("exam", None)  # ExamResult
st.session_state.setdefault("bench", None)  # benchmark rows
st.session_state.setdefault("errors", [])  # validation errors from the last load
st.session_state.setdefault("export_message", None)


def need(item: str, page: str) -> bool:
    """Show a hint and return True when something required is missing."""
    if st.session_state[item] is None:
        st.info(f"Nothing here yet. Go to the {page} page first.")
        return True
    return False


def set_data(data: LoadedData) -> None:
    """Store freshly loaded data and forget every result built from older data."""
    st.session_state.data = data
    st.session_state.result = None
    st.session_state.check = None
    st.session_state.exam = None
    st.session_state.errors = []


def teacher_names(data: LoadedData) -> dict:
    """teacher_id -> name, for display only (plain dict is fine in the UI layer)."""
    return {t.teacher_id: t.name for t in data.teachers.values()}


def grid_table(sessions: list, slots: list, mode: str, names: dict) -> pd.DataFrame:
    """Weekly grid as a table: one row per time range, one column per day."""
    rows = time_rows(slots)
    labels = ["Break" if brk else f"{b}-{e}" for b, e, brk in rows]
    days = days_in_use(slots)  # off days (no slots) get no column
    table = pd.DataFrame("", index=labels, columns=days)
    for session in sessions:
        slot = session.slot
        if slot is None or slot.day not in days:
            continue
        teacher = names.get(session.teacher_id, session.teacher_id)
        if mode == "Section":
            text = f"{session.course_name} | {teacher} | {session.room}"
        elif mode == "Teacher":
            text = f"{session.course_name} | {session.section} | {session.room}"
        else:
            text = f"{session.course_name} | {session.section} | {teacher}"
        covered = [n for n, (b, e, brk) in enumerate(rows) if slot.start < e and b < slot.end]
        for position, n in enumerate(covered):
            table.iloc[n, days.index(slot.day)] = text if position == 0 else "(continued)"
    return table


def report_table(rows: list) -> pd.DataFrame:
    """Unplaced report rows as a table."""
    return pd.DataFrame([{"Session": r.session_id, "Course": r.course, "Section": r.section,
                          "Teacher": r.teacher_id, "Reason": r.reason, "Suggestion": r.suggestion}
                         for r in rows])


def clear_output_folder() -> None:
    """Remove old PDFs from output/pdfs so the ZIP never contains a stale timetable."""
    if not os.path.isdir(DEFAULT_DIR):
        return
    for name in os.listdir(DEFAULT_DIR):
        path = os.path.join(DEFAULT_DIR, name)
        if name == ".gitkeep":
            continue
        if os.path.isdir(path):
            shutil.rmtree(path)
        else:
            os.remove(path)


def read_bytes(path: str) -> bytes:
    """Read a whole file (for download buttons)."""
    with open(path, "rb") as handle:
        return handle.read()


# ------------------------------------------------------------------ pages

def show_workload(data) -> None:
    """Table of how much each teacher teaches (heaviest first), so overload is easy to spot."""
    loads = teacher_workload(data.sessions, data.teachers)
    if not loads:
        return
    with st.expander(f"Teacher workload ({len(loads)} teachers, heaviest: {loads[0].name} "
                     f"with {loads[0].hours:g} h/week)"):
        st.dataframe(pd.DataFrame([{"Teacher": t.name, "Sessions": t.sessions, "Hours/week": t.hours,
                                    "Courses": t.courses, "Sections": t.sections,
                                    "Busiest day": t.busiest_day, "Hours that day": t.busiest_day_hours}
                                   for t in loads]), hide_index=True)


def page_data() -> None:
    """Load the sample CSVs, upload your own, or generate fake data."""
    st.header("Data")
    source = st.segmented_control("Source", ["Sample files", "Upload CSVs", "Fake data"],
                                  default="Sample files", key="source")
    if source == "Sample files":
        if st.button("Load sample data", type="primary"):
            try:
                set_data(load_folder(SAMPLE_DIR))
            except ValidationError as problem:
                st.session_state.errors = problem.errors
    elif source == "Upload CSVs":
        names = ["programs", "courses", "teachers", "rooms", "slots"]
        files = {n: st.file_uploader(f"{n}.csv", type="csv", key="up_" + n) for n in names}
        files["enrolment"] = st.file_uploader("enrolment.csv (optional)", type="csv", key="up_enrolment")
        if st.button("Load uploaded files", type="primary"):
            if any(files[n] is None for n in names):
                st.session_state.errors = ["Please upload all five required files."]
            else:
                try:
                    set_data(load_data(files["programs"], files["courses"], files["teachers"],
                                       files["rooms"], files["slots"], files["enrolment"]))
                except ValidationError as problem:
                    st.session_state.errors = problem.errors
    else:
        classes = st.number_input("Number of classes", min_value=20, max_value=1000, value=400, step=50)
        if st.button("Generate fake data", type="primary"):
            set_data(generate(int(classes)))

    if st.session_state.errors:
        st.error(f"{len(st.session_state.errors)} problem(s) found. Fix them and load again.", icon=":material/error:")
        for message in st.session_state.errors:
            st.write("- " + message)
    data = st.session_state.data
    if data is not None:
        st.success("Data loaded and valid.", icon=":material/check_circle:")
        cols = st.columns(5)
        cols[0].metric("Sessions", len(data.sessions))
        cols[1].metric("Sections", len(data.sections))
        cols[2].metric("Teachers", len(data.teachers))
        cols[3].metric("Rooms", len(data.rooms))
        cols[4].metric("Slots", len(data.slot_list))
        show_workload(data)
        st.dataframe(pd.DataFrame([{"id": s.session_id, "course": s.course_id, "name": s.course_name,
                                    "section": s.section, "teacher": s.teacher_id, "type": s.kind,
                                    "students": s.students, "shift": s.shift} for s in data.sessions]),
                     hide_index=True)


def page_generate() -> None:
    """Build the timetable and show a summary."""
    st.header("Generate")
    if need("data", "Data"):
        return
    data = st.session_state.data
    use_off = st.checkbox("Give each program/semester/shift random off days (up to 2 per week)", value=True)
    seed = st.number_input("Random seed (same seed = same off days)", min_value=0, value=42, step=1)
    if st.button("Build timetable", type="primary"):
        with st.spinner("Building conflict graph, colouring, repairing, allocating rooms, checking..."):
            result = run_pipeline(data, off_days_seed=int(seed) if use_off else None)
        st.session_state.result = result
        st.session_state.check = result.check
        st.session_state.exam = None
    result = st.session_state.result
    if result is None:
        st.info("Press Build timetable.")
        return
    cols = st.columns(5)
    cols[0].metric("Sessions", len(data.sessions))
    cols[1].metric("Slots used", result.slots_used)
    cols[2].metric("Placed", result.placed)
    cols[3].metric("Unplaced", len(result.unplaced))
    cols[4].metric("Time taken", f"{result.total_time:.2f} s")
    st.caption(f"Conflict graph: {result.edges} edges. Greedy colouring got stuck on "
               f"{result.stuck_after_greedy} session(s); backtracking repaired {result.repaired}.")
    show_workload(data)  # after scheduling this also shows each teacher's busiest day
    soft = result.soft or {}
    st.caption(f"Soft preferences broken (not clashes): same course twice on one day = "
               f"{soft.get('same_course_same_day', 0)}, Friday prayer time = {soft.get('prayer_time', 0)}, "
               f"gaps between a section's classes = {soft.get('gaps', 0)}.")
    off_rows = {}
    for s in data.sessions:
        off_rows[(s.program, s.semester, s.shift)] = ", ".join(s.off_days) or "-"
    if any(v != "-" for v in off_rows.values()):
        with st.expander("Off days chosen for each program / semester / shift"):
            st.dataframe(pd.DataFrame([{"Program": k[0], "Semester": k[1], "Shift": k[2], "Off days": v}
                                       for k, v in sorted(off_rows.items())]), hide_index=True)
    if result.unplaced:
        st.warning(f"{len(result.unplaced)} session(s) could not be placed.", icon=":material/warning:")
        st.dataframe(report_table(result.report), hide_index=True)


def page_view() -> None:
    """Show weekly grids by section, teacher or room."""
    st.header("View")
    if need("data", "Data") or need("result", "Generate"):
        return
    data = st.session_state.data
    names = teacher_names(data)
    mode = st.segmented_control("View by", ["Section", "Teacher", "Room"], default="Section", key="view_mode")
    if mode == "Teacher":
        options = {t.teacher_id: f"{t.name} ({t.teacher_id})" for t in data.teachers.values()}
        choice = st.selectbox("Teacher", list(options), format_func=lambda k: options[k])
        sessions = [s for s in data.sessions if s.teacher_id == choice]
        slots = data.slot_list
    elif mode == "Room":
        choice = st.selectbox("Room", sorted(data.rooms.keys()))
        sessions = [s for s in data.sessions if s.room == choice]
        slots = data.slot_list
    else:
        programs = sorted({s.program for s in data.sections.values()})
        program = st.selectbox("Program", programs)
        sections = sorted([s for s in data.sections.values() if s.program == program],
                          key=lambda s: (s.semester, s.section))
        choice = st.selectbox("Section", [s.section_id for s in sections])
        section = data.sections.get(choice)
        sessions = [s for s in data.sessions if s.section == choice]
        slots = [s for s in data.slot_list if s.shift == section.shift]
        st.caption(f"Semester {section.semester}, {section.shift} shift, {section.students} students")
    st.dataframe(grid_table(sessions, slots, mode or "Section", names), height="content")


def page_check() -> None:
    """Run the independent checker and show clashes and the unplaced report."""
    st.header("Check")
    if need("data", "Data") or need("result", "Generate"):
        return
    data = st.session_state.data
    if st.button("Run checker", type="primary"):
        st.session_state.check = check_timetable(data.sessions, data.rooms, data.enrolment)
    check = st.session_state.check
    if check.passed:
        st.success("0 clashes", icon=":material/check_circle:")
    else:
        st.error(f"{len(check.violations)} violation(s)", icon=":material/error:")
        for violation in check.violations:
            st.write("- " + violation)
    result = st.session_state.result
    st.subheader("Unplaced sessions")
    if result.unplaced:
        st.dataframe(report_table(result.report), hide_index=True)
    else:
        st.write("None. Every session has a slot and a room.")


def page_exam() -> None:
    """Build the exam schedule."""
    st.header("Exam")
    if need("data", "Data"):
        return
    data = st.session_state.data
    days = st.number_input("Exam days", min_value=1, max_value=30, value=10)
    start = st.date_input("First exam day", value=pd.Timestamp("2026-01-05").date())
    if st.button("Build exam schedule", type="primary"):
        slots = default_exam_slots(int(days), start.isoformat())
        st.session_state.exam = build_exam_schedule(data, slots=slots)
    exam = st.session_state.exam
    if exam is None:
        st.info("Press Build exam schedule.")
        return
    if exam.check.passed:
        st.success("No student or section has two papers at once.", icon=":material/check_circle:")
    else:
        st.error("Exam clashes found:")
        for violation in exam.check.violations:
            st.write("- " + violation)
    if exam.busy_days:
        st.warning("Soft rule (max 2 papers per day) broken for: " + "; ".join(exam.busy_days))
    else:
        st.caption("Soft rule kept: no section has more than 2 papers on one day.")
    lines = []
    for paper in exam.papers:
        if paper.slot is None:
            continue
        for hall, seats in paper.halls:
            lines.append({"Date": paper.slot.day, "Time": f"{paper.slot.start}-{paper.slot.end}",
                          "Course": paper.course_id, "Paper": paper.name, "Hall": hall, "Seats": seats})
    lines.sort(key=lambda r: (r["Date"], r["Time"], r["Hall"]))
    st.dataframe(pd.DataFrame(lines), hide_index=True)
    if exam.unplaced:
        st.warning(f"{len(exam.unplaced)} paper(s) could not be placed.", icon=":material/warning:")
        st.dataframe(pd.DataFrame([{"Course": u.session.course_id, "Reason": u.reason} for u in exam.unplaced]),
                     hide_index=True)


def page_export() -> None:
    """Export PDFs and download them."""
    st.header("Export")
    if need("data", "Data") or need("result", "Generate"):
        return
    data = st.session_state.data
    result = st.session_state.result
    check = check_timetable(data.sessions, data.rooms, data.enrolment)
    if not check.passed:
        st.error("The timetable has clashes, so PDF export is blocked.", icon=":material/block:")
        for violation in check.violations:
            st.write("- " + violation)
        return

    st.subheader("One section")
    section_id = st.selectbox("Section", sorted(data.sections.keys()), key="exp_section")
    if st.button("Export section PDF"):
        path = export_section(data, section_id, DEFAULT_DIR)
        st.download_button("Download " + os.path.basename(path), read_bytes(path), os.path.basename(path),
                           mime="application/pdf", key="dl_section")

    st.subheader("One program")
    program = st.selectbox("Program", sorted({s.program for s in data.sections.values()}), key="exp_program")
    if st.button("Export program PDF"):
        path = export_program(data, program, DEFAULT_DIR)
        st.download_button("Download " + os.path.basename(path), read_bytes(path), os.path.basename(path),
                           mime="application/pdf", key="dl_program")

    st.subheader("Everything")
    if st.button("Export all PDFs", type="primary"):
        bar = st.progress(0.0, text="Starting...")
        clear_output_folder()  # remove PDFs from older runs

        def show(done: int, total: int, label: str) -> None:
            bar.progress(done / total, text=f"{label} ({done}/{total})")

        try:
            export_all(data, result.report, DEFAULT_DIR, progress=show)
            os.makedirs(os.path.dirname(ZIP_PATH), exist_ok=True)
            zip_folder(DEFAULT_DIR, ZIP_PATH)
            st.session_state.export_message = "All PDFs exported to output/pdfs and zipped."
        except ExportRefused as refused:
            st.session_state.export_message = None
            st.error("Export refused:\n" + "\n".join(refused.violations))
    if st.session_state.export_message and os.path.exists(ZIP_PATH):
        st.success(st.session_state.export_message, icon=":material/check_circle:")
        st.download_button("Download all (ZIP)", read_bytes(ZIP_PATH), "timetables.zip",
                           mime="application/zip", key="dl_zip")


def page_scalability() -> None:
    """Run the benchmark and show the chart."""
    st.header("Scalability")
    sizes = st.multiselect("Sizes (number of classes)", SIZES, default=SIZES)
    if st.button("Run benchmark", type="primary") and sizes:
        with st.spinner("Running the full pipeline for each size..."):
            rows = run_benchmark(sorted(sizes))
            st.session_state.bench = (rows, save_results(rows))
    if st.session_state.bench is None:
        st.info("Press Run benchmark. 800 classes takes a few seconds.")
        return
    rows, (_, png_path) = st.session_state.bench
    st.dataframe(pd.DataFrame(rows), hide_index=True)
    st.image(png_path, caption="Classes versus time")


PAGE_FUNCTIONS = {"Data": page_data, "Generate": page_generate, "View": page_view, "Check": page_check,
                  "Exam": page_exam, "Export": page_export, "Scalability": page_scalability}

st.sidebar.title("Smart Timetable Scheduler")
page = st.sidebar.radio("Page", PAGES, key="page")
PAGE_FUNCTIONS[page]()
