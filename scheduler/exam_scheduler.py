"""Exam scheduling: same colouring engine, but the nodes are course papers.

Node  = one paper per course (a course taught to many sections is ONE paper).
Edge  = some student must sit both papers (same section, or a retake student).
Color = an exam slot (date + time). Halls are shared out by capacity, and a
        big paper may be split across several halls.
"""

import datetime
from dataclasses import dataclass

from models.room import Room
from models.session import Session
from models.slot import Slot
from scheduler.backtracking import repair_stuck
from scheduler.checker import CheckResult
from scheduler.coloring import apply_assignment, color_sessions
from scheduler.loader import LoadedData
from scheduler.preferences import MAX_EXAMS_PER_DAY, make_exam_penalty
from scheduler.report import UnplacedItem
from structures.graph import Graph
from structures.hash_table import HashTable
from structures.queue import Queue


@dataclass
class ExamPaper:
    """One exam paper (one per course)."""

    paper_id: int
    course_id: str
    name: str
    sections: list[str]  # every section that takes this course
    students: int  # total students sitting the paper
    slot: Slot | None = None
    halls: list[tuple] | None = None  # [(hall name, seats used), ...]


@dataclass
class ExamResult:
    """Output of build_exam_schedule."""

    papers: list[ExamPaper]
    unplaced: list[UnplacedItem]  # proxy Session objects, so the normal report code works
    check: CheckResult
    busy_days: list[str] | None = None  # soft rule: "section on date has N papers" (N > 2)


def default_exam_slots(days: int = 10, start: str = "2026-01-05", times=None) -> list[Slot]:
    """Make exam slots: `days` weekdays starting at `start` (YYYY-MM-DD), each with some time windows."""
    if times is None:
        times = [("09:00", "12:00"), ("14:00", "17:00")]
    day = datetime.date.fromisoformat(start)
    slots = []
    while len(slots) < days * len(times):
        if day.weekday() < 5:  # Monday to Friday only
            for number, (begin, end) in enumerate(times):
                slots.append(Slot(f"{day.isoformat()}-E{number + 1}", day.isoformat(), "exam", begin, end, False))
        day += datetime.timedelta(days=1)
    return slots


def build_papers(data: LoadedData) -> list[ExamPaper]:
    """One ExamPaper per distinct course_id, in order of first appearance."""
    papers: list[ExamPaper] = []
    index = HashTable()  # course_id -> position in papers
    for session in data.sessions:
        if not index.contains(session.course_id):
            index.put(session.course_id, len(papers))
            papers.append(ExamPaper(len(papers), session.course_id, session.course_name, [], 0))
        paper = papers[index.get(session.course_id)]
        if session.section not in paper.sections:  # count each section once, not once per weekly session
            paper.sections.append(session.section)
            paper.students += session.students
    return papers


def build_exam_graph(papers: list[ExamPaper], enrolment: list[tuple]) -> Graph:
    """Connect papers that share a section or a retake student (grouping, like the class graph)."""
    graph = Graph()
    by_course = HashTable()
    groups = HashTable()  # ("sec", section) / ("stu", student) -> paper ids
    for paper in papers:
        graph.add_node(paper.paper_id)
        by_course.put(paper.course_id, paper.paper_id)
        for section in paper.sections:
            _add(groups, ("sec", section), paper.paper_id)
    for student_id, course_id, _ in enrolment:
        if by_course.contains(course_id):
            _add(groups, ("stu", student_id), by_course.get(course_id))
    for members in groups.values():
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                graph.add_edge(members[i], members[j])  # Graph ignores self-loops and duplicates
    return graph


def _add(groups: HashTable, key: tuple, paper_id: int) -> None:
    """Append paper_id to the group list stored under key."""
    if not groups.contains(key):
        groups.put(key, [])
    groups.get(key).append(paper_id)


def _pick_halls(students: int, halls: list[Room], slot_key: str, used: HashTable):
    """Choose free halls for one paper in one slot, or None if they cannot hold everyone.

    If one hall is big enough, take the smallest such hall. Otherwise take the
    biggest free hall, subtract its seats, and repeat for the students left over.
    """
    free = [h for h in halls if not used.contains((h.room, slot_key))]
    free.sort(key=lambda h: (h.capacity, h.room))
    chosen = []  # (hall, seats)
    remaining = students
    while remaining > 0:
        fit = None
        for hall in free:
            if hall.capacity >= remaining:
                fit = hall
                break
        if fit is None:
            if len(free) == 0:
                return None
            fit = free[-1]  # biggest free hall; part of the students sit here
        seats = min(fit.capacity, remaining)
        chosen.append((fit.room, seats))
        remaining -= seats
        free.remove(fit)
    return chosen


