"""Read the CSV files, validate them, and build Session objects.

All validation errors are collected into one list and raised together as a
single ValidationError, so the user can fix everything in one go.
"""

import math
import os
from dataclasses import dataclass

import pandas as pd  # pandas is only used to read CSV files

from models.room import Room
from models.session import Section, Session
from models.slot import Slot, has_double_slots, slot_kinds
from models.teacher import Teacher
from structures.hash_table import HashTable

SHIFTS = ["morning", "evening"]
KINDS = ["lecture", "lab"]

# Columns each file must have.
COLUMNS = {
    "programs.csv": ["program", "section", "semester", "students", "shift"],
    "courses.csv": ["course_id", "name", "program", "semester", "section",
                    "teacher_id", "sessions_per_week", "hours", "type"],
    "teachers.csv": ["teacher_id", "name"],
    "rooms.csv": ["room", "type", "capacity"],
    "slots.csv": ["slot_id", "day", "shift", "start", "end", "block_id"],
    "enrolment.csv": ["student_id", "course_id", "section"],
}


class ValidationError(Exception):
    """Raised when the input data has problems. `errors` lists every problem found."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("Data validation failed:\n- " + "\n- ".join(errors))


@dataclass
class LoadedData:
    """Everything the scheduler needs, after loading and validation."""

    sessions: list[Session]
    teachers: HashTable  # teacher_id -> Teacher
    rooms: HashTable  # room name -> Room
    sections: HashTable  # section_id -> Section
    slots: HashTable  # slot_key -> Slot
    slot_list: list[Slot]  # all slots in file order (colour index = position within shift/kind)
    enrolment: list[tuple]  # (student_id, course_id, section_id)

    def slots_for(self, shift: str, kind: str) -> list[Slot]:
        """Ordered slots usable by a session: lectures use single slots, labs use double slots."""
        has_doubles = has_double_slots(self.slot_list)
        result = []
        for slot in self.slot_list:
            if slot.shift == shift and kind in slot_kinds(slot, has_doubles):
                result.append(slot)
        return result


# ---------- small helpers ----------

def _to_int(text: str):
    """Convert text to int, or return None if it is not a whole number."""
    try:
        return int(text)
    except ValueError:
        return None


def _to_float(text: str):
    """Convert text to float, or return None if it is not a number."""
    try:
        return float(text)
    except ValueError:
        return None


def _read_csv(source, name: str, errors: list[str]):
    """Read one CSV (path or file-like object) into a list of row dicts.

    Returns None (and records an error) if the file is unreadable or has missing columns.
    """
    try:
        table = pd.read_csv(source, dtype=str, keep_default_na=False)
    except Exception as problem:
        errors.append(f"{name}: cannot read file ({problem})")
        return None
    # Strip whitespace from column names and every value.
    table.columns = [str(c).strip() for c in table.columns]
    for column in table.columns:
        table[column] = table[column].str.strip()
    missing = [c for c in COLUMNS[name] if c not in table.columns]
    if missing:
        errors.append(f"{name}: missing column(s) {', '.join(missing)}")
        return None
    return table.to_dict("records")


def _count(table: HashTable, key) -> None:
    """Add 1 to the counter stored under key."""
    table.put(key, table.get(key, 0) + 1)


# ---------- one function per file ----------

def _load_teachers(rows, errors) -> HashTable:
    """Build teacher_id -> Teacher."""
    teachers = HashTable()
    for i, row in enumerate(rows):
        where = f"teachers.csv row {i + 2}"
        if row["teacher_id"] == "":
            errors.append(f"{where}: empty teacher_id")
        elif teachers.contains(row["teacher_id"]):
            errors.append(f"{where}: duplicate teacher_id {row['teacher_id']}")
        else:
            teachers.put(row["teacher_id"], Teacher(row["teacher_id"], row["name"]))
    return teachers


def _load_rooms(rows, errors) -> HashTable:
    """Build room name -> Room."""
    rooms = HashTable()
    for i, row in enumerate(rows):
        where = f"rooms.csv row {i + 2}"
        capacity = _to_int(row["capacity"])
        if row["room"] == "":
            errors.append(f"{where}: empty room name")
        elif row["type"] not in KINDS:
            errors.append(f"{where}: room type must be lecture or lab, got '{row['type']}'")
        elif capacity is None or capacity <= 0:
            errors.append(f"{where}: capacity must be a whole number > 0, got '{row['capacity']}'")
        elif rooms.contains(row["room"]):
            errors.append(f"{where}: duplicate room {row['room']}")
        else:
            rooms.put(row["room"], Room(row["room"], row["type"], capacity))
    return rooms


def _load_sections(rows, errors) -> HashTable:
    """Build section_id -> Section. Section id is {program}-{semester}{section}."""
    sections = HashTable()
    for i, row in enumerate(rows):
        where = f"programs.csv row {i + 2}"
        semester = _to_int(row["semester"])
        students = _to_int(row["students"])
        if row["program"] == "" or row["section"] == "":
            errors.append(f"{where}: program and section must not be empty")
        elif semester is None or not 1 <= semester <= 8:
            errors.append(f"{where}: semester must be 1 to 8, got '{row['semester']}'")
        elif students is None or students <= 0:
            errors.append(f"{where}: students must be a whole number > 0, got '{row['students']}'")
        elif row["shift"] not in SHIFTS:
            errors.append(f"{where}: shift must be morning or evening, got '{row['shift']}'")
        else:
            section_id = f"{row['program']}-{semester}{row['section']}"
            if sections.contains(section_id):
                errors.append(f"{where}: duplicate section {section_id}")
            else:
                sections.put(section_id, Section(section_id, row["program"], semester,
                                                 row["section"], students, row["shift"]))
    return sections


def _load_slots(rows, errors):
    """Build slot_key -> Slot, plus the slots in file order.

    Rows with an empty block_id are single slots. Two rows with the same
    block_id on the same day are merged into ONE double slot.
    """
    slots = HashTable()
    slot_list: list[Slot] = []
    seen_rows = HashTable()  # (day, slot_id) -> True, to catch duplicates
    blocks = HashTable()  # (day, block_id) -> list of its rows
    good_rows = []

    # Pass 1: validate each row and group the block rows.
    for i, row in enumerate(rows):
        where = f"slots.csv row {i + 2}"
        if row["slot_id"] == "" or row["day"] == "":
            errors.append(f"{where}: slot_id and day must not be empty")
        elif row["shift"] not in SHIFTS:
            errors.append(f"{where}: shift must be morning or evening, got '{row['shift']}'")
        elif seen_rows.contains((row["day"], row["slot_id"])):
            errors.append(f"{where}: duplicate slot {row['slot_id']} on {row['day']}")
        else:
            seen_rows.put((row["day"], row["slot_id"]), True)
            good_rows.append(row)
            if row["block_id"] != "":
                key = (row["day"], row["block_id"])
                if not blocks.contains(key):
                    blocks.put(key, [])
                blocks.get(key).append(row)

    # Each block must be exactly two rows with the same shift.
    for (day, block_id), block_rows in blocks.items():
        if len(block_rows) != 2:
            errors.append(f"slots.csv: block {block_id} on {day} must have exactly 2 slots, found {len(block_rows)}")
        elif block_rows[0]["shift"] != block_rows[1]["shift"]:
            errors.append(f"slots.csv: block {block_id} on {day} mixes morning and evening slots")

    # Pass 2: create Slot objects in file order.
    done_blocks = HashTable()
    for row in good_rows:
        if row["block_id"] == "":
            slot = Slot(f"{row['day']}-{row['slot_id']}", row["day"], row["shift"],
                        row["start"], row["end"], False)
        else:
            key = (row["day"], row["block_id"])
            block_rows = blocks.get(key)
            if done_blocks.contains(key) or len(block_rows) != 2:
                continue  # already built, or broken (error already recorded)
            done_blocks.put(key, True)
            first, second = block_rows[0], block_rows[1]
            if second["start"] < first["start"]:
                first, second = second, first
            slot = Slot(f"{row['day']}-{row['block_id']}", row["day"], first["shift"],
                        first["start"], second["end"], True)
        if slots.contains(slot.slot_key):
            errors.append(f"slots.csv: duplicate slot key {slot.slot_key}")
        else:
            slots.put(slot.slot_key, slot)
            slot_list.append(slot)

    # No two slots may overlap in time on the same day (a double slot must not
    # cover a single slot), otherwise a teacher could be in two places at once.
    for i in range(len(slot_list)):
        for j in range(i + 1, len(slot_list)):
            a, b = slot_list[i], slot_list[j]
            if a.day == b.day and a.start < b.end and b.start < a.end:
                errors.append(f"slots.csv: {a.slot_key} ({a.start}-{a.end}) overlaps {b.slot_key} ({b.start}-{b.end})")
    return slots, slot_list


def _build_sessions(rows, sections, teachers, errors) -> list[Session]:
    """Validate courses.csv rows and expand each into sessions_per_week Session objects."""
    sessions: list[Session] = []
    seen_courses = HashTable()  # (course_id, section_id) -> True
    for i, row in enumerate(rows):
        where = f"courses.csv row {i + 2}"
        semester = _to_int(row["semester"])
        per_week = _to_int(row["sessions_per_week"])
        hours = _to_float(row["hours"])
        section_id = f"{row['program']}-{semester}{row['section']}"
        section = sections.get(section_id)

        # Collect every problem with this row, then skip it if there were any.
        problems = []
        if row["course_id"] == "":
            problems.append("empty course_id")
        if not teachers.contains(row["teacher_id"]):
            problems.append(f"unknown teacher_id '{row['teacher_id']}'")
        if semester is None or section is None:
            problems.append(f"section {section_id} is not in programs.csv")
        if per_week is None or per_week < 1:
            problems.append(f"sessions_per_week must be a whole number >= 1, got '{row['sessions_per_week']}'")
        if row["type"] not in KINDS:
            problems.append(f"type must be lecture or lab, got '{row['type']}'")
        # hours is the length of ONE session in hours. A course with 3 credit hours is
        # written as sessions_per_week=3, hours=1 (three one-hour sessions a week).
        if hours is None or hours <= 0:
            problems.append(f"hours must be a number above 0, got '{row['hours']}'")
        if row["course_id"] != "" and seen_courses.contains((row["course_id"], section_id)):
            problems.append(f"duplicate course {row['course_id']} for section {section_id}")
        seen_courses.put((row["course_id"], section_id), True)

        if len(problems) > 0:
            for problem in problems:
                errors.append(f"{where}: {problem}")
            continue

        for _ in range(per_week):
            sessions.append(Session(
                session_id=len(sessions), course_id=row["course_id"], course_name=row["name"],
                section=section_id, program=section.program, semester=section.semester,
                teacher_id=row["teacher_id"], hours=hours, kind=row["type"],
                students=section.students, shift=section.shift))
    return sessions


def _check_rooms(sessions, rooms, errors) -> None:
    """Every session needs a room of the right type that is big enough."""
    reported = HashTable()  # report each (section, kind) problem only once
    for session in sessions:
        key = (session.section, session.kind)
        if reported.contains(key):
            continue
        has_type = False
        fits = False
        for room in rooms.values():
            if room.type == session.kind:
                has_type = True
                if room.capacity >= session.students:
                    fits = True
        if not has_type:
            errors.append(f"{session.course_id} ({session.section}) is a {session.kind} but there is no {session.kind} room")
            reported.put(key, True)
        elif not fits:
            errors.append(f"No {session.kind} room fits {session.students} students "
                          f"({session.course_id}, {session.section})")
            reported.put(key, True)


def _minutes(text: str) -> int:
    """'09:30' -> 570."""
    hour, minute = text.split(":")
    return int(hour) * 60 + int(minute)


def _set_spans(sessions, slot_list: list[Slot], errors) -> None:
    """In a timetable of plain slots, a session of `hours` hours needs that many consecutive slots.

    Example: slots are 1 hour long, so a 3-credit course (hours=3) gets span 3 and is placed
    as ONE block of three back-to-back slots on one day. Block timetables (double slots) skip this.
    """
    if len(slot_list) == 0 or has_double_slots(slot_list):
        return
    slot_minutes = _minutes(slot_list[0].end) - _minutes(slot_list[0].start)
    if slot_minutes <= 0:
        return
    for session in sessions:
        session.span = max(1, math.ceil(session.hours * 60 / slot_minutes - 1e-9))


def _check_spans(sessions, slot_list: list[Slot], errors) -> None:
    """A class longer than the longest run of back-to-back slots can never be placed."""
    longest = HashTable()  # shift -> longest run of consecutive slots
    rows = HashTable()  # (day, shift) -> slots
    for slot in slot_list:
        if not rows.contains((slot.day, slot.shift)):
            rows.put((slot.day, slot.shift), [])
        rows.get((slot.day, slot.shift)).append(slot)
    for (day, shift), row in rows.items():
        row.sort(key=lambda s: s.start)
        run = 1
        for i in range(len(row)):
            if i > 0 and row[i - 1].end == row[i].start:
                run += 1
            else:
                run = 1
            if run > longest.get(shift, 0):
                longest.put(shift, run)
    reported = HashTable()
    for session in sessions:
        if session.span > longest.get(session.shift, 0) and not reported.contains(session.course_id):
            reported.put(session.course_id, True)
            errors.append(f"{session.course_id} needs {session.span} back-to-back slots but the "
                          f"{session.shift} shift has at most {longest.get(session.shift, 0)}")


def _check_slot_counts(sessions, data_slots: list[Slot], errors) -> None:
    """Fail early if a section or teacher has more sessions than there are slots."""
    # How many slots exist for each (shift, kind)?
    available = HashTable()
    has_doubles = has_double_slots(data_slots)
    for slot in data_slots:
        for kind in slot_kinds(slot, has_doubles):
            _count(available, (slot.shift, kind))

    section_counts = HashTable()  # (section, shift, kind) -> sessions
    teacher_counts = HashTable()  # (teacher, shift, kind) -> sessions
    for session in sessions:  # a long class uses `span` basic slots
        for key, table in ((((session.section, session.shift, session.kind)), section_counts),
                           ((session.teacher_id, session.shift, session.kind), teacher_counts)):
            table.put(key, table.get(key, 0) + session.span)

    for (section, shift, kind), needed in section_counts.items():
        have = available.get((shift, kind), 0)
        if needed > have:
            errors.append(f"Section {section} needs {needed} {kind} slots but the {shift} shift has only {have}")
    for (teacher, shift, kind), needed in teacher_counts.items():
        have = available.get((shift, kind), 0)
        if needed > have:
            errors.append(f"Teacher {teacher} has {needed} {kind} sessions in the {shift} shift "
                          f"but only {have} slots exist")


def _load_enrolment(rows, sessions, errors) -> list[tuple]:
    """Read (student, course, section) rows; each must match a real course/section."""
    known = HashTable()
    for session in sessions:
        known.put((session.course_id, session.section), True)
    result = []
    for i, row in enumerate(rows):
        where = f"enrolment.csv row {i + 2}"
        if row["student_id"] == "":
            errors.append(f"{where}: empty student_id")
        elif not known.contains((row["course_id"], row["section"])):
            errors.append(f"{where}: course {row['course_id']} is not taught in section {row['section']}")
        else:
            result.append((row["student_id"], row["course_id"], row["section"]))
    return result


# ---------- public entry points ----------

def load_data(programs, courses, teachers, rooms, slots, enrolment=None) -> LoadedData:
    """Load and validate all data. Each argument is a CSV path or file-like object.

    enrolment is optional. Raises ValidationError listing every problem.
    """
    errors: list[str] = []
    sources = [("programs.csv", programs), ("courses.csv", courses), ("teachers.csv", teachers),
               ("rooms.csv", rooms), ("slots.csv", slots)]
    if enrolment is not None:
        sources.append(("enrolment.csv", enrolment))
    tables = HashTable()
    for name, source in sources:
        tables.put(name, _read_csv(source, name, errors))
    # If a file cannot even be read, nothing else can be checked.
    if len(errors) > 0:
        raise ValidationError(errors)

    teacher_table = _load_teachers(tables.get("teachers.csv"), errors)
    room_table = _load_rooms(tables.get("rooms.csv"), errors)
    section_table = _load_sections(tables.get("programs.csv"), errors)
    slot_table, slot_list = _load_slots(tables.get("slots.csv"), errors)
    sessions = _build_sessions(tables.get("courses.csv"), section_table, teacher_table, errors)
    _set_spans(sessions, slot_list, errors)
    _check_spans(sessions, slot_list, errors)
    _check_rooms(sessions, room_table, errors)
    _check_slot_counts(sessions, slot_list, errors)
    enrol_rows = []
    if enrolment is not None:
        enrol_rows = _load_enrolment(tables.get("enrolment.csv"), sessions, errors)

    if len(errors) > 0:
        raise ValidationError(errors)
    return LoadedData(sessions, teacher_table, room_table, section_table, slot_table, slot_list, enrol_rows)


def load_folder(folder: str) -> LoadedData:
    """Load the six standard CSV files from a folder (enrolment.csv is optional)."""
    enrolment_path = os.path.join(folder, "enrolment.csv")
    if not os.path.exists(enrolment_path):
        enrolment_path = None
    return load_data(
        os.path.join(folder, "programs.csv"), os.path.join(folder, "courses.csv"),
        os.path.join(folder, "teachers.csv"), os.path.join(folder, "rooms.csv"),
        os.path.join(folder, "slots.csv"), enrolment_path)
