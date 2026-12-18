"""Turn one weekly grid into reportlab flowables (and PDF files)."""

import datetime
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from models.session import Session
from structures.hash_table import HashTable

UNIVERSITY = "Sindh Madressatul Islam University (SMIU)"
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"]  # default working week
WEEK = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def days_in_use(slots: list) -> list[str]:
    """Days that have at least one slot, in week order. Days missing from slots.csv are off days."""
    found = []
    for slot in slots:
        if slot.day not in found:
            found.append(slot.day)
    ordered = [d for d in WEEK if d in found]
    for d in found:  # any unusual day name goes last
        if d not in ordered:
            ordered.append(d)
    return ordered
PAGE = landscape(A4)
MARGIN = 12 * mm

_styles = getSampleStyleSheet()
TITLE = ParagraphStyle("title", parent=_styles["Title"], fontSize=15, spaceAfter=2)
SUBTITLE = ParagraphStyle("subtitle", parent=_styles["Normal"], fontSize=9, alignment=1, spaceAfter=4)
CELL = ParagraphStyle("cell", parent=_styles["Normal"], fontSize=7, leading=8.5, alignment=1)
HEAD = ParagraphStyle("head", parent=_styles["Normal"], fontSize=8, leading=10, alignment=1,
                      fontName="Helvetica-Bold")
SMALL = ParagraphStyle("small", parent=_styles["Normal"], fontSize=7, leading=9)


def safe_name(text: str) -> str:
    """File-name safe text: only letters, digits, '-' and '_' are kept."""
    result = ""
    for ch in text:
        if ch.isascii() and (ch.isalnum() or ch in "-_"):
            result += ch
        else:
            result += "_"
    return result


def _text(value: str, style=CELL) -> Paragraph:
    """A wrapping paragraph (special characters escaped so long text never breaks layout)."""
    return Paragraph(escape(str(value)), style)


def time_rows(slots: list) -> list[tuple]:
    """Time rows for a grid. Returns [(start, end, is_break), ...].

    Rows are the gaps between consecutive start/end times found in the slots.
    A gap that no slot covers (e.g. lunch 12:00-13:00) becomes a break row.
    """
    times = []
    for slot in slots:
        for t in (slot.start, slot.end):
            if t not in times:
                times.append(t)
    times.sort()
    rows = []
    for i in range(len(times) - 1):
        begin, end = times[i], times[i + 1]
        covered = False
        for slot in slots:
            if slot.start < end and begin < slot.end:
                covered = True
        rows.append((begin, end, not covered))
    return rows


FULL_DAY = {"Mon": "Monday", "Tue": "Tuesday", "Wed": "Wednesday", "Thu": "Thursday",
            "Fri": "Friday", "Sat": "Saturday", "Sun": "Sunday"}
NAVY = colors.HexColor("#1F3A6B")
LIGHT = colors.HexColor("#EAF1FB")
DAY_CELL = ParagraphStyle("daycell", parent=_styles["Normal"], fontSize=10, leading=12, alignment=1,
                          fontName="Helvetica-Bold", textColor=NAVY)
BODY = ParagraphStyle("body", parent=_styles["Normal"], fontSize=9, leading=11, alignment=1)
WHITE_HEAD = ParagraphStyle("whitehead", parent=HEAD, fontSize=11, leading=13, textColor=colors.white)
BIG_TITLE = ParagraphStyle("bigtitle", parent=_styles["Title"], fontSize=20, leading=24,
                           textColor=NAVY, spaceAfter=2)


def clock_12h(hhmm: str) -> str:
    """Turn '15:00' into '3:00 pm' (the style used in the timetable)."""
    hour, minute = hhmm.split(":")
    hour = int(hour)
    suffix = "am" if hour < 12 else "pm"
    hour = hour % 12
    if hour == 0:
        hour = 12
    return f"{hour}:{minute} {suffix}"


