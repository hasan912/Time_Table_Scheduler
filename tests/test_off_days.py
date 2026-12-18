import os

from scheduler.loader import load_folder
from scheduler.pipeline import run_pipeline

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


def test_off_days_are_respected_and_repeatable():
    data = load_folder(DATA)
    result = run_pipeline(data, off_days_seed=5)
    assert result.check.passed
    for session in data.sessions:
        if session.slot is not None:
            assert session.slot.day not in session.off_days
    first = [s.off_days for s in data.sessions]
    run_pipeline(data, off_days_seed=5)
    assert first == [s.off_days for s in data.sessions]


def test_no_seed_means_no_off_days():
    data = load_folder(DATA)
    run_pipeline(data)
    assert all(s.off_days == () for s in data.sessions)


def test_checker_catches_session_on_off_day():
    data = load_folder(DATA)
    run_pipeline(data)
    victim = next(s for s in data.sessions if s.slot is not None)
    victim.off_days = (victim.slot.day,)
    from scheduler.checker import check_timetable
    assert not check_timetable(data.sessions, data.rooms, data.enrolment).passed
