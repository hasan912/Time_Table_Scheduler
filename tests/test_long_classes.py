"""Classes longer than one slot: a 3-credit course is ONE block of 3 back-to-back slots."""

import io

from scheduler.checker import check_timetable
from scheduler.loader import load_data
from scheduler.pipeline import run_pipeline

SLOTS = "slot_id,day,shift,start,end,block_id\n" + "".join(
    f"S{i},{d},morning,{h:02d}:00,{h + 1:02d}:00,\n"
    for d in ("Mon", "Tue") for i, h in enumerate([8, 9, 10, 11, 13, 14, 15], 1))
PROGRAMS = "program,section,semester,students,shift\nBSAI,A,3,40,morning\n"
COURSES = ("course_id,name,program,semester,section,teacher_id,sessions_per_week,hours,type\n"
           "DS,Data Structures,BSAI,3,A,T1,1,3,lecture\n"
           "AI,Artificial Intelligence,BSAI,3,A,T1,1,2,lecture\n"
           "DS-L,DS Lab,BSAI,3,A,T2,1,1,lab\n")
TEACHERS = "teacher_id,name\nT1,One\nT2,Two\n"
ROOMS = "room,type,capacity\nR1,lecture,50\nL1,lab,50\n"


def _run():
    data = load_data(io.StringIO(PROGRAMS), io.StringIO(COURSES), io.StringIO(TEACHERS),
                     io.StringIO(ROOMS), io.StringIO(SLOTS))
    return data, run_pipeline(data)


def test_span_follows_credit_hours():
    data, _ = _run()
    assert {s.course_id: s.span for s in data.sessions} == {"DS": 3, "AI": 2, "DS-L": 1}


def test_long_class_is_one_block_on_one_day_without_break():
    data, result = _run()
    assert result.check.passed and not result.unplaced
    ds = [s for s in data.sessions if s.course_id == "DS"][0]
    assert ds.slot.end[:2] == str(int(ds.slot.start[:2]) + 3).zfill(2)  # 3 hours long
    assert not (ds.slot.start < "13:00" < ds.slot.end)  # never crosses the lunch break


def test_checker_catches_overlap_of_long_classes():
    data, _ = _run()
    ds = [s for s in data.sessions if s.course_id == "DS"][0]
    ai = [s for s in data.sessions if s.course_id == "AI"][0]
    ai.slot = ds.slot  # same teacher and section, overlapping time
    assert not check_timetable(data.sessions, data.rooms).passed


def test_class_longer_than_any_free_run_is_rejected():
    import pytest
    from scheduler.loader import ValidationError
    bad = COURSES.replace("DS,Data Structures,BSAI,3,A,T1,1,3", "DS,Data Structures,BSAI,3,A,T1,1,6")
    with pytest.raises(ValidationError):
        load_data(io.StringIO(PROGRAMS), io.StringIO(bad), io.StringIO(TEACHERS),
                  io.StringIO(ROOMS), io.StringIO(SLOTS))