def grid_flowables(title_lines: list[str], sessions: list[Session], slots: list, mode: str,
                   teacher_names: HashTable, generated: str) -> list:
    """Flowables for ONE page: header and a day-wise table (Day, Time, Course, Type, Room, Section).

    Only days that have classes are listed. Inside a day, classes are sorted by start time.
    mode "section": the course cell also shows the teacher
    mode "teacher": the Section column tells which section the teacher is teaching
    mode "room":    the course cell also shows the teacher
    """
    table_data = [[_text(h, WHITE_HEAD) for h in ["Day", "Time", "Course", "Type", "Room", "Section(s)"]]]
    style = [("BACKGROUND", (0, 0), (-1, 0), NAVY),
             ("BOX", (0, 0), (-1, -1), 1, NAVY),
             ("INNERGRID", (0, 1), (-1, -1), 0.4, colors.HexColor("#9DB2D3")),
             ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]

    # Group the sessions by day, then sort each day by start time.
    day_order = days_in_use([s.slot for s in sessions if s.slot is not None])
    for day in day_order:
        todays = [s for s in sessions if s.slot is not None and s.slot.day == day]
        if not todays:
            continue
        todays.sort(key=lambda s: s.slot.start)
        first_row = len(table_data)
        for session in todays:
            course = "<b>" + escape(session.course_name) + "</b>"
            if mode != "teacher":
                course += "<br/>" + escape(str(teacher_names.get(session.teacher_id, session.teacher_id)))
            kind = "Lab" if session.kind == "lab" else "Theory"
            time_text = clock_12h(session.slot.start) + " - " + clock_12h(session.slot.end)
            table_data.append(["", _text(time_text, BODY), Paragraph(course, BODY), _text(kind, BODY),
                               _text(session.room or "-", BODY), _text(session.section, BODY)])
        last_row = len(table_data) - 1
        table_data[first_row][0] = _text(FULL_DAY.get(day, day), DAY_CELL)
        style.append(("BACKGROUND", (0, first_row), (0, last_row), LIGHT))
        if last_row > first_row:
            style.append(("SPAN", (0, first_row), (0, last_row)))
        # A thicker line separates one day from the next.
        style.append(("LINEABOVE", (0, first_row), (-1, first_row), 1, NAVY))

    usable = PAGE[0] - 2 * MARGIN
    widths = [usable * 0.14, usable * 0.20, usable * 0.30, usable * 0.09, usable * 0.13, usable * 0.14]
    grid = Table(table_data, colWidths=widths, repeatRows=1)
    grid.setStyle(TableStyle(style))

    story = [_text("CLASS TIMETABLE", BIG_TITLE)]
    for line in title_lines:
        story.append(_text(line, SUBTITLE))
    story.append(_text(f"{UNIVERSITY}  |  Organized by Days  |  Generated on {generated}", SUBTITLE))
    story.append(Spacer(1, 3 * mm))
    story.append(grid)
    story.append(Spacer(1, 3 * mm))
    story.append(_text("Generated by Smart Timetable Scheduler", SMALL))
    return story


def write_pdf(path: str, pages: list[list]) -> None:
    """Write several pages (each a list of flowables) into one PDF, with a page break between them."""
    story = []
    for number, page in enumerate(pages):
        if number > 0:
            story.append(PageBreak())
        story.extend(page)
    doc = SimpleDocTemplate(path, pagesize=PAGE, leftMargin=MARGIN, rightMargin=MARGIN,
                            topMargin=MARGIN, bottomMargin=MARGIN, title="Timetable")
    doc.build(story)


def today() -> str:
    """Today's date as text for the page header."""
    return datetime.date.today().isoformat()


def unplaced_pages(rows: list) -> list[list]:
    """One page (or more) listing the unplaced sessions, reasons and suggestions."""
    data = [[_text(h, HEAD) for h in ["Session", "Course", "Section", "Teacher", "Reason", "Suggestion"]]]
    for row in rows:
        data.append([_text(row.session_id, SMALL), _text(row.course, SMALL), _text(row.section, SMALL),
                     _text(row.teacher_id, SMALL), _text(row.reason, SMALL), _text(row.suggestion, SMALL)])
    table = Table(data, colWidths=[18 * mm, 70 * mm, 28 * mm, 25 * mm, 32 * mm, 70 * mm], repeatRows=1)
    table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F4C7C3")),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return [[_text(UNIVERSITY, TITLE), _text(f"Unplaced sessions report ({len(rows)})", SUBTITLE),
             _text(f"Generated on {today()}", SUBTITLE), Spacer(1, 3 * mm), table,
             Spacer(1, 3 * mm), _text("Generated by Smart Timetable Scheduler", SMALL)]]
