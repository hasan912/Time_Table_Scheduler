from scheduler.backtracking import repair_stuck
from scheduler.coloring import color_sessions
from structures.graph import Graph
from tests.test_coloring import assert_valid, singles
from tests.test_conflict_graph import make

# Found by search: this graph CAN be coloured with 3 slots, but the greedy
# DSatur pass gets stuck on it (it paints itself into a corner).
HARD_EDGES = [(0, 2), (0, 4), (0, 6), (1, 3), (1, 5), (1, 6), (1, 7), (2, 3),
              (2, 6), (3, 4), (3, 6), (4, 5), (4, 7), (5, 7)]


def build(edges, n):
    sessions = [make(i, "S" + str(i), "T" + str(i)) for i in range(n)]
    graph = Graph()
    for i in range(n):
        graph.add_node(i)
    for a, b in edges:
        graph.add_edge(a, b)
    return sessions, graph


def test_greedy_fails_but_repair_places_everything():
    sessions, graph = build(HARD_EDGES, 8)
    slots = singles(3)
    assignment, stuck = color_sessions(sessions, graph, slots)
    assert len(stuck) >= 1  # greedy alone is not enough
    result = repair_stuck(sessions, graph, assignment, stuck, slots)
    assert result.unplaced == [] and result.repaired >= 1
    assert len(assignment) == 8
    assert_valid(graph, assignment)
    assert result.attempts <= 1000


def test_impossible_case_is_reported_not_forced():
    sessions, graph = build([(a, b) for a in range(4) for b in range(a + 1, 4)], 4)  # K4 needs 4 slots
    slots = singles(3)
    assignment, stuck = color_sessions(sessions, graph, slots)
    result = repair_stuck(sessions, graph, assignment, stuck, slots)
    assert len(result.unplaced) == 1
    assert result.unplaced[0].reason == "no_slot"
    assert len(assignment) == 3
    assert_valid(graph, assignment)  # undo left the timetable valid


def test_attempt_limit_stops_the_repair():
    sessions, graph = build(HARD_EDGES, 8)
    slots = singles(3)
    assignment, stuck = color_sessions(sessions, graph, slots)
    stuck_count = len(stuck)
    result = repair_stuck(sessions, graph, assignment, stuck, slots, max_attempts=0)
    assert len(result.unplaced) == stuck_count  # nothing tried, everything reported
    assert result.attempts == 0
    assert_valid(graph, assignment)
