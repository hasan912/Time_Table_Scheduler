# Smart Timetable Scheduler: Project Spec for Claude Code

> Put this file in the project root as `CLAUDE.md`. Claude Code reads it automatically at the start of every session. Work through the milestones in Section 13 one at a time and do not skip ahead.

## 1. What We Are Building

A Python application that generates a **clash-free class timetable and exam schedule** for a university with several programs (BSAI, BSDS, BSIT), many sections and semesters, shared teachers and limited rooms, and then exports **a separate PDF timetable for every section, program and teacher**.

Target scale: **about 400 classes** (roughly 400 to 800 weekly sessions), with a benchmark that shows it still works at 800 classes.

This is a **university Data Structures course project**. The grade depends on showing that the core data structures and algorithms were implemented by hand and understood. That shapes every rule below.

## 2. Hard Rules (Read First)

1. **Implement these data structures ourselves** in `structures/`: `Graph` (adjacency list), `HashTable` (chaining), `MaxHeap`, `Queue`. Do **not** use `heapq`, `queue`, `collections.deque`, `networkx`, or a plain `dict` as a replacement for `HashTable` **inside the scheduler core**.
2. Built-in `list` is allowed as the underlying array storage inside our classes. Python `set` is allowed for the `visited` and `used_slots` bookkeeping inside algorithms, but the main structures above must be ours.
3. `pandas` is allowed **only** to read CSV files and to display tables in Streamlit. `reportlab` is allowed for PDFs. `matplotlib` is allowed for the benchmark chart.
4. **Keep the code simple and readable.** The student must be able to explain every line in a viva. Prefer clear loops over clever one-liners. Add a short docstring to every class and function, and a plain-English comment above any non-obvious step. No metaclasses, no heavy decorators, no unnecessary abstraction.
5. **Never produce a silently wrong timetable.** If sessions cannot be placed, report them with reasons. Never drop them quietly.
6. The final **checker** must be written independently of the scheduler (it must not reuse the conflict graph), so it can truly verify the result.
7. Use type hints and `dataclasses` for models. Python 3.10+.
8. After every milestone: run the tests, fix failures, and summarise what was done and what to review. Do not start the next milestone until the user says so.
9. Write tests as you go (`pytest`). Do not mark a milestone complete with failing tests.
10. Explain design choices briefly in your replies. The student is learning graph coloring, heaps and backtracking as they build.

## 3. Tech Stack

| Purpose | Tool |
|---|---|
| Language | Python 3.10+ |
| UI | Streamlit |
| CSV reading, table display | pandas |
| PDF generation | reportlab |
| Benchmark chart | matplotlib |
| Tests | pytest |

```
pip install streamlit pandas reportlab matplotlib pytest
```

## 4. Repository Layout

```
timetable_scheduler/
|-- CLAUDE.md
|-- README.md
|-- requirements.txt
|-- app.py                      # Streamlit entry point
|-- data/                       # sample CSV input
|   |-- programs.csv
|   |-- courses.csv
|   |-- teachers.csv
|   |-- rooms.csv
|   |-- slots.csv
|   `-- enrolment.csv
|-- structures/
|   |-- __init__.py
|   |-- hash_table.py
|   |-- graph.py
|   |-- max_heap.py
|   `-- queue.py
|-- models/
|   |-- __init__.py
|   |-- session.py
|   |-- teacher.py
|   |-- room.py
|   `-- slot.py
|-- scheduler/
|   |-- __init__.py
|   |-- loader.py               # read + validate CSV, build Session objects
|   |-- conflict_graph.py       # build the conflict graph
|   |-- coloring.py             # DSatur-style greedy coloring using MaxHeap
|   |-- backtracking.py         # repair for stuck sessions (bounded)
|   |-- room_allocator.py       # best-fit rooms per slot
|   |-- exam_scheduler.py       # exam variant
|   |-- checker.py              # independent verification
|   `-- report.py               # unplaced-session report
|-- export/
|   |-- __init__.py
|   |-- pdf_builder.py          # one grid -> one PDF
|   |-- export_all.py           # all sections / programs / teachers / rooms / master
|   `-- zip_output.py
|-- benchmark/
|   |-- fake_data.py            # seeded generator for N classes
|   `-- scalability.py
|-- tests/
`-- output/
    `-- pdfs/
```

## 5. Input Data (CSV Schemas)

All input is CSV. IDs are strings. Whitespace is stripped. Validation errors must be collected and shown together, not one at a time.

