"""Turn the two FOIT PDFs into the six CSV files the scheduler reads.

Usage:  python -I tools/build_fall2026_csv.py <enrollment.pdf> <tentative.pdf> <out_folder> [days]

`days` is optional, e.g. Tue,Wed,Thu,Fri,Sat (default Mon,Tue,Wed,Thu,Fri). Days left out are off days.

What comes from the PDFs: sections, courses, theory/lab, credit hours, shift.
What the PDFs do NOT contain (so we use placeholders): teachers, rooms,
student counts, time slots. Edit those CSVs if you have real data.
"""
import csv
import os
import re
import sys

from pypdf import PdfReader

PROGRAM_OF = {"AI": "BSAI", "BDS": "BSDS", "CS": "BSCS", "CYB": "BSCY", "IT": "BSIT", "SE": "BSSE"}
ROMAN = {"0": 0, "I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8}
STUDENTS = 40            # placeholder class size
TEACHER_SECTIONS = 4     # one placeholder teacher covers at most this many sections of a course


def pdf_lines(path):
    """All text lines of a PDF."""
    lines = []
    for page in PdfReader(path).pages:
        lines.extend((page.extract_text() or "").splitlines())
    return lines


def norm(title):
    """Lower-case letters and digits only, so titles from the two PDFs can be compared."""
    return re.sub(r"[^a-z0-9]", "", title.lower())


def read_credit_hours(path):
    """From the tentative list: theory credit hours by (code, semester), by code, and by title."""
    by_code_sem, by_code, by_title = {}, {}, {}
    row = re.compile(r"([A-Z]{3})\s?(\d{3})\s+(BS[A-Z]{2})\s+((?:[IVX]+-\w+)(?:\s*[+&]\s*[IVX]+-\w+)*)\s+[MEW]\s+(.*?)\s*(\d\d):00\s*$")
    for line in pdf_lines(path):
        m = row.search(line)
        if not m or re.search(r"-\s*Lab", m.group(5)):
            continue
        code, hours = m.group(1) + m.group(2), int(m.group(6))
        by_code[code] = hours
        by_title[norm(m.group(5))] = hours
        for roman, _ in re.findall(r"([IVX]+)-(\w+)", m.group(4)):
            by_code_sem[(code, ROMAN[roman])] = hours
    return by_code_sem, by_code, by_title


def read_shifts(path):
    """From the tentative list: shift (morning/evening) of every (program, semester, section letter).

    A row like "BSAI VI-A + VI-B M" gives the shift to both VI-A and VI-B."""
    shifts = {}
    row = re.compile(r"(BS[A-Z]{2}|FOIT)\s+((?:[IVX0]+-\w+)(?:\s*[+&]\s*[IVX0]+-\w+)*)\s+([ME])\s")
    for line in pdf_lines(path):
        m = row.search(line)
        if not m:
            continue
        shift = "morning" if m.group(3) == "M" else "evening"
        for roman, letter in re.findall(r"([IVX0]+)-(\w+)", m.group(2)):
            shifts.setdefault((m.group(1), ROMAN[roman], letter), shift)   # first row wins
    return shifts


def shift_of_section(shifts, p, s, l):
    """Shift of a Fall 2026 section, taken from the tentative list (None if it is not listed there)."""
    if p == "DMT":
        return shifts.get(("BSDF", 0, l))
    if p == "FOIT":
        return shifts.get(("FOIT", 4, "All"))
    return shifts.get((p, s, l))


def guess_shift(shifts, p, s, l):
    """Shift for a section the tentative list does not mention: copy the nearest listed section
    of the same program and semester (by letter), else of the nearest semester of the same program."""
    for sem in sorted({k[1] for k in shifts if k[0] == p}, key=lambda x: abs(x - s)):
        letters = [k[2] for k in shifts if k[0] == p and k[1] == sem]
        if letters:
            near = min(letters, key=lambda x: (abs(ord(x[0]) - ord(l)), x))
            return shifts[(p, sem, near)], "%s %s-%s" % (p, sem, near)
    return None, None


def decode_section(token):
    """Class section text -> (program, semester, section letter), or None. AI2A, BDS2, CGP1, DMTA, ETHC..."""
    m = re.match(r"^([A-Z]+)(\d)([A-Z]?)$", token)
    if m and m.group(1) in PROGRAM_OF:
        return PROGRAM_OF[m.group(1)], int(m.group(2)), m.group(3) or "A"
    if token in ("CGP1", "CGP2"):
        return "BSDF", 1, "AB"[int(token[-1]) - 1]      # pre-medical Calculus classes
    if token in ("DMTA", "DMTB"):
        return "DMT", 1, token[-1]                      # pre-medical Mathematics-I (semester "0" in the PDF)
    if token == "ETHC":
        return "FOIT", 4, "A"                           # Ethics for all IT students
    return None


def read_offerings(path):
    """From the Fall 2026 list: rows of (program, semester, section, code, title, is_lab, class_no)."""
    rows = []
    row = re.compile(r"^\d+\s+(.+?)\s+([A-Z]{3})\s?(\d{3})\s+(\S+)\s+(\d+)$")
    for line in pdf_lines(path):
        m = row.match(line.strip())
        if not m:
            continue
        title, letters, digits, token, class_no = m.groups()
        where = decode_section(token)
        if where is None:
            print("UNKNOWN SECTION", line)
            continue
        is_lab = bool(re.search(r"\(P\)|-\s*P$|-\s*Lab$", title))
        title = re.sub(r"\s*(\(P\)|-\s*P|-\s*Lab)$", "", title).strip()
        rows.append((where[0], where[1], where[2], letters + digits, title, is_lab, class_no))
    return rows


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def build_slots(days="Mon,Tue,Wed,Thu,Fri"):
    """Placeholder week: 1-hour slots, no double slots, only on the working `days` (others are off days).

    Morning 09:00-17:00 with a 12:00-13:00 break, evening 17:00-22:00.
    """
    slots = []
    morning = [("09:00", "10:00"), ("10:00", "11:00"), ("11:00", "12:00"),
               ("13:00", "14:00"), ("14:00", "15:00"), ("15:00", "16:00"), ("16:00", "17:00")]
    evening = [("%02d:00" % h, "%02d:00" % (h + 1)) for h in range(17, 22)]
    for day in [d.strip() for d in days.split(",") if d.strip()]:
        for i, (a, b) in enumerate(morning):
            slots.append(("S%d" % (i + 1), day, "morning", a, b, ""))
        for i, (a, b) in enumerate(evening):
            slots.append(("E%d" % (i + 1), day, "evening", a, b, ""))
    return slots


def main(enrol_pdf, tent_pdf, out, days="Mon,Tue,Wed,Thu,Fri"):
    os.makedirs(out, exist_ok=True)
    by_code_sem, by_code, by_title = read_credit_hours(tent_pdf)
    guessed = set()
    offerings = read_offerings(enrol_pdf)

    sections = sorted({(p, s, l) for p, s, l, _, _, _, _ in offerings})
    shifts = read_shifts(tent_pdf)
    programs = []
    for p, s, l in sections:
        shift = shift_of_section(shifts, p, s, l)
        if shift is None:       # not in the tentative list: copy a sibling section and say so
            shift, like = guess_shift(shifts, p, s, l)
            print("GUESSED shift for %s-%d%s = %s (copied from %s)" % (p, s, l, shift, like))
        programs.append((p, l, s, STUDENTS, shift))
    shift_of = {(p, s, l): sh for p, l, s, _, sh in programs}

    # Courses. Weekly class time = credit hours, held as ONE continuous block on one day:
    # a 3-credit course is a single 3-hour class, a 2-credit course one 2-hour class, a lab one 1-hour class.
    # So sessions_per_week = 1 and hours = credit hours (the scheduler turns hours into back-to-back 1-hour slots).
    courses = []
    for p, s, l, code, title, is_lab, class_no in offerings:
        if is_lab:
            courses.append([code + "-L", title + " (Lab)", p, s, l, "", 1, 1, "lab", class_no])
        else:
            credit = by_code_sem.get((code, s)) or by_code.get(code) or by_title.get(norm(title))
            if credit is None:
                guessed.add(code + " " + title)
                credit = 3
            courses.append([code, title, p, s, l, "", 1, credit, "lecture", class_no])
    if guessed:
        print("Credit hours not in the tentative PDF (assumed 3):", sorted(guessed))

    # Placeholder teachers: group sections of the same course + kind + shift, TEACHER_SECTIONS per teacher.
    groups = {}
    for c in courses:
        key = (c[0], shift_of[(c[2], c[3], c[4])])
        groups.setdefault(key, []).append(c)
    teachers = []
    for key in sorted(groups):
        for i, c in enumerate(groups[key]):
            if i % TEACHER_SECTIONS == 0:
                tid = "T%03d" % (len(teachers) + 1)
                teachers.append((tid, "Faculty %s %s #%d" % (key[0], key[1][:1].upper(), i // TEACHER_SECTIONS + 1)))
            c[5] = tid

    # Room counts told by the university: about 100 classrooms and 25 labs (capacities are placeholders).
    rooms = [("R%03d" % i, "lecture", 60) for i in range(1, 101)] + [("LAB%02d" % i, "lab", 45) for i in range(1, 26)]

    slots = build_slots(days)
    write_csv(os.path.join(out, "programs.csv"), ["program", "section", "semester", "students", "shift"], programs)
    write_csv(os.path.join(out, "courses.csv"),
              ["course_id", "name", "program", "semester", "section", "teacher_id", "sessions_per_week", "hours", "type", "class_no"], courses)
    write_csv(os.path.join(out, "teachers.csv"), ["teacher_id", "name"], teachers)
    write_csv(os.path.join(out, "rooms.csv"), ["room", "type", "capacity"], rooms)
    write_csv(os.path.join(out, "slots.csv"), ["slot_id", "day", "shift", "start", "end", "block_id"], slots)
    write_csv(os.path.join(out, "enrolment.csv"), ["student_id", "course_id", "section"], [])
    print(len(programs), "sections,", len(courses), "course rows,", len(teachers), "teachers")


if __name__ == "__main__":
    main(*sys.argv[1:5])
