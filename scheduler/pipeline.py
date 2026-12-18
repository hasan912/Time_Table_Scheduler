"""Run the whole scheduling pipeline: graph -> colouring -> repair -> rooms -> check."""

import time
from dataclasses import dataclass

from scheduler.backtracking import MAX_ATTEMPTS, repair_stuck
from scheduler.checker import CheckResult, check_timetable
from scheduler.coloring import apply_assignment, color_sessions
from scheduler.conflict_graph import build_conflict_graph
from scheduler.loader import LoadedData
from scheduler.off_days import assign_off_days
from scheduler.preferences import measure_class_preferences
from scheduler.report import ReportRow, UnplacedItem, build_report
from scheduler.room_allocator import allocate_rooms
from structures.graph import Graph


@dataclass
class PipelineResult:
    """Everything produced by one scheduling run."""

    graph: Graph
    edges: int
    slots_used: int  # distinct slots that hold at least one session
    placed: int
    unplaced: list[UnplacedItem]
    report: list[ReportRow]
    check: CheckResult
    stuck_after_greedy: int  # sessions greedy colouring could not place
    repaired: int  # of those, how many backtracking fixed
    build_time: float  # seconds: conflict graph
    coloring_time: float  # seconds: colouring + repair
    room_time: float  # seconds: room allocation
    check_time: float  # seconds: checker
    total_time: float
    soft: dict | None = None  # how often each soft preference was broken


def run_pipeline(data: LoadedData, max_attempts: int = MAX_ATTEMPTS, off_days_seed: int | None = None,
                 max_off_days: int = 2) -> PipelineResult:
    """Schedule data.sessions in place (fills session.slot and session.room).

    off_days_seed: if given, every program/semester/shift group gets 0..max_off_days random
    off days (same seed = same choice). None means no off days.
    """
    sessions = data.sessions
    for session in sessions:  # start clean so the function can be re-run
        session.slot = None
        session.room = None
        session.off_days = ()
    if off_days_seed is not None:
        assign_off_days(sessions, data.slot_list, off_days_seed, max_off_days)

    start = time.perf_counter()
    graph = build_conflict_graph(sessions, data.enrolment)
    t1 = time.perf_counter()

    assignment, stuck = color_sessions(sessions, graph, data.slot_list)
    stuck_count = len(stuck)
    repair = repair_stuck(sessions, graph, assignment, stuck, data.slot_list, max_attempts)
    apply_assignment(sessions, assignment)
    t2 = time.perf_counter()

    room_unplaced = allocate_rooms(sessions, data.rooms, graph, data.slot_list)
    t3 = time.perf_counter()

    check = check_timetable(sessions, data.rooms, data.enrolment)
    t4 = time.perf_counter()

    unplaced = repair.unplaced + room_unplaced
    used = set()
    placed = 0
    for session in sessions:
        if session.slot is not None:
            for key in session.slot.keys():
                used.add(key)
            placed += 1
    return PipelineResult(graph, graph.edge_count(), len(used), placed, unplaced,
                          build_report(unplaced, data.rooms), check, stuck_count, repair.repaired,
                          t1 - start, t2 - t1, t3 - t2, t4 - t3, t4 - start,
                          measure_class_preferences(sessions))