**`programs.csv`**: one row per section.

| column | example | notes |
|---|---|---|
| program | BSDS | |
| section | A | |
| semester | 3 | integer 1 to 8 |
| students | 42 | integer > 0 |
| shift | morning | `morning` or `evening` |

Section ID = `{program}-{semester}{section}`, for example `BSDS-3A`.

**`courses.csv`**: one row per (course, section).

| column | example | notes |
|---|---|---|
| course_id | CS201 | |
| name | Data Structures | |
| program | BSDS | |
| semester | 3 | |
| section | A | |
| teacher_id | T05 | must exist in teachers.csv |
| sessions_per_week | 2 | integer >= 1 |
| hours | 1.5 | 1.5 for a lecture slot, 3 for a lab block |
| type | lecture | `lecture` or `lab` |

A teacher who teaches the same course to several sections (for example PF taught to BSAI-1A, BSAI-1B, BSDS-1A, BSIT-1A) simply appears in several rows with the same `teacher_id`. This is the **shared teacher** case and must never produce overlapping sessions.

**`teachers.csv`**: `teacher_id, name`

**`rooms.csv`**: `room, type, capacity` where type is `lecture` or `lab`.

**`slots.csv`**: `slot_id, day, shift, start, end, block_id`

- Example row: `S1, Mon, morning, 09:00, 10:30, `
- Morning shift runs 9:00 to 16:00, evening shift runs 17:00 to 21:00. Lunch/prayer gap 12:00 to 13:00 in the morning shift.
- Days: Mon to Fri by default (configurable).
- Lab blocks span two consecutive slots. A `block_id` value (for example `B1`) groups two consecutive slots into one **double slot**. Lab sessions are only assigned to double slots, and lecture sessions only to single slots. Keep the logic simple: treat each double slot as one assignable unit with its own `slot_key`.

**`enrolment.csv`** (optional): `student_id, course_id, section`. Used for retake and elective students who sit in more than one section. Each such student creates conflict edges between all their sessions.

## 6. Models

```python
@dataclass
class Slot:
    slot_key: str     # unique, e.g. "Mon-S1" or "Mon-B1" for a double slot
    day: str
    shift: str        # "morning" | "evening"
    start: str
    end: str
    is_double: bool

@dataclass
class Session:
    session_id: int
    course_id: str
    course_name: str
    section: str       # e.g. "BSDS-3A"
    program: str
    semester: int
    teacher_id: str
    hours: float
    kind: str          # "lecture" | "lab"
    students: int
    shift: str         # inherited from the section
    slot: Slot | None = None
    room: str | None = None
```

A course with `sessions_per_week = 2` becomes 2 `Session` objects. Sessions of the same course and section are linked by the same section, so they already conflict with each other and land on different slots. A soft preference is that they fall on **different days**.

## 7. Data Structure Specifications (Ours)

All live in `structures/`. Keep method names exactly as below, so tests and other modules stay consistent.

**`HashTable`** (separate chaining)
- `__init__(size=101)`; resizes (rehash) when load factor > 0.75
- `put(key, value)`, `get(key, default=None)`, `contains(key)`, `remove(key)`, `keys()`, `values()`, `items()`, `__len__()`
- Keys are strings or ints. String hash: simple polynomial rolling hash (for example `h = h * 31 + ord(c)`), then `% size`. Do not call Python's built-in `hash()`.
- Average O(1) for put/get/remove.

**`Graph`** (undirected, adjacency list, nodes are ints)
- `add_node(n)`, `add_edge(a, b)` (ignore self-loops and duplicates), `neighbors(n)`, `degree(n)`, `nodes()`, `edge_count()`
- Adjacency list is stored inside our `HashTable` mapping node -> list of neighbours.

**`MaxHeap`** (array-backed binary heap)
- Items are `(priority, tiebreak, value)` tuples compared in that order.
- `push(item)`, `pop()`, `peek()`, `is_empty()`, `__len__()`
- Used with **lazy deletion** for DSatur: when a node's priority changes, push a new entry; on `pop()`, skip entries whose node is already colored or whose stored priority is stale.

**`Queue`** (linked list or circular array)
- `enqueue(x)`, `dequeue()`, `peek()`, `is_empty()`, `__len__()`
- Used for sessions that could not be placed on the first pass, and for retry order.

Each structure needs unit tests (including edge cases: empty pop, duplicate keys, rehash).

## 8. Core Algorithm Specification

