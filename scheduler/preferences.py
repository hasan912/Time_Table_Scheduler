"""Soft preferences: nice-to-have rules that never break a hard rule.

Hard rules (no clashes) are enforced by the colouring and checked by the checker.
Soft rules only help to choose between slots that are ALREADY free:

  1. Two sessions of the same course and section go on different days.
  2. Avoid Friday prayer time.
  3. Keep a section's day compact (few gaps between its classes).
  4. Give teachers free days (keep a teacher's classes on as few days as possible).
  5. Exams: a section sits at most 2 papers per day.

penalty(...) returns a tuple. Smaller is better. Tuples are compared left to right,
so rule 1 matters more than rule 2, and so on.
"""

from models.session import Session
from models.slot import Slot

PRAYER_DAY = "Fri"
PRAYER_START = "12:30"
PRAYER_END = "14:00"
GAP_MINUTES = 60  # a break longer than this between two classes counts as a gap
MAX_EXAMS_PER_DAY = 2


def to_minutes(clock: str) -> int:
    """Turn "13:30" into minutes after midnight (810)."""
    hours, minutes = clock.split(":")
    return int(hours) * 60 + int(minutes)


def touches_prayer(slot: Slot) -> bool:
    """True if the slot is on prayer day and overlaps the prayer window."""
    if slot.day != PRAYER_DAY:
        return False
    return slot.start < PRAYER_END and slot.end > PRAYER_START


def is_far(slot: Slot, other: Slot) -> bool:
    """True if two slots on the same day are separated by more than GAP_MINUTES."""
    if slot.start >= other.end:
        distance = to_minutes(slot.start) - to_minutes(other.end)
    else:
        distance = to_minutes(other.start) - to_minutes(slot.end)
    return distance > GAP_MINUTES


def class_penalty(session: Session, slot: Slot, placed_neighbours: list) -> tuple:
    """Penalty for putting a class session in this slot.

    placed_neighbours: list of (Session, Slot) for neighbours that already have a slot.
    """
    same_course_day = 0
    gap = 0
    teacher_has_sessions = False
    teacher_on_day = False
    for other, other_slot in placed_neighbours:
        if other.section == session.section and other_slot.day == slot.day:
            if other.course_id == session.course_id:
                same_course_day = 1
            if is_far(slot, other_slot):
                gap = 1
        if other.teacher_id == session.teacher_id:
            teacher_has_sessions = True
            if other_slot.day == slot.day:
                teacher_on_day = True
    # A teacher "opens" a new day only if they already teach on other days.
    new_teacher_day = 1 if (teacher_has_sessions and not teacher_on_day) else 0
    prayer = 1 if touches_prayer(slot) else 0
    return (same_course_day, prayer, gap, new_teacher_day)


def make_exam_penalty(papers: list):
    """Build a penalty function for exams: avoid a 3rd paper for a section on one day."""

    def exam_penalty(session: Session, slot: Slot, placed_neighbours: list) -> tuple:
        """Penalty 1 if a section of this paper would get more than MAX_EXAMS_PER_DAY papers that day."""
        mine = papers[session.session_id].sections
        worst = 0
        for section in mine:
            count = 0
            for other, other_slot in placed_neighbours:
                if other_slot.day == slot.day and section in papers[other.session_id].sections:
                    count += 1
            if count > worst:
                worst = count
        return (1 if worst >= MAX_EXAMS_PER_DAY else 0,)

    return exam_penalty


def measure_class_preferences(sessions: list) -> dict:
    """Count how often each soft rule is broken in a finished timetable.

    Returns {"same_course_same_day": n, "prayer_time": n, "gaps": n}.
    """
    seen_course_days = set()
    same_course = 0
    prayer = 0
    by_section_day = {}
    for session in sessions:
        if session.slot is None:
            continue
        key = (session.section, session.course_id, session.slot.day)
        if key in seen_course_days:
            same_course += 1
        seen_course_days.add(key)
        if touches_prayer(session.slot):
            prayer += 1
        day_key = (session.section, session.slot.day)
        if day_key not in by_section_day:
            by_section_day[day_key] = []
        by_section_day[day_key].append(session.slot)
    gaps = 0
    for slots in by_section_day.values():
        slots.sort(key=lambda s: s.start)
        for i in range(len(slots) - 1):
            if is_far(slots[i + 1], slots[i]):
                gaps += 1
    return {"same_course_same_day": same_course, "prayer_time": prayer, "gaps": gaps}
