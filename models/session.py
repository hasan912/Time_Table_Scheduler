"""Section and Session models."""

from dataclasses import dataclass

from models.slot import Slot


@dataclass
class Section:
    """One class group, e.g. BSDS-3A."""

    section_id: str  # {program}-{semester}{section}
    program: str
    semester: int
    section: str
    students: int
    shift: str  # "morning" | "evening"


@dataclass
class Session:
    """One weekly meeting of a course for a section. Slot and room are filled in later."""

    session_id: int
    course_id: str
    course_name: str
    section: str  # e.g. "BSDS-3A"
    program: str
    semester: int
    teacher_id: str
    hours: float
    kind: str  # "lecture" | "lab"
    students: int
    shift: str  # inherited from the section
    slot: Slot | None = None
    room: str | None = None
    off_days: tuple = ()  # days this section has no classes (chosen by scheduler.off_days)
    span: int = 1  # how many consecutive basic slots the class needs (a 3-hour class = 3)
