import os
import shutil

import pytest

from scheduler.loader import ValidationError, load_folder

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "block_data")


def load_edited(tmp_path, edits):
    """Copy the sample data, apply (file, old, new) text edits, then load it."""
    folder = str(tmp_path / "d")
    shutil.copytree(DATA, folder)
    for name, old, new in edits:
        path = os.path.join(folder, name)
        text = open(path, encoding="utf-8").read()
        assert old in text
        open(path, "w", encoding="utf-8").write(text.replace(old, new))
    return load_folder(folder)


def errors_of(tmp_path, edits):
    with pytest.raises(ValidationError) as info:
        load_edited(tmp_path, edits)
    return " | ".join(info.value.errors)


def test_sample_loads():
    data = load_folder(DATA)
    assert len(data.sessions) == 20
    assert len(data.teachers) == 6
    assert len(data.rooms) == 5
    assert len(data.sections) == 4
    assert len(data.enrolment) == 4
    assert [s.session_id for s in data.sessions] == list(range(20))


def test_slots_single_and_double():
    data = load_folder(DATA)
    assert len(data.slots) == 25  # 10 morning singles + 5 doubles + 10 evening singles
    double = data.slots.get("Mon-B1")
    assert double.is_double and double.start == "13:00" and double.end == "16:00"
    assert len(data.slots_for("morning", "lecture")) == 10
    assert len(data.slots_for("morning", "lab")) == 5
    assert len(data.slots_for("evening", "lab")) == 0


def test_session_inherits_section_data():
    data = load_folder(DATA)
    lab = [s for s in data.sessions if s.kind == "lab"][0]
    assert lab.hours == 3 and lab.section == "BSAI-1A" and lab.students == 40
    evening = [s for s in data.sessions if s.section == "BSIT-1A"]
    assert all(s.shift == "evening" for s in evening)


def test_unknown_teacher(tmp_path):
    assert "unknown teacher_id 'T99'" in errors_of(tmp_path, [("courses.csv", "BSAI,1,A,T03", "BSAI,1,A,T99")])


def test_unknown_section(tmp_path):
    assert "BSAI-1Z is not in programs.csv" in errors_of(tmp_path, [("courses.csv", "BSAI,1,A,T02", "BSAI,1,Z,T02")])


def test_hours_must_be_positive(tmp_path):
    assert "hours must be a number above 0" in errors_of(
        tmp_path, [("courses.csv", "BSAI,1,A,T04,1,3,lab", "BSAI,1,A,T04,1,0,lab")])


def test_duplicate_ids(tmp_path):
    text = errors_of(tmp_path, [("teachers.csv", "T02,Sana Malik", "T01,Sana Malik")])
    assert "duplicate teacher_id T01" in text


def test_no_lab_room(tmp_path):
    text = errors_of(tmp_path, [("rooms.csv", "LAB1,lab,40", "LAB1,lecture,40"), ("rooms.csv", "LAB2,lab,25", "LAB2,lecture,25")])
    assert "no lab room" in text


def test_room_too_small(tmp_path):
    assert "No lecture room fits" in errors_of(tmp_path, [("programs.csv", "BSAI,A,1,40", "BSAI,A,1,500")])


def test_too_many_sessions_for_slots(tmp_path):
    text = errors_of(tmp_path, [("courses.csv", "BSDS,1,A,T05,2", "BSDS,1,A,T05,20")])
    assert "Section BSDS-1A needs" in text and "Teacher T05" in text


def test_bad_enrolment(tmp_path):
    assert "is not taught in section" in errors_of(tmp_path, [("enrolment.csv", "S901,STA101,BSDS-1A", "S901,STA101,BSAI-1A")])


def test_all_errors_reported_together(tmp_path):
    text = errors_of(tmp_path, [
        ("courses.csv", "BSAI,1,A,T03", "BSAI,1,A,T99"),
        ("courses.csv", "BSAI,1,A,T02", "BSAI,1,Z,T02"),
        ("teachers.csv", "T02,Sana Malik", "T01,Sana Malik"),
        ("rooms.csv", "R101,lecture,50", "R101,bogus,50"),
    ])
    for part in ["T99", "BSAI-1Z", "duplicate teacher_id", "room type"]:
        assert part in text


def test_broken_block_and_missing_column(tmp_path):
    text = errors_of(tmp_path, [("slots.csv", "S4,Mon,morning,14:30,16:00,B1", "S4,Mon,morning,14:30,16:00,B9")])
    assert "must have exactly 2 slots" in text
    with pytest.raises(ValidationError) as info:
        load_edited(tmp_path / "x", [("rooms.csv", "capacity", "cap")])
    assert "missing column" in str(info.value)
