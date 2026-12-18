"""Export section, program, teacher, room, master and unplaced PDFs.

Every export first runs the independent checker. If it finds clashes, nothing
is exported and ExportRefused is raised with the violations.
"""

import os

from export.pdf_builder import grid_flowables, safe_name, today, unplaced_pages, write_pdf
from scheduler.checker import check_timetable
from scheduler.loader import LoadedData
from structures.hash_table import HashTable

DEFAULT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "output", "pdfs")


class ExportRefused(Exception):
    """Raised when the timetable has clashes, so exporting it would be misleading."""

    def __init__(self, violations: list[str]) -> None:
        self.violations = violations
        super().__init__("Export refused, the timetable has clashes:\n- " + "\n- ".join(violations))


def _require_clean(data: LoadedData) -> None:
    """Run the checker and refuse if it fails."""
    result = check_timetable(data.sessions, data.rooms, data.enrolment)
    if not result.passed:
        raise ExportRefused(result.violations)


def _teacher_names(data: LoadedData) -> HashTable:
    """teacher_id -> teacher name."""
    names = HashTable()
    for teacher in data.teachers.values():
        names.put(teacher.teacher_id, teacher.name)
    return names


def _group_by(sessions: list, field: str) -> HashTable:
    """HashTable: value of `field` (e.g. section) -> list of sessions."""
    groups = HashTable()
    for session in sessions:
        key = getattr(session, field)
        if not groups.contains(key):
            groups.put(key, [])
        groups.get(key).append(session)
    return groups


def _sorted_sections(data: LoadedData, program: str | None = None) -> list:
    """Sections ordered by program, semester, then section letter."""
    sections = [s for s in data.sections.values() if program is None or s.program == program]
    sections.sort(key=lambda s: (s.program, s.semester, s.section))
    return sections


def _slots_of_shift(data: LoadedData, shift: str) -> list:
    """All slots (single and double) of one shift."""
    return [slot for slot in data.slot_list if slot.shift == shift]


def _section_page(section, by_section: HashTable, data: LoadedData, names: HashTable) -> list:
    """Flowables for one section's page."""
    lines = [f"Program: {section.program}   Section: {section.section_id}   Semester: {section.semester}   "
             f"Shift: {section.shift}"]
    return grid_flowables(lines, by_section.get(section.section_id, []), _slots_of_shift(data, section.shift),
                          "section", names, today())


def export_section(data: LoadedData, section_id: str, out_dir: str = DEFAULT_DIR) -> str:
    """Export one section quickly (only that section is built). Returns the file path."""
    _require_clean(data)
    section = data.sections.get(section_id)
    if section is None:
        raise KeyError(f"Unknown section {section_id}")
    folder = os.path.join(out_dir, safe_name(section.program))
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, safe_name(section_id) + ".pdf")
    mine = [s for s in data.sessions if s.section == section_id]
    write_pdf(path, [_section_page(section, _group_by(mine, "section"), data, _teacher_names(data))])
    return path


def export_program(data: LoadedData, program: str, out_dir: str = DEFAULT_DIR) -> str:
    """One PDF with one page per section of the program, plus each section's own PDF."""
    _require_clean(data)
    names = _teacher_names(data)
    by_section = _group_by(data.sessions, "section")
    folder = os.path.join(out_dir, safe_name(program))
    os.makedirs(folder, exist_ok=True)
    pages = []
    for section in _sorted_sections(data, program):
        page = _section_page(section, by_section, data, names)
        pages.append(page)
        write_pdf(os.path.join(folder, safe_name(section.section_id) + ".pdf"),
                  [_section_page(section, by_section, data, names)])
    path = os.path.join(folder, safe_name(program) + "_all_sections.pdf")
    write_pdf(path, pages)
    return path


def export_teacher(data: LoadedData, teacher_id: str, out_dir: str = DEFAULT_DIR, file_name: str | None = None) -> str:
    """One teacher's weekly grid (morning and evening sessions together)."""
    _require_clean(data)
    names = _teacher_names(data)
    folder = os.path.join(out_dir, "teachers")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, (file_name or safe_name(names.get(teacher_id, teacher_id))) + ".pdf")
    mine = [s for s in data.sessions if s.teacher_id == teacher_id]
    page = grid_flowables([f"Teacher: {names.get(teacher_id, teacher_id)} ({teacher_id})"], mine,
                          data.slot_list, "teacher", names, today())
    write_pdf(path, [page])
    return path


def export_room(data: LoadedData, room: str, out_dir: str = DEFAULT_DIR) -> str:
    """One room's weekly schedule."""
    _require_clean(data)
    folder = os.path.join(out_dir, "rooms")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, safe_name(room) + ".pdf")
    mine = [s for s in data.sessions if s.room == room]
    page = grid_flowables([f"Room: {room}"], mine, data.slot_list, "room", _teacher_names(data), today())
    write_pdf(path, [page])
    return path


def export_master(data: LoadedData, out_dir: str = DEFAULT_DIR) -> str:
    """All programs and sections in one PDF."""
    _require_clean(data)
    names = _teacher_names(data)
    by_section = _group_by(data.sessions, "section")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "master_timetable.pdf")
    write_pdf(path, [_section_page(s, by_section, data, names) for s in _sorted_sections(data)])
    return path


def export_unplaced(report_rows: list, out_dir: str = DEFAULT_DIR) -> str | None:
    """The unplaced report. Returns None (and writes nothing) if everything was placed."""
    if len(report_rows) == 0:
        return None
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "unplaced_report.pdf")
    write_pdf(path, unplaced_pages(report_rows))
    return path


def export_all(data: LoadedData, report_rows: list, out_dir: str = DEFAULT_DIR, progress=None) -> list[str]:
    """Export everything. `progress(done, total, label)` is called after each step (for a progress bar).

    Returns the paths of every file written by the calls below (section PDFs are
    written inside export_program).
    """
    _require_clean(data)
    programs = []
    for section in _sorted_sections(data):
        if section.program not in programs:
            programs.append(section.program)
    teachers = list(data.teachers.values())
    rooms = [r for r in data.rooms.values() if any(s.room == r.room for s in data.sessions)]
    total = len(programs) + len(teachers) + len(rooms) + 2
    done = 0
    paths = []

    def step(label: str) -> None:
        nonlocal done
        done += 1
        if progress is not None:
            progress(done, total, label)

    for program in programs:
        paths.append(export_program(data, program, out_dir))
        step("program " + program)
    used_names = HashTable()
    for teacher in teachers:
        name = safe_name(teacher.name)
        if used_names.contains(name):  # two teachers with the same name: keep both files
            name = name + "_" + safe_name(teacher.teacher_id)
        used_names.put(name, True)
        paths.append(export_teacher(data, teacher.teacher_id, out_dir, name))
        step("teacher " + teacher.name)
    for room in rooms:
        paths.append(export_room(data, room.room, out_dir))
        step("room " + room.room)
    paths.append(export_master(data, out_dir))
    step("master")
    unplaced = export_unplaced(report_rows, out_dir)
    if unplaced is not None:
        paths.append(unplaced)
    step("unplaced report")
    return paths
