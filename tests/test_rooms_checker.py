import os

from models.room import Room
from models.slot import Slot
from scheduler.checker import check_timetable
from scheduler.coloring import apply_assignment, color_sessions
from scheduler.conflict_graph import build_conflict_graph
from scheduler.loader import ValidationError, load_folder
from scheduler.report import build_report
from scheduler.room_allocator import allocate_rooms
from structures.hash_table import HashTable
from tests.test_coloring import singles
from tests.test_conflict_graph import make

import pytest

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "block_data")


def room_table(*rooms):
    table = HashTable()
    for r in rooms:
        table.put(r.room, r)
    return table


def schedule_sample():
    data = load_folder(DATA)
    graph = build_conflict_graph(data.sessions, data.enrolment)
    assignment, stuck = color_sessions(data.sessions, graph, data.slot_list)
    apply_assignment(data.sessions, assignment)
    unplaced = allocate_rooms(data.sessions, data.rooms, graph, data.slot_list)
    return data, graph, unplaced


def test_sample_is_clash_free():
    data, _, unplaced = schedule_sample()
    assert unplaced == []
    result = check_timetable(data.sessions, data.rooms, data.enrolment)
    assert result.passed, result.violations


def test_room_capacity_type_and_best_fit():
    data, _, _ = schedule_sample()
    for s in data.sessions:
        room = data.rooms.get(s.room)
        assert room.capacity >= s.students and room.type == s.kind
    lab = [s for s in data.sessions if s.kind == "lab" and s.section == "BSAI-1A"][0]
    assert lab.room == "LAB1"  # 40 students: LAB2 (25) is too small


def test_parallel_sessions_move_to_other_slot_when_rooms_run_out():
    # 3 unrelated sessions all colour to slot 1, but only one room exists.
    sessions = [make(i, "SEC-" + str(i), "T" + str(i)) for i in range(3)]
    graph = build_conflict_graph(sessions)
    slots = singles(3)
    assignment, _ = color_sessions(sessions, graph, slots)
    apply_assignment(sessions, assignment)
    unplaced = allocate_rooms(sessions, room_table(Room("R1", "lecture", 50)), graph, slots)
    assert unplaced == []
    assert len({s.slot.slot_key for s in sessions}) == 3
    assert check_timetable(sessions, room_table(Room("R1", "lecture", 50))).passed


def test_infeasible_rooms_give_report_not_crash():
    sessions = [make(i, "SEC-" + str(i), "T" + str(i)) for i in range(3)]
    graph = build_conflict_graph(sessions)
    slots = singles(1)  # one slot, one room: only one session can fit
    rooms = room_table(Room("R1", "lecture", 50))
    assignment, _ = color_sessions(sessions, graph, slots)
    apply_assignment(sessions, assignment)
    unplaced = allocate_rooms(sessions, rooms, graph, slots)
    assert len(unplaced) == 2
    assert all(u.reason == "no_room" and u.session.slot is None for u in unplaced)
    rows = build_report(unplaced, rooms)
    assert len(rows) == 2 and "add 1 lecture room" in rows[0].suggestion
    assert check_timetable(sessions, rooms).passed  # what remains is still valid


def test_checker_catches_teacher_clash():
    data, _, _ = schedule_sample()
    t01 = [s for s in data.sessions if s.teacher_id == "T01" and s.shift == "morning"]
    t01[1].slot = t01[0].slot
    result = check_timetable(data.sessions, data.rooms, data.enrolment)
    assert not result.passed
    assert any("Teacher T01 has two sessions" in v for v in result.violations)


def test_checker_catches_room_clash_and_capacity():
    data, _, _ = schedule_sample()
    a, b = [s for s in data.sessions if s.kind == "lecture" and s.shift == "morning"][:2]
    b.slot, b.room = a.slot, a.room
    text = " | ".join(check_timetable(data.sessions, data.rooms).violations)
    assert "Room " + a.room + " is used twice" in text

    data, _, _ = schedule_sample()
    big = [s for s in data.sessions if s.students == 40 and s.kind == "lecture"][0]
    big.room = "R103"  # capacity 30
    text = " | ".join(check_timetable(data.sessions, data.rooms).violations)
    assert "too small" in text


def test_checker_catches_wrong_slot_kind_and_retake_clash():
    data, _, _ = schedule_sample()
    lab = [s for s in data.sessions if s.kind == "lab"][0]
    lecture = [s for s in data.sessions if s.kind == "lecture" and s.shift == "morning"][0]
    lab.slot = lecture.slot
    assert any("not in a double slot" in v for v in check_timetable(data.sessions, data.rooms).violations)

    data, _, _ = schedule_sample()
    # Student S900 takes CS101 in BSAI-1B and MTH101 in BSAI-1A: force them together.
    cs = [s for s in data.sessions if s.course_id == "CS101" and s.section == "BSAI-1B"][0]
    mth = [s for s in data.sessions if s.course_id == "MTH101" and s.section == "BSAI-1A"][0]
    cs.slot = mth.slot
    cs.room = "R103"
    text = " | ".join(check_timetable(data.sessions, data.rooms, data.enrolment).violations)
    assert "Student S900" in text


def test_overlapping_slots_rejected(tmp_path):
    import shutil
    folder = str(tmp_path / "d")
    shutil.copytree(DATA, folder)
    path = os.path.join(folder, "slots.csv")
    text = open(path).read().replace("S2,Mon,morning,10:30,12:00,", "S2,Mon,morning,10:00,12:00,")
    open(path, "w").write(text)
    from scheduler.loader import load_folder as lf
    with pytest.raises(ValidationError) as info:
        lf(folder)
    assert "overlaps" in str(info.value)