### 8.1 Build sessions
`loader.py` reads the CSVs, validates, and returns a list of `Session` objects plus lookup `HashTable`s: `teachers`, `rooms`, `sections`, `slots`.

**Validation rules (collect all errors, then raise one `ValidationError` listing everything):**
- Every `teacher_id` in courses exists.
- Every (program, semester, section) in courses exists in programs.
- No duplicate IDs.
- `hours` is 1.5 or 3 and matches `type` (lab means 3).
- A lab session exists only if at least one `lab` room exists.
- For every session, at least one room is large enough for `students` (and of the right type).
- Number of available slots (per shift) is at least the highest number of sessions any one section or teacher has. If not, fail early with a clear message.

### 8.2 Conflict graph (`conflict_graph.py`)
Two sessions conflict if they share a **section**, a **teacher**, or a **student** (from enrolment).

**Do not compare every pair.** Use grouping:
1. Build a `HashTable` mapping `("sec", section)`, `("tch", teacher_id)`, and `("stu", student_id)` -> list of session IDs.
2. For each group, add an edge between every pair inside the group.

Complexity is the sum over groups of (group size squared), not (all sessions squared). This keeps the graph sparse and makes 400 to 800 sessions fast.

Also restrict conflicts by **shift**: a morning session and an evening session can never share a slot because they use different slot sets, so they only need an edge if they share a teacher or student (a teacher may work both shifts, and then the real constraint is just distinct slots, which the different slot sets already guarantee). Keep it simple: assign each session only to slots of its own shift, and still add edges as above.

### 8.3 Coloring (`coloring.py`): DSatur-style greedy with a MaxHeap
Colors are slots (use a per-shift ordered list of slot keys; color index maps to a slot).

```
priority(node) = (saturation, degree)
saturation = number of DISTINCT colors already used by its neighbours
```

