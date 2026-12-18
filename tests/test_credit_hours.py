"""Weekly class time must equal credit hours: 3-credit = 3 x 1h, 2-credit = 2 x 1h, 1-credit lab = 1 x 1h."""

from scheduler.loader import load_folder
from scheduler.pipeline import run_pipeline


def _write(folder, name, text):
    (folder / name).write_text(text.strip() + "\n", encoding="utf-8")


def test_hours_follow_credit_hours(tmp_path):
    _write(tmp_path, "programs.csv", "program,section,semester,students,shift\nBSAI,A,3,40,morning")
    _write(tmp_path, "teachers.csv", "teacher_id,name\nT1,A\nT2,B\nT3,C")
    _write(tmp_path, "rooms.csv", "room,type,capacity\nR1,lecture,50\nL1,lab,50")
    _write(tmp_path, "courses.csv",
           "course_id,name,program,semester,section,teacher_id,sessions_per_week,hours,type\n"
           "C3,Three,BSAI,3,A,T1,3,1,lecture\nC2,Two,BSAI,3,A,T2,2,1,lecture\nC2L,Two Lab,BSAI,3,A,T3,1,1,lab")
    rows = ["slot_id,day,shift,start,end,block_id"]
    for day in ["Mon", "Tue", "Wed"]:
        rows += [f"S{i},{day},morning,{8 + i}:00,{9 + i}:00," for i in range(1, 3)]
    _write(tmp_path, "slots.csv", "\n".join(rows).replace(",8:", ",08:").replace(",9:", ",09:"))
    _write(tmp_path, "enrolment.csv", "student_id,course_id,section")

    data = load_folder(str(tmp_path))
    result = run_pipeline(data)
    assert result.check.passed and not result.unplaced
    per_course = {}
    for s in data.sessions:
        per_course[s.course_id] = per_course.get(s.course_id, 0) + 1
        assert s.slot.end > s.slot.start and not s.slot.is_double  # one-hour single slot
    assert per_course == {"C3": 3, "C2": 2, "C2L": 1}
