import os

from models.room import Room
from scheduler.exam_scheduler import (build_exam_schedule, build_papers, check_exams,
                                      default_exam_slots)
from scheduler.loader import load_folder
from structures.hash_table import HashTable

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


def hall_table(halls):
    table = HashTable()
    for h in halls:
        table.put(h.room, h)
    return table


def test_one_paper_per_course():
    papers = build_papers(load_folder(DATA))
    assert sorted(p.course_id for p in papers) == ["CS101", "CS101L", "ENG101", "IT101", "MTH101", "STA101"]
    cs = [p for p in papers if p.course_id == "CS101"][0]
    assert len(cs.sections) == 4 and cs.students == 40 + 35 + 38 + 30


def test_sample_exam_schedule_is_clash_free():
    data = load_folder(DATA)
    result = build_exam_schedule(data)
    assert result.unplaced == []
    assert result.check.passed, result.check.violations
    by = {p.course_id: p for p in result.papers}
    # retake student S900 sits CS101 and MTH101: must be in different slots
    assert by["CS101"].slot.slot_key != by["MTH101"].slot.slot_key
    # CS101 (143 students) is bigger than any one hall, so it is split over several
    assert len(by["CS101"].halls) > 1
    assert sum(seats for _, seats in by["CS101"].halls) == 143


def test_same_section_papers_never_share_a_slot():
    data = load_folder(DATA)
    result = build_exam_schedule(data)
    for section in ["BSAI-1A", "BSAI-1B", "BSDS-1A", "BSIT-1A"]:
        keys = [p.slot.slot_key for p in result.papers if section in p.sections]
        assert len(keys) == len(set(keys))


def test_too_few_slots_or_halls_gives_report_not_crash():
    data = load_folder(DATA)
    result = build_exam_schedule(data, slots=default_exam_slots(days=1, times=[("09:00", "12:00")]))
    assert len(result.unplaced) > 0 and result.check.passed
    assert len(result.unplaced) + len([p for p in result.papers if p.slot]) == len(result.papers)

    tiny = [Room("H1", "lecture", 20)]
    result = build_exam_schedule(data, halls=tiny)
    assert len(result.unplaced) > 0 and result.check.passed
    assert all(u.reason in ("no_room", "no_slot") for u in result.unplaced)


def test_exam_checker_catches_clashes():
    data = load_folder(DATA)
    result = build_exam_schedule(data)
    by = {p.course_id: p for p in result.papers}
    by["MTH101"].slot = by["CS101"].slot  # same section BSAI-1A AND retake student S900
    text = " | ".join(check_exams(result.papers, data.rooms, data.enrolment).violations)
    assert "Section BSAI-1A has two papers" in text and "Student S900" in text
