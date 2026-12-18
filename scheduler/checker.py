"""Independent timetable checker.

It does NOT use the conflict graph or the colouring code. It only looks at the
final sessions, rooms and enrolment, and re-checks every rule from scratch.
"""

from dataclasses import dataclass

from models.session import Session
from structures.hash_table import HashTable


@dataclass
class CheckResult:
    """passed is True only when violations is empty."""

    passed: bool
    violations: list[str]


def _claim(table: HashTable, key: tuple, session: Session, message: str, violations: list[str]) -> None:
    """Record that `session` uses `key`. If someone else already does, that is a clash."""
    other = table.get(key)
    if other is None:
        table.put(key, session)
    elif other.session_id != session.session_id:
        violations.append(f"{message}: session {other.session_id} ({other.course_id} {other.section}) "
                          f"and session {session.session_id} ({session.course_id} {session.section})")


def check_timetable(sessions: list[Session], rooms: HashTable, enrolment: list[tuple] | None = None) -> CheckResult:
    """Verify the timetable. Unplaced sessions (slot None) are skipped; the report covers them."""
    violations: list[str] = []
    section_use = HashTable()  # (section, slot_key) -> session
    teacher_use = HashTable()  # (teacher, slot_key) -> session
    room_use = HashTable()  # (room, slot_key) -> session
    student_use = HashTable()  # (student, slot_key) -> session
    by_course = HashTable()  # (course_id, section) -> sessions
    # Labs need double slots only in a block timetable (one that uses double slots at all).
    has_doubles = False
    for session in sessions:
        if session.slot is not None and session.slot.is_double:
            has_doubles = True

    for session in sessions:
        if not by_course.contains((session.course_id, session.section)):
            by_course.put((session.course_id, session.section), [])
        by_course.get((session.course_id, session.section)).append(session)

        if session.slot is None:
            if session.room is not None:
                violations.append(f"Session {session.session_id} has a room but no slot")
            continue
        slot_key = session.slot.slot_key

        # Slot rules: shift matches, labs use double slots, lectures use single slots.
        if session.slot.shift != session.shift:
            violations.append(f"Session {session.session_id} ({session.section}) is a {session.shift} "
                              f"session placed in a {session.slot.shift} slot {slot_key}")
        if session.kind == "lab" and has_doubles and not session.slot.is_double:
            violations.append(f"Lab session {session.session_id} ({session.section}) is not in a double slot")
        if session.kind == "lecture" and session.slot.is_double:
            violations.append(f"Lecture session {session.session_id} ({session.section}) is in a double slot")

        # A section's off days must stay empty.
        if session.slot.day in session.off_days:
            violations.append(f"Session {session.session_id} ({session.section}) is on {session.slot.day}, "
                              f"which is an off day for it")

        # A long class must cover exactly as many basic slots as it needs.
        if len(session.slot.keys()) != session.span:
            violations.append(f"Session {session.session_id} ({session.section}) needs {session.span} "
                              f"slot(s) but {slot_key} covers {len(session.slot.keys())}")

        # Same section / teacher at the same time (checked for every basic slot the class covers).
        for key in session.slot.keys():
            _claim(section_use, (session.section, key), session,
                   f"Section {session.section} has two sessions in {key}", violations)
            _claim(teacher_use, (session.teacher_id, key), session,
                   f"Teacher {session.teacher_id} has two sessions in {key}", violations)

        # Room rules.
        if session.room is None:
            violations.append(f"Session {session.session_id} ({session.section}) has a slot but no room")
            continue
        room = rooms.get(session.room)
        if room is None:
            violations.append(f"Session {session.session_id} uses unknown room {session.room}")
            continue
        if room.capacity < session.students:
            violations.append(f"Room {room.room} (capacity {room.capacity}) is too small for "
                              f"{session.students} students in {session.section}")
        if room.type != session.kind:
            violations.append(f"Room {room.room} is a {room.type} room but session "
                              f"{session.session_id} is a {session.kind}")
        for key in session.slot.keys():
            _claim(room_use, (session.room, key), session,
                   f"Room {session.room} is used twice in {key}", violations)

    # Retake / elective students: no two of their sessions in the same slot.
    for student_id, course_id, section_id in (enrolment or []):
        for session in by_course.get((course_id, section_id), []):
            if session.slot is not None:
                for key in session.slot.keys():
                    _claim(student_use, (student_id, key), session,
                           f"Student {student_id} has two sessions in {key}", violations)

    return CheckResult(len(violations) == 0, violations)
