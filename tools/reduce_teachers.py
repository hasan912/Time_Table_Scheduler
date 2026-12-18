"""Share the teaching among fewer teachers, like a real university.

Usage:  python -I tools/reduce_teachers.py <data_folder> [number_of_teachers]

The old placeholder data gave every course its own teacher (about 230 teachers). In
reality a teacher teaches several courses (for example CN, DBMS and PF). This script
rewrites teachers.csv and the teacher_id column of courses.csv.

How: sections of one course (and its lab) form a "unit" of at most 4 sections, so one
teacher keeps the same course for a few sections. Units are handed out biggest first,
each to the teacher who has the fewest weekly hours so far, so the load stays even.
"""
import csv
import os
import sys

TEACHER_SECTIONS = 4  # a teacher takes at most this many sections of one course


def main(folder, count="90"):
    count = int(count)
    path = os.path.join(folder, "courses.csv")
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames
        rows = list(reader)

    shift_of = {}  # (program, semester, section) -> shift
    with open(os.path.join(folder, "programs.csv"), newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            shift_of[(r["program"], r["semester"], r["section"])] = r["shift"]

    # A unit = the same course (theory + its lab) in the same shift, up to 4 sections.
    groups = {}
    for r in rows:
        base = r["course_id"][:-2] if r["course_id"].endswith("-L") else r["course_id"]
        key = (base, shift_of[(r["program"], r["semester"], r["section"])])
        groups.setdefault(key, []).append(r)
    units = []
    for key in sorted(groups):
        sections = sorted({(r["program"], r["semester"], r["section"]) for r in groups[key]})
        for i in range(0, len(sections), TEACHER_SECTIONS):
            chunk = set(sections[i:i + TEACHER_SECTIONS])
            members = [r for r in groups[key] if (r["program"], r["semester"], r["section"]) in chunk]
            hours = sum(float(r["hours"]) * int(r["sessions_per_week"]) for r in members)
            units.append((hours, members))
    units.sort(key=lambda u: -u[0])  # biggest first gives the most even split

    load = [0.0] * count
    for hours, members in units:
        best = load.index(min(load))
        load[best] += hours
        for r in members:
            r["teacher_id"] = "T%03d" % (best + 1)

    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    with open(os.path.join(folder, "teachers.csv"), "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["teacher_id", "name"])
        for i in range(count):
            writer.writerow(["T%03d" % (i + 1), "Faculty %d" % (i + 1)])
    print(count, "teachers; weekly hours min %.0f, max %.0f" % (min(load), max(load)))


if __name__ == "__main__":
    main(*sys.argv[1:3])
