import os

from models.session import Session
from scheduler.conflict_graph import build_conflict_graph
from scheduler.loader import load_folder

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "block_data")


def make(session_id, section, teacher, course="C"):
    return Session(session_id, course, course, section, section.split("-")[0], 1,
                   teacher, 1.5, "lecture", 30, "morning")


def edge_set(graph, names):
    """Turn the graph into a set of 'X-Y' strings (alphabetical) for easy comparison."""
    result = set()
    for node in graph.nodes():
        for other in graph.neighbors(node):
            if node < other:
                result.add(names[node] + "-" + names[other])
    return result


def golden_sessions():
    # The 6-session worked example from CLAUDE.md section 14: A..F = ids 0..5
    rows = [("BSAI-1A", "Ahmed"), ("BSAI-1A", "Sana"), ("BSAI-1B", "Ahmed"),
            ("BSAI-1B", "Sana"), ("BSDS-1A", "Hira"), ("BSDS-1A", "Ahmed")]
    return [make(i, sec, tch) for i, (sec, tch) in enumerate(rows)]


def test_golden_example_exact_edges():
    graph = build_conflict_graph(golden_sessions())
    names = "ABCDEF"
    assert edge_set(graph, names) == {"A-B", "A-C", "A-F", "C-F", "C-D", "B-D", "E-F"}
    assert graph.edge_count() == 7
    assert sorted(graph.nodes()) == [0, 1, 2, 3, 4, 5]


def test_same_section_and_teacher_gives_one_edge():
    graph = build_conflict_graph([make(0, "BSAI-1A", "T1"), make(1, "BSAI-1A", "T1")])
    assert graph.edge_count() == 1


def test_unrelated_sessions_have_no_edge_but_are_nodes():
    graph = build_conflict_graph([make(0, "BSAI-1A", "T1"), make(1, "BSDS-1A", "T2")])
    assert graph.edge_count() == 0
    assert sorted(graph.nodes()) == [0, 1]


def test_shared_teacher_across_four_sections_is_a_clique():
    sessions = [make(i, "SEC-" + str(i), "T1") for i in range(4)]
    assert build_conflict_graph(sessions).edge_count() == 6  # 4 choose 2


def test_retake_student_links_sessions_of_different_sections():
    sessions = [make(0, "BSAI-1A", "T1", "CS101"), make(1, "BSDS-1A", "T2", "MTH101")]
    enrolment = [("S1", "CS101", "BSAI-1A"), ("S1", "MTH101", "BSDS-1A")]
    assert build_conflict_graph(sessions).edge_count() == 0
    assert build_conflict_graph(sessions, enrolment).edge_count() == 1


def test_sample_data_graph():
    data = load_folder(DATA)
    graph = build_conflict_graph(data.sessions, data.enrolment)
    assert len(graph.nodes()) == 20
    # PF sessions (T01) are 8 sessions -> all pairwise conflict, so each has degree >= 7
    pf = [s.session_id for s in data.sessions if s.course_id == "CS101"]
    assert all(graph.degree(i) >= 7 for i in pf)
