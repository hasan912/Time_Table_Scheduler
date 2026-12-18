from benchmark.fake_data import generate
from scheduler.pipeline import run_pipeline


def test_same_seed_gives_same_data():
    a = generate(100, seed=7)
    b = generate(100, seed=7)
    assert [(s.course_id, s.section, s.teacher_id) for s in a.sessions] == \
           [(s.course_id, s.section, s.teacher_id) for s in b.sessions]
    c = generate(100, seed=8)
    assert [s.teacher_id for s in a.sessions] != [s.teacher_id for s in c.sessions]


def test_400_classes_zero_clashes():
    data = generate(400)
    result = run_pipeline(data)
    assert 400 <= len(data.sessions) <= 800
    assert result.check.passed, result.check.violations[:5]
    assert len(result.unplaced) == 0
    assert result.total_time < 30  # generous bound; it takes well under 2 seconds


def test_800_classes_never_crash_and_never_hide_sessions():
    data = generate(800)
    result = run_pipeline(data)
    assert result.check.passed
    assert result.placed + len(result.unplaced) == len(data.sessions)
    assert len(result.report) == len(result.unplaced)
