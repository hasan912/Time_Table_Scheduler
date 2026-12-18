import os

from scheduler.loader import load_folder
from scheduler.pipeline import run_pipeline
from scheduler.workload import teacher_workload

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_workload_sums_match_sessions():
    data = load_folder(os.path.join(ROOT, "data"))
    loads = teacher_workload(data.sessions, data.teachers)
    assert sum(t.sessions for t in loads) == len(data.sessions)
    assert loads == sorted(loads, key=lambda t: (-t.hours, t.teacher_id))
    assert loads[0].busiest_day == ""  # not scheduled yet


def test_busiest_day_after_scheduling():
    data = load_folder(os.path.join(ROOT, "data"))
    run_pipeline(data)
    assert all(t.busiest_day != "" for t in teacher_workload(data.sessions, data.teachers))


def test_fall2026_shares_teachers_without_clashes():
    """Real situation: fewer than 100 teachers, each teaching several sections/semesters."""
    data = load_folder(os.path.join(ROOT, "data_fall2026"))
    assert len(data.teachers) < 100
    result = run_pipeline(data)
    assert result.check.passed and result.unplaced == []
    assert max(t.sections for t in teacher_workload(data.sessions, data.teachers)) > 4
