import os

from models.session import Session
from models.slot import Slot
from scheduler.conflict_graph import build_conflict_graph
from scheduler.coloring import color_sessions
from scheduler.exam_scheduler import build_exam_schedule, default_exam_slots, find_busy_days, build_papers
from scheduler.loader import load_folder
from scheduler.pipeline import run_pipeline
from scheduler.preferences import measure_class_preferences, touches_prayer

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


def slot(day, start, end, key=None):
    return Slot(key or f"{day}-{start}", day, "morning", start, end, False)


def session(i, course="C1", section="S-1A", teacher="T1"):
    return Session(i, course, course, section, "P", 1, teacher, 1.5, "lecture", 30, "morning")


def test_prayer_window_detected():
    assert touches_prayer(slot("Fri", "13:00", "14:30"))
    assert not touches_prayer(slot("Fri", "09:00", "10:30"))
    assert not touches_prayer(slot("Mon", "13:00", "14:30"))


def test_same_course_goes_on_different_days():
    # Two sessions of one course; slot list is ordered so the 2nd free slot is on the same day.
    slots = [slot("Mon", "09:00", "10:30"), slot("Mon", "10:30", "12:00"), slot("Tue", "09:00", "10:30")]
    sessions = [session(0), session(1)]
    graph = build_conflict_graph(sessions, [])
    assignment, stuck = color_sessions(sessions, graph, slots)
    assert len(stuck) == 0
    assert assignment.get(0).day != assignment.get(1).day


def test_prayer_slot_used_only_when_needed():
    slots = [slot("Fri", "13:00", "14:30"), slot("Mon", "09:00", "10:30")]
    sessions = [session(0)]
    assignment, _ = color_sessions(sessions, build_conflict_graph(sessions, []), slots)
    assert assignment.get(0).day == "Mon"
    # With only the prayer slot available it is still used (a soft rule never blocks).
    assignment, stuck = color_sessions(sessions, build_conflict_graph(sessions, []), slots[:1])
    assert len(stuck) == 0 and assignment.get(0).day == "Fri"


def test_pipeline_reports_soft_counts_and_stays_clash_free():
    result = run_pipeline(load_folder(DATA))
    assert result.check.passed and result.unplaced == []
    assert set(result.soft) == {"same_course_same_day", "prayer_time", "gaps"}


def test_measure_counts_gap():
    a, b = session(0), session(1, course="C2")
    a.slot, b.slot = slot("Mon", "09:00", "10:30"), slot("Mon", "14:30", "16:00")
    assert measure_class_preferences([a, b])["gaps"] == 1


def test_exam_soft_rule_reported_and_kept_on_sample():
    result = build_exam_schedule(load_folder(DATA))
    assert result.check.passed and result.busy_days == []


def test_find_busy_days_flags_three_papers_in_a_day():
    papers = build_papers(load_folder(DATA))
    for paper in papers:
        paper.sections = ["X-1A"]
        paper.slot = default_exam_slots(1)[0]
    assert len(find_busy_days(papers)) == 1