Algorithm:
1. Push every session into the `MaxHeap` with priority `(0, degree)`.
2. Pop the node with the highest priority (skip stale or already-colored entries).
3. Collect colors used by its neighbours. Choose the **lowest-numbered** allowed slot (of the node's shift and kind) not in that set.
4. If one exists, assign it. Then for each uncolored neighbour, recompute saturation and push a fresh heap entry.
5. If none exists, put the node into the `Queue` of **stuck** sessions.
6. Return `(assignment, stuck_queue)`.

### 8.4 Backtracking repair (`backtracking.py`), bounded
For each stuck session `S` (dequeue order):
1. For each slot `c` (of the right shift and kind), find the neighbours of `S` that currently occupy `c` (the **blockers**).
2. If there is exactly one blocker `B` (or a small number), try to **recolor** each blocker to another free slot that is valid for it.
3. If all blockers can move, move them and put `S` in `c`.
4. If a move creates a new conflict, **undo** it and try the next option. This undo step is the backtracking.
5. Stop after `MAX_ATTEMPTS` total attempts (default 1000, configurable) so it cannot run forever.
6. Sessions still stuck go to the `unplaced` list with a reason.

Keep this recursive-free if possible (an explicit stack is fine). A depth limit is mandatory.

### 8.5 Room allocation (`room_allocator.py`)
After slots are assigned, process **each slot independently**:
1. Collect the sessions in this slot.
2. Sort by `students` descending (largest classes first).
3. For each session, choose the **smallest** free room with `capacity >= students` and matching type (lab sessions need `lab` rooms).
4. Mark the room used for that slot.
5. If no room is free, mark the session `unplaced` with reason `no_room`, then try moving it to another slot (re-run color choice with that slot excluded) once, using the stuck `Queue`.

### 8.6 Checker (`checker.py`), independent
Takes the final list of sessions and verifies, **without using the graph**:
- No section has two sessions in the same slot.
- No teacher has two sessions in the same slot (including across programs and shifts).
- No room has two sessions in the same slot.
- Room capacity is at least the session's students, and room type matches.
- No retake/elective student has two sessions in the same slot.
- Lab sessions occupy double slots; lectures occupy single slots; shift matches.
- Returns a `CheckResult(passed: bool, violations: list[str])`. The UI shows "0 clashes" only when `passed` is true.

### 8.7 Unplaced report (`report.py`)
For every unplaced session, output: session, section, teacher, reason (`no_slot`, `no_room`, `teacher_overloaded`), and a one-line suggestion such as "add 1 lab room" or "add 2 morning slots". Show it in the UI and export it as `unplaced_report.pdf`.

### 8.8 Exam scheduler (`exam_scheduler.py`)
Same coloring engine, different graph:
- Node = a course exam (one paper per course).
- Edge = at least one student is enrolled in both courses (from `enrolment.csv`; if absent, treat all courses of the same section as sharing students).
- Colors = exam slots (a configurable list of date and time slots).
- Rooms = exam halls by capacity (a course may use several halls; split students across halls).
- Soft rule (optional, after core works): at most 2 papers per student per day.

## 9. PDF Export Specification

Library: `reportlab` (use `platypus` `Table`, `SimpleDocTemplate`, landscape A4).

**Outputs**

| Output | File | Content |
|---|---|---|
| Section | `output/pdfs/{PROGRAM}/{SECTION_ID}.pdf` | Weekly grid for one section |
| Program | `output/pdfs/{PROGRAM}/{PROGRAM}_all_sections.pdf` | One page per section, in semester/section order |
| Teacher | `output/pdfs/teachers/{teacher_name}.pdf` | All of that teacher's sessions in one grid |
| Room (bonus) | `output/pdfs/rooms/{room}.pdf` | One room's schedule |
| Master | `output/pdfs/master_timetable.pdf` | All programs, all sections |
| Unplaced | `output/pdfs/unplaced_report.pdf` | Only if there are unplaced sessions |

File names must be sanitised (letters, digits, `-`, `_`). Create folders if missing.

**Page layout (per section)**
- Header: university name, program, section ID, semester, shift, "Generated on {date}".
- Grid: columns = days (Mon to Fri), rows = the section's shift slots with times (for example `09:00-10:30`). Lunch/prayer gap shown as a thin shaded row.
- Cell: `Course name` / `Teacher` / `Room`. Different courses get different light background colours. Empty cells stay blank. Lab blocks span two rows (use a `SPAN` style).
- Footer: legend table (course ID, name, teacher) and "Generated by Smart Timetable Scheduler".
- Long text must wrap inside the cell (use `Paragraph`), never overflow.

**Build logic (use our HashTable)**
1. Group sessions by section into a `HashTable[section] -> list[Session]`.
2. For one section, create `grid[day][slot_row]` and fill each cell from the sessions.
3. Convert the grid to a reportlab `Table` and build the PDF.
4. For the program PDF, build all section pages into one document with a `PageBreak` between them.

**Rules**
- **Run the checker first.** If it fails, refuse to export clash-related timetables and show the violations.
- Show a progress bar in Streamlit while exporting. Export a single chosen section quickly without generating everything.
- Provide `zip_output.py` to zip the whole `output/pdfs` folder for one download.

## 10. Streamlit App (`app.py`)

Pages (sidebar radio): **Data**, **Generate**, **View**, **Check**, **Exam**, **Export**, **Scalability**.

- **Data:** upload or load the sample CSVs; show validation errors or counts (sessions, sections, teachers, rooms).
- **Generate:** button "Build timetable"; show progress and summary: sessions, slots used, placed, unplaced, time taken.
- **View:** pick Program, then Section, Teacher or Room; show the weekly grid as a table.
- **Check:** run the checker; show "0 clashes" (green) or the violation list (red), plus the unplaced report.
- **Exam:** build the exam schedule and show it by date and hall.
- **Export:** buttons for single-section PDF, program PDF, all PDFs, and "Download all (ZIP)".
- **Scalability:** run the benchmark and show the chart.

State handling: keep the loaded data, the generated timetable and the checker result in `st.session_state`. A page reload or button click must not lose them.

## 11. Benchmark / Scalability (`benchmark/`)

`fake_data.py`: `generate(num_classes, seed=42)` returns a consistent fake dataset shaped like SMIU: 3 programs (BSAI, BSDS, BSIT), 8 semesters each, sections A and B (more sections as `num_classes` grows), around 6 courses per section, about 40 teachers (each teaching 2 to 4 courses, some shared across several sections), a pool of rooms (about 20 lecture rooms and 6 labs, scaled with size), mostly morning shift with a share of evening sections. Same seed gives the same data.

`scalability.py`: run the full pipeline for sizes **50, 100, 200, 400, 800** and record: sessions, edges, build time, coloring time, room time, total time, slots used, unplaced count. Save `benchmark/results.csv` and `benchmark/scalability.png` (size vs time). Show the numbers in the Scalability page.

Expected behaviour: 400 classes in well under a few seconds, no clashes, ideally 0 unplaced with the default room pool. If 800 classes do not fit, the unplaced report must explain why instead of crashing.

## 12. Complexity Notes (to document in README)

| Step | Complexity |
|---|---|
| Build conflict graph via groups | O(sum of group_size squared) |
| DSatur with MaxHeap (lazy) | about O((V + E) log V) |
| Room allocation | O(V log V + V x R) |
| Checker | O(V) using hash lookups |
| HashTable put/get | O(1) average |
| MaxHeap push/pop | O(log n) |

## 13. Milestones (Build in This Order)

For each milestone: implement, write tests, run them, summarise, stop and wait.

| # | Milestone | Acceptance criteria |
|---|---|---|
| M0 | Project skeleton, `requirements.txt`, README stub, pytest runs | `pytest` runs (even with 0 tests) |
| M1 | `HashTable`, `Queue`, `MaxHeap`, `Graph` with unit tests | All structure tests pass, including edge cases |
| M2 | Models + `loader.py` + validation + sample CSVs (small, about 20 sessions) | Loads sample data; bad data reports all errors |
| M3 | `conflict_graph.py` | A hand-checked 6-session example gives the exact expected edges |
| M4 | `coloring.py` (DSatur with MaxHeap) | The 6-session example uses 3 slots; no neighbour shares a slot |
| M5 | `room_allocator.py`, `checker.py`, `report.py` | Checker passes on the sample; a deliberately broken input is caught |
| M6 | `backtracking.py` | A crafted hard case that greedy fails is repaired or reported, within the attempt limit |
| M7 | `benchmark/fake_data.py`, scale to 400 sessions | 400 classes schedule with checker 0 clashes |
| M8 | `exam_scheduler.py` | Students never have two papers at once (checker for exams) |
| M9 | PDF export: section, program, teacher, room, master, unplaced, ZIP | PDFs open, grid correct, text wraps |
| M10 | Streamlit app (all pages) | Full flow works from the browser without losing state |
| M11 | `scalability.py`, chart, README, final cleanup | Results table and chart produced; README explains design and complexity |

**Suggested prompt for each milestone:** "Do milestone Mx from CLAUDE.md only. Keep the code simple and well commented, write tests, run them, then summarise what you built and what I should review before we continue."

## 14. Test Plan (pytest)

- Structures: HashTable collisions, rehash, remove; MaxHeap order and lazy deletion; Queue FIFO and empty errors; Graph duplicate edges and self-loops.
- **The 6-session worked example** (use as the golden test for M3 and M4):

  | Session | Section | Teacher |
  |---|---|---|
  | A | BSAI-1A | Ahmed |
  | B | BSAI-1A | Sana |
  | C | BSAI-1B | Ahmed |
  | D | BSAI-1B | Sana |
  | E | BSDS-1A | Hira |
  | F | BSDS-1A | Ahmed |

  Expected edges: A-B, A-C, A-F, C-F, C-D, B-D, E-F. Expect a valid coloring with at most 3 slots.
- Shared teacher: one teacher with four sections' PF classes never overlaps.
- Same section never has two sessions at the same time.
- Room: capacity and type respected; one room never used twice in a slot.
- Infeasible case: too few slots or rooms yields an unplaced report, not a crash and not a wrong timetable.
- Retake student: their two sessions land in different slots.
- Lab uses a double slot; lecture uses a single slot.
- Checker catches an injected teacher clash, room clash and capacity error.
- PDF: file exists, non-empty, one per section; program PDF page count equals the number of sections.
- Benchmark: 400 sessions, checker passes, time under a generous bound.

## 15. Definition of Done

- All milestones complete and tests green.
- `streamlit run app.py` works end to end with the sample data.
- 400-class benchmark shows 0 clashes and a reasonable time; chart saved.
- Every section, program and teacher has a PDF; ZIP download works.
- Unplaced classes are always reported with reasons.
- README explains the idea, how to run, data formats, complexity, and limitations.
- No banned library is used inside the scheduler core (Section 2).

## 16. Known Limits (State Honestly in the README)

- Timetabling is NP-hard, so the result is a very good valid timetable, not a proven minimum number of slots.
- Soft preferences (teacher day-offs, Friday prayer time, minimal gaps) are optional extras and are not guaranteed.
- If rooms, teachers or slots are insufficient, no clash-free timetable exists. The system reports the shortfall.
- Data quality matters: wrong enrolment or teacher data gives a timetable that is only as correct as its input.
