import os

from models.slot import Slot
from scheduler.coloring import apply_assignment, color_sessions, group_slots
from scheduler.conflict_graph import build_conflict_graph
from scheduler.loader import load_folder
from tests.test_conflict_graph import golden_sessions, make

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "block_data")


def singles(n, shift="morning"):
    return [Slot("D-S" + str(i), "Mon", shift, "0" + str(i) + ":00", "0" + str(i) + ":30", False)
            for i in range(1, n + 1)]


def assert_valid(graph, assignment):
    """No two neighbours may share a slot."""
    for node in graph.nodes():
        for other in graph.neighbors(node):
            if assignment.contains(node) and assignment.contains(other):
                assert assignment.get(node).slot_key != assignment.get(other).slot_key


def test_golden_example_uses_three_slots():
    sessions = golden_sessions()
    graph = build_conflict_graph(sessions)
    assignment, stuck = color_sessions(sessions, graph, singles(6))
    assert len(stuck) == 0
    assert_valid(graph, assignment)
    assert len({s.slot_key for s in assignment.values()}) == 3


def test_too_few_slots_goes_to_stuck_queue():
    sessions = golden_sessions()  # A, C, F form a triangle: needs 3 slots
    graph = build_conflict_graph(sessions)
    assignment, stuck = color_sessions(sessions, graph, singles(2))
    assert len(stuck) >= 1
    assert len(assignment) + len(stuck) == 6  # nobody silently dropped
    assert_valid(graph, assignment)


def test_slots_ordered_by_time_then_day():
    slots = [Slot("Mon-S1", "Mon", "morning", "09:00", "10:30", False),
             Slot("Mon-S2", "Mon", "morning", "10:30", "12:00", False),
             Slot("Tue-S1", "Tue", "morning", "09:00", "10:30", False),
             Slot("Tue-S2", "Tue", "morning", "10:30", "12:00", False)]
    keys = [s.slot_key for s in group_slots(slots).get(("morning", "lecture"))]
    assert keys == ["Mon-S1", "Tue-S1", "Mon-S2", "Tue-S2"]


def test_shift_and_kind_respected():
    data = load_folder(DATA)
    graph = build_conflict_graph(data.sessions, data.enrolment)
    assignment, stuck = color_sessions(data.sessions, graph, data.slot_list)
    apply_assignment(data.sessions, assignment)
    assert len(stuck) == 0
    assert_valid(graph, assignment)
    for s in data.sessions:
        assert s.slot.shift == s.shift
        assert s.slot.is_double == (s.kind == "lab")


def test_shared_teacher_never_overlaps():
    sessions = [make(i, "SEC-" + str(i), "T1") for i in range(4)]
    graph = build_conflict_graph(sessions)
    assignment, _ = color_sessions(sessions, graph, singles(4))
    assert len({s.slot_key for s in assignment.values()}) == 4


def test_retake_student_in_different_slots():
    sessions = [make(0, "BSAI-1A", "T1", "CS101"), make(1, "BSDS-1A", "T2", "MTH101")]
    graph = build_conflict_graph(sessions, [("S1", "CS101", "BSAI-1A"), ("S1", "MTH101", "BSDS-1A")])
    assignment, _ = color_sessions(sessions, graph, singles(3))
    assert assignment.get(0).slot_key != assignment.get(1).slot_key


def test_same_section_sessions_spread_over_days():
    data = load_folder(DATA)
    graph = build_conflict_graph(data.sessions, data.enrolment)
    assignment, _ = color_sessions(data.sessions, graph, data.slot_list)
    pf = [s for s in data.sessions if s.course_id == "CS101" and s.section == "BSAI-1A"]
    assert assignment.get(pf[0].session_id).day != assignment.get(pf[1].session_id).day