def build_exam_schedule(data: LoadedData, halls: list[Room] | None = None, slots: list[Slot] | None = None,
                        max_attempts: int = 1000) -> ExamResult:
    """Schedule every paper into a slot and halls, then verify the result."""
    if halls is None:
        halls = data.rooms.values()
    if slots is None:
        slots = default_exam_slots()
    papers = build_papers(data)
    graph = build_exam_graph(papers, data.enrolment)

    # Wrap papers as Session objects so the normal colouring engine can be reused.
    proxies = []
    for paper in papers:
        proxies.append(Session(paper.paper_id, paper.course_id, paper.name, "ALL", "EXAM", 0, "-",
                               3, "lecture", paper.students, "exam"))
    assignment, stuck = color_sessions(proxies, graph, slots, make_exam_penalty(papers))
    repair = repair_stuck(proxies, graph, assignment, stuck, slots, max_attempts)
    unplaced = repair.unplaced  # no_slot failures
    apply_assignment(proxies, assignment)

    # Hand out halls slot by slot, biggest papers first.
    used = HashTable()  # (hall, slot_key) -> True
    by_slot = HashTable()
    for proxy in proxies:
        if proxy.slot is not None:
            if not by_slot.contains(proxy.slot.slot_key):
                by_slot.put(proxy.slot.slot_key, [])
            by_slot.get(proxy.slot.slot_key).append(proxy)
    retry = Queue()
    for slot_key in by_slot.keys():
        group = by_slot.get(slot_key)
        group.sort(key=lambda p: -p.students)
        for proxy in group:
            chosen = _pick_halls(proxy.students, halls, slot_key, used)
            if chosen is None:
                proxy.room = slot_key  # remember which slot failed
                retry.enqueue(proxy)
            else:
                _commit(papers[proxy.session_id], proxy.slot, chosen, used)

    # A paper with no hall is retried once in every other slot that has no clash.
    while not retry.is_empty():
        proxy = retry.dequeue()
        failed_slot = proxy.room
        done = False
        for slot in slots:
            if slot.slot_key == failed_slot or _neighbour_in_slot(proxy, slot, graph, papers):
                continue
            chosen = _pick_halls(proxy.students, halls, slot.slot_key, used)
            if chosen is not None:
                _commit(papers[proxy.session_id], slot, chosen, used)
                done = True
                break
        if not done:
            proxy.slot = None
            unplaced.append(UnplacedItem(proxy, "no_room"))

    hall_table = HashTable()
    for hall in halls:
        hall_table.put(hall.room, hall)
    return ExamResult(papers, unplaced, check_exams(papers, hall_table, data.enrolment),
                      find_busy_days(papers))


def find_busy_days(papers: list[ExamPaper]) -> list[str]:
    """Soft rule check: list every (section, date) with more than MAX_EXAMS_PER_DAY papers."""
    counts = HashTable()  # (section, date) -> number of papers
    for paper in papers:
        if paper.slot is None:
            continue
        for section in paper.sections:
            key = (section, paper.slot.day)
            counts.put(key, counts.get(key, 0) + 1)
    busy = []
    for (section, date), count in counts.items():
        if count > MAX_EXAMS_PER_DAY:
            busy.append(f"{section} has {count} papers on {date}")
    busy.sort()
    return busy


def _commit(paper: ExamPaper, slot: Slot, chosen: list[tuple], used: HashTable) -> None:
    """Store the slot and halls on the paper and mark the halls as used."""
    paper.slot = slot
    paper.halls = chosen
    for hall_name, _ in chosen:
        used.put((hall_name, slot.slot_key), True)


def _neighbour_in_slot(proxy: Session, slot: Slot, graph: Graph, papers: list[ExamPaper]) -> bool:
    """True if a paper that clashes with this one already sits in the slot."""
    for other_id in graph.neighbors(proxy.session_id):
        other = papers[other_id]
        if other.slot is not None and other.slot.slot_key == slot.slot_key:
            return True
    return False


def check_exams(papers: list[ExamPaper], halls: HashTable, enrolment: list[tuple]) -> CheckResult:
    """Independent exam checker (does not use the exam graph).

    No section or retake student has two papers in one slot, no hall is used
    twice in a slot, and every paper has seats for all of its students.
    """
    violations: list[str] = []
    section_use = HashTable()  # (section, slot_key) -> paper
    student_use = HashTable()  # (student, slot_key) -> paper
    hall_use = HashTable()  # (hall, slot_key) -> paper
    by_course = HashTable()
    for paper in papers:
        by_course.put(paper.course_id, paper)

    for paper in papers:
        if paper.slot is None:
            continue
        key = paper.slot.slot_key
        for section in paper.sections:
            _claim(section_use, (section, key), paper, f"Section {section} has two papers in {key}", violations)
        seats = 0
        for hall_name, count in (paper.halls or []):
            seats += count
            hall = halls.get(hall_name)
            if hall is None:
                violations.append(f"Paper {paper.course_id} uses unknown hall {hall_name}")
            elif count > hall.capacity:
                violations.append(f"Hall {hall_name} (capacity {hall.capacity}) holds {count} for {paper.course_id}")
            _claim(hall_use, (hall_name, key), paper, f"Hall {hall_name} is used twice in {key}", violations)
        if seats != paper.students:
            violations.append(f"Paper {paper.course_id} has {seats} seats for {paper.students} students")

    for student_id, course_id, _ in enrolment:
        paper = by_course.get(course_id)
        if paper is not None and paper.slot is not None:
            _claim(student_use, (student_id, paper.slot.slot_key), paper,
                   f"Student {student_id} has two papers in {paper.slot.slot_key}", violations)
    return CheckResult(len(violations) == 0, violations)


def _claim(table: HashTable, key: tuple, paper: ExamPaper, message: str, violations: list[str]) -> None:
    """Record that paper uses key; a different paper already using it is a clash."""
    other = table.get(key)
    if other is None:
        table.put(key, paper)
    elif other.paper_id != paper.paper_id:
        violations.append(f"{message}: {other.course_id} and {paper.course_id}")
