# Smart Timetable Scheduler

Generates a clash-free class timetable and exam schedule for a university
(programs, sections, shared teachers, limited rooms) and exports a PDF timetable
for every section, program, teacher and room.

This is a Data Structures course project. `HashTable`, `Graph`, `MaxHeap` and
`Queue` are implemented by hand in `structures/` and used by the whole scheduler core.

## How to run

    pip install -r requirements.txt
    python -m pytest                 # all tests
    python -m streamlit run app.py   # the app
    python -m benchmark.scalability  # benchmark -> benchmark/results.csv + scalability.png

In the app: **Data** (load sample / upload / fake data) -> **Generate** -> **View** /
**Check** -> **Exam** -> **Export**. **Scalability** runs the benchmark.

## Datasets

| folder | what it is |
|---|---|
| `data_fall2026/` | The real Fall 2026 problem: 87 sections, 610 sessions, 90 placeholder teachers, 100 lecture rooms + 25 labs. Upload its 6 CSVs on the Data page. |
| `data/` | Small sample (12 sessions) with the same timing model; the "Sample files" button loads it. |
| `tests/fixtures/block_data/` | Old 1.5-hour sample with double-slot lab blocks, kept so the block logic stays tested. |

Timing model (Fall 2026): Mon-Sat, 1-hour slots. Morning 09:00-17:00 and evening 17:00-22:00, with
a 12:00-13:00 break in the morning. A 3-credit course is one 3-hour class (three back-to-back
1-hour slots that never span the break), a 2-credit course is 2 hours, a lab is 1 hour.
`teachers.csv` and rooms are placeholders (the PDFs have none); replace them with real data.

## The idea

1. **Sessions.** Each course row with `sessions_per_week = 2` becomes 2 `Session` objects.
2. **Conflict graph.** A node is a session. Two sessions are joined by an edge if they share a
   section, a teacher or a (retake) student. Edges are built by *grouping* (a `HashTable` from
   section/teacher/student to the session ids), not by comparing all pairs.
3. **Colouring = slot assignment.** DSatur-style greedy colouring: a `MaxHeap` always gives the
   most constrained session next (highest saturation = most distinct slots already used by its
   neighbours, then highest degree). It takes the lowest free slot of the right shift and kind
   (labs use double slots, lectures single slots; with plain 1-hour slots a class of `hours` hours
   needs that many consecutive slots). Among the free slots it prefers the one with the smallest
   soft-preference penalty (see Known limits). Heap entries are updated by *lazy deletion*:
   push a fresh entry, skip stale ones on pop. Sessions with no free slot go to a `Queue`.
4. **Backtracking repair** (bounded). For a stuck session, find the neighbours blocking each slot
   and try to move them to other free slots. If one blocker cannot move, every move already made
   is undone and the next slot is tried. Limited by `MAX_ATTEMPTS` (default 1000) and by depth
   (a blocker may only move into a slot that is already free for it).
5. **Rooms.** Slot by slot, biggest class first, each takes the smallest free room that fits and
   matches its type. A session with no room is retried once in another slot, else reported.
6. **Checker.** Written separately from the scheduler: it never touches the graph. It re-checks
   section, teacher, room and student clashes, capacity, room type, shift and slot kind.
7. **Report.** Every unplaced session is listed with a reason (`no_slot`, `no_room`,
   `teacher_overloaded`) and a suggestion. Nothing is dropped silently.
8. **Exams.** Same engine on a different graph: a node is one paper per course; an edge means
   a shared section or retake student. Colours are exam slots; big papers are split over several halls.
9. **Workload.** `scheduler/workload.py` totals each teacher's sessions, hours, courses, sections
   and busiest day; the Data and Generate pages show it so overload is visible early.
10. **PDFs** (reportlab). The checker runs first; if it fails, nothing is exported.

## Layout

    structures/  hash_table.py graph.py max_heap.py queue.py   (our own data structures)
    models/      Slot, Session, Section, Teacher, Room
    scheduler/   loader, conflict_graph, coloring, preferences, backtracking, room_allocator,
                 checker, report, exam_scheduler, workload, pipeline
    tools/       build_fall2026_csv.py (PDFs -> CSVs), reduce_teachers.py (share teaching among N teachers)
    export/      pdf_builder, export_all, zip_output
    benchmark/   fake_data, scalability
    data/        sample CSVs        tests/   pytest        app.py   Streamlit

## Data formats (CSV, whitespace is stripped, all errors are reported together)

| file | columns |
|---|---|
| programs.csv | program, section, semester (1-8), students (>0), shift (morning/evening) |
| courses.csv | course_id, name, program, semester, section, teacher_id, sessions_per_week, hours (class length in hours; 1 / 2 / 3), type |
| teachers.csv | teacher_id, name |
| rooms.csv | room, type (lecture/lab), capacity |
| slots.csv | slot_id, day, shift, start, end, block_id |
| enrolment.csv (optional) | student_id, course_id, section (e.g. BSAI-1B) |

Section ID is `{program}-{semester}{section}`, e.g. `BSDS-3A`. In `slots.csv`, two rows with the same
`block_id` on the same day merge into one **double slot** (used by labs). Slots must not overlap in time.

## Complexity

| Step | Complexity |
|---|---|
| Conflict graph via groups | O(sum of group_size^2) |
| DSatur with lazy MaxHeap | about O((V + E) log V) |
| Room allocation | O(V log V + V x R) |
| Checker | O(V) hash lookups (plus small per-student groups) |
| HashTable put/get | O(1) average |
| MaxHeap push/pop | O(log n) |

## Benchmark (seed 42, generated by `python -m benchmark.scalability`)

| classes | sessions | edges | total time | slots used | unplaced | clashes |
|---|---|---|---|---|---|---|
| 50 | 85 | 421 | 0.03 s | 22 | 0 | 0 |
| 100 | 157 | 885 | 0.05 s | 23 | 0 | 0 |
| 200 | 323 | 2281 | 0.13 s | 24 | 0 | 0 |
| 400 | 638 | 4491 | 0.35 s | 25 | 0 | 0 |
| 800 | 1299 | 9423 | 0.67 s | 25 | 0 | 0 |

Chart: `benchmark/scalability.png`. (Times vary by machine.)

## Known limits

- Timetabling is NP-hard. The result is a valid timetable, not a proven minimum number of slots.
- Soft preferences are implemented in `scheduler/preferences.py` as a *penalty* used to choose
  between slots that are already free: same course on different days, avoid Friday prayer
  (12:30-14:00), few gaps in a section's day, teachers' classes packed on fewer days (more days
  off), and at most 2 exams per section per day. They are best effort, never a guarantee:
  a soft rule never blocks a placement, so it can be broken when slots are tight. The Generate
  and Exam pages show how often each one was broken. Gaps and exam load are not optimised globally.
- If rooms, teachers or slots are too few, no clash-free timetable exists; the system reports the shortfall.
- The fake benchmark data scales teachers and rooms with size (a fixed pool of 40 teachers and 20 rooms
  cannot cover hundreds of classes in one 5-day week).
- Exams treat each course as one paper for all its sections. Exam halls default to all rooms.
- Teachers: `data_fall2026/` uses 90 placeholder teachers, each teaching several courses and sections
  (made by `python -I tools/reduce_teachers.py data_fall2026 90`). A shared teacher can never be in
  two classes at once; the Data and Generate pages show every teacher's weekly hours and busiest day.
  There is no hard cap on a teacher's hours: overload shows up as `teacher_overloaded` in the report.
- A timetable is only as correct as its input data.
