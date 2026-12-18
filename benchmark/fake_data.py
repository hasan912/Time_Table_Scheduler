"""Seeded fake data shaped like SMIU, for testing and the scalability benchmark."""

import io
import random

from scheduler.loader import LoadedData, load_data

PROGRAMS = ["BSAI", "BSDS", "BSIT"]
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"]
COURSES_PER_SECTION = 6
LECTURE_SLOTS_MORNING = 14  # see _slots_csv
LECTURE_SLOTS_EVENING = 10
LAB_SLOTS_MORNING = 3


def _slots_csv() -> str:
    """Weekly slots.

    Mon, Tue: four single morning slots.
    Wed, Thu, Fri: two single morning slots + one 3-hour lab block (13:00-16:00).
    Every day: two evening singles. Nothing overlaps in time.
    """
    lines = ["slot_id,day,shift,start,end,block_id"]
    for day in DAYS:
        lines.append(f"S1,{day},morning,09:00,10:30,")
        lines.append(f"S2,{day},morning,10:30,12:00,")
        if day in ("Mon", "Tue"):
            lines.append(f"S3,{day},morning,13:00,14:30,")
            lines.append(f"S4,{day},morning,14:30,16:00,")
        else:
            lines.append(f"S3,{day},morning,13:00,14:30,B1")
            lines.append(f"S4,{day},morning,14:30,16:00,B1")
        lines.append(f"S5,{day},evening,17:00,18:30,")
        lines.append(f"S6,{day},evening,18:30,20:00,")
    return "\n".join(lines) + "\n"


def generate(num_classes: int, seed: int = 42) -> LoadedData:
    """Build a consistent fake dataset with `num_classes` (course, section) classes.

    The same seed always gives the same data. Teachers and rooms scale with
    the size, because a fixed pool of 40 teachers or 20 rooms cannot cover
    hundreds of classes in one 5-day week.
    """
    rng = random.Random(seed)
    num_sections = -(-num_classes // COURSES_PER_SECTION)  # ceiling division

    # --- sections: round-robin over programs, then semesters, then letters A, B, C ... ---
    sections = []  # (program, letter, semester, students, shift)
    for i in range(num_sections):
        program = PROGRAMS[i % 3]
        semester = (i // 3) % 8 + 1
        letter = chr(ord("A") + i // 24)
        shift = "evening" if rng.random() < 0.15 else "morning"
        sections.append((program, letter, semester, rng.randint(25, 60), shift))

    # --- teachers: enough that nobody has more sessions than slots ---
    num_teachers = max(40, -(-num_classes * 19 // 80))
    teacher_names = [f"Teacher {t + 1}" for t in range(num_teachers)]
    load = [0] * num_teachers  # sessions per teacher
    lab_load = [0] * num_teachers  # lab sessions per teacher (only 3 lab blocks per week)
    max_load = 9

    # --- courses ---
    courses = []  # CSV rows
    lab_sessions = 0
    lecture_morning = 0
    lecture_evening = 0
    class_rows = []  # (course_id, section_id) for enrolment
    for program, letter, semester, students, shift in sections:
        section_sessions = 0
        for k in range(COURSES_PER_SECTION):
            if len(courses) >= num_classes:
                break
            course_id = f"{program}{semester}0{k + 1}"
            is_lab = (k == COURSES_PER_SECTION - 1 and shift == "morning" and rng.random() < 0.4)
            per_week = 1 if is_lab else rng.choice([2, 2, 1])
            # An evening section only has 10 slots a week: keep 1 slot free for each course still to come.
            courses_left = COURSES_PER_SECTION - k - 1
            if shift == "evening" and section_sessions + per_week + courses_left > LECTURE_SLOTS_EVENING:
                per_week = 1
            section_sessions += per_week
            best = _pick_teacher(course_id, per_week, is_lab, load, lab_load, max_load)
            load[best] += per_week
            if is_lab:
                lab_load[best] += 1
            kind = "lab" if is_lab else "lecture"
            hours = 3 if is_lab else 1.5
            courses.append(f"{course_id},{course_id} Course,{program},{semester},{letter},"
                           f"T{best + 1:03d},{per_week},{hours},{kind}")
            class_rows.append((course_id, f"{program}-{semester}{letter}"))
            if is_lab:
                lab_sessions += per_week
            elif shift == "morning":
                lecture_morning += per_week
            else:
                lecture_evening += per_week

    # --- rooms scaled to the number of sessions ---
    lecture_rooms = max(20, int(max(lecture_morning / LECTURE_SLOTS_MORNING,
                                    lecture_evening / LECTURE_SLOTS_EVENING) * 1.6) + 1)
    lab_rooms = max(6, int(lab_sessions / LAB_SLOTS_MORNING * 2.5) + 1)
    room_lines = ["room,type,capacity"]
    for r in range(lecture_rooms):
        room_lines.append(f"R{r + 1:03d},lecture,{[40, 50, 60, 70][r % 4]}")
    for r in range(lab_rooms):
        room_lines.append(f"LAB{r + 1:02d},lab,{[40, 50, 60, 60][r % 4]}")

    # --- a few retake students sitting in two classes ---
    enrol_lines = ["student_id,course_id,section"]
    for s in range(num_sections // 10):
        first = class_rows[rng.randrange(len(class_rows))]
        second = class_rows[rng.randrange(len(class_rows))]
        for course_id, section_id in (first, second):
            enrol_lines.append(f"STU{s + 1:03d},{course_id},{section_id}")

    programs_csv = "program,section,semester,students,shift\n" + "\n".join(
        f"{p},{letter},{sem},{n},{shift}" for p, letter, sem, n, shift in sections) + "\n"
    courses_csv = ("course_id,name,program,semester,section,teacher_id,sessions_per_week,hours,type\n"
                   + "\n".join(courses) + "\n")
    teachers_csv = "teacher_id,name\n" + "\n".join(
        f"T{t + 1:03d},{teacher_names[t]}" for t in range(num_teachers)) + "\n"

    return load_data(io.StringIO(programs_csv), io.StringIO(courses_csv), io.StringIO(teachers_csv),
                     io.StringIO("\n".join(room_lines) + "\n"), io.StringIO(_slots_csv()),
                     io.StringIO("\n".join(enrol_lines) + "\n"))


def _pick_teacher(course_id: str, per_week: int, is_lab: bool, load: list, lab_load: list,
                  max_load: int) -> int:
    """Pick a teacher for a class: prefer 3 'neighbour' teachers of this course, else anyone free."""
    count = len(load)
    base = (hash_text(course_id) * 3) % count
    order = [(base + step) % count for step in range(3)] + list(range(count))
    best = None
    for candidate in order:
        fits = load[candidate] + per_week <= max_load and (not is_lab or lab_load[candidate] < LAB_SLOTS_MORNING)
        if fits and (best is None or (candidate in order[:3] and load[candidate] < load[best])):
            best = candidate
            if candidate not in order[:3]:
                break
    if best is None:
        best = load.index(min(load))  # nobody fits: the loader will report it
    return best


def hash_text(text: str) -> int:
    """Small stable number from text (Python's hash() changes between runs)."""
    h = 0
    for ch in text:
        h = h * 31 + ord(ch)
    return h
