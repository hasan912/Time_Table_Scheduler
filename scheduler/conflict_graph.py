"""Build the conflict graph: nodes are sessions, an edge means "cannot share a slot"."""

from models.session import Session
from structures.graph import Graph
from structures.hash_table import HashTable


def _add_to_group(groups: HashTable, key: tuple, session_id: int) -> None:
    """Append session_id to the list stored under key (create the list if new)."""
    if not groups.contains(key):
        groups.put(key, [])
    groups.get(key).append(session_id)


def build_groups(sessions: list[Session], enrolment: list[tuple]) -> HashTable:
    """Group session ids by shared resource.

    Keys: ("sec", section), ("tch", teacher_id), ("stu", student_id).
    Everything inside one group must be in different slots.
    """
    groups = HashTable()

    # Which sessions belong to each (course, section)? Needed to turn enrolment rows into sessions.
    by_course = HashTable()
    for session in sessions:
        _add_to_group(groups, ("sec", session.section), session.session_id)
        _add_to_group(groups, ("tch", session.teacher_id), session.session_id)
        _add_to_group(by_course, (session.course_id, session.section), session.session_id)

    # A student enrolled in a course attends all of its sessions.
    for student_id, course_id, section_id in enrolment:
        for session_id in by_course.get((course_id, section_id), []):
            _add_to_group(groups, ("stu", student_id), session_id)
    return groups


def build_conflict_graph(sessions: list[Session], enrolment: list[tuple] | None = None) -> Graph:
    """Return a Graph with one node per session and an edge for every conflict.

    We do NOT compare all pairs of sessions. We only connect pairs inside each
    group, so the work is the sum of (group size squared), not (sessions squared).
    Duplicate edges (e.g. same section AND same teacher) are ignored by Graph.
    """
    graph = Graph()
    for session in sessions:
        graph.add_node(session.session_id)  # keep sessions with no conflicts too

    groups = build_groups(sessions, enrolment or [])
    for members in groups.values():
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                graph.add_edge(members[i], members[j])
    return graph
