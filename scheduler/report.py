"""Report on sessions that could not be placed, with a reason and a suggestion."""

from dataclasses import dataclass

from models.session import Session
from models.slot import has_double_slots, slot_kinds
from structures.hash_table import HashTable


@dataclass
class UnplacedItem:
    """A session that could not be placed. reason: no_slot | no_room | teacher_overloaded."""

    session: Session
    reason: str


@dataclass
class ReportRow:
    """One line of the unplaced report."""

    session_id: int
    course: str
    section: str
    teacher_id: str
    reason: str
    suggestion: str


def classify_no_slot(session: Session, sessions: list[Session], slot_list: list) -> str:
    """Decide why a session got no slot.

    If its teacher has more sessions of this kind/shift than there are slots,
    the teacher is overloaded. Otherwise the slots were simply used up by clashes.
    """
    has_doubles = has_double_slots(slot_list)
    slot_count = 0
    for slot in slot_list:
        if slot.shift == session.shift and session.kind in slot_kinds(slot, has_doubles):
            slot_count += 1
    teacher_load = 0
    for other in sessions:
        if (other.teacher_id == session.teacher_id and other.shift == session.shift
                and other.kind == session.kind):
            teacher_load += 1
    if teacher_load > slot_count:
        return "teacher_overloaded"
    return "no_slot"


def _suggest(item: UnplacedItem, rooms: HashTable) -> str:
    """One-line suggestion for fixing a single unplaced session."""
    session = item.session
    if item.reason == "no_room":
        biggest = 0
        for room in rooms.values():
            if room.type == session.kind and room.capacity > biggest:
                biggest = room.capacity
        if biggest < session.students:
            return f"add 1 {session.kind} room with capacity >= {session.students}"
        return f"add 1 {session.kind} room"
    if item.reason == "teacher_overloaded":
        return f"reduce sessions of teacher {session.teacher_id} or add {session.shift} slots"
    return f"add 1 {session.shift} slot"


def build_report(unplaced: list[UnplacedItem], rooms: HashTable) -> list[ReportRow]:
    """Turn the unplaced list into report rows (one per session)."""
    rows = []
    for item in unplaced:
        session = item.session
        rows.append(ReportRow(session.session_id, f"{session.course_id} {session.course_name}",
                              session.section, session.teacher_id, item.reason,
                              _suggest(item, rooms)))
    return rows
