import os
import re
import zipfile

import pytest

from benchmark.fake_data import generate
from export.export_all import (ExportRefused, export_all, export_program, export_room,
                               export_section, export_teacher, export_unplaced)
from export.pdf_builder import safe_name
from export.zip_output import zip_folder
from scheduler.loader import load_folder
from scheduler.pipeline import run_pipeline
from scheduler.report import ReportRow

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


def pages(path):
    """Count pages in a PDF by counting /Type /Page objects (not /Pages)."""
    return len(re.findall(rb"/Type\s*/Page(?!s)", open(path, "rb").read()))


def scheduled_sample():
    data = load_folder(DATA)
    result = run_pipeline(data)
    return data, result


def test_safe_name():
    assert safe_name("Dr. Ahmed Khan/√") == "Dr__Ahmed_Khan__"
    assert safe_name("BSDS-3A_x") == "BSDS-3A_x"


def test_section_and_program_pdfs(tmp_path):
    data, _ = scheduled_sample()
    path = export_section(data, "BSAI-1A", str(tmp_path))
    assert os.path.getsize(path) > 1000 and pages(path) == 1
    program_path = export_program(data, "BSAI", str(tmp_path))
    assert pages(program_path) == 2  # BSAI-1A and BSAI-1B
    assert os.path.exists(tmp_path / "BSAI" / "BSAI-1B.pdf")


def test_export_all_makes_every_file(tmp_path):
    data, result = scheduled_sample()
    seen = []
    export_all(data, result.report, str(tmp_path), progress=lambda d, t, label: seen.append((d, t)))
    for section in data.sections.values():
        assert (tmp_path / safe_name(section.program) / (safe_name(section.section_id) + ".pdf")).exists()
    for teacher in data.teachers.values():
        assert (tmp_path / "teachers" / (safe_name(teacher.name) + ".pdf")).exists()
    assert pages(str(tmp_path / "master_timetable.pdf")) == 4
    assert not (tmp_path / "unplaced_report.pdf").exists()  # nothing unplaced
    assert seen[-1][0] == seen[-1][1]  # progress reached 100 percent
    assert export_room(data, "R101", str(tmp_path)).endswith("R101.pdf")


def test_zip(tmp_path):
    data, result = scheduled_sample()
    folder = tmp_path / "pdfs"
    export_all(data, result.report, str(folder))
    archive = zip_folder(str(folder), str(tmp_path / "all.zip"))
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
    assert any(n.endswith("master_timetable.pdf") for n in names)
    assert any(n.replace("\\", "/") == "BSAI/BSAI-1A.pdf" for n in names)


def test_export_refused_when_clashes(tmp_path):
    data, _ = scheduled_sample()
    t01 = [s for s in data.sessions if s.teacher_id == "T01" and s.shift == "morning"]
    t01[1].slot = t01[0].slot
    with pytest.raises(ExportRefused) as info:
        export_section(data, "BSAI-1A", str(tmp_path))
    assert len(info.value.violations) > 0
    assert list(tmp_path.iterdir()) == []  # nothing written


def test_unplaced_report_pdf(tmp_path):
    rows = [ReportRow(1, "CS101 PF", "BSAI-1A", "T01", "no_room", "add 1 lecture room")]
    path = export_unplaced(rows, str(tmp_path))
    assert path.endswith("unplaced_report.pdf") and os.path.getsize(path) > 500
    assert export_unplaced([], str(tmp_path)) is None


def test_long_text_wraps_and_labs_span(tmp_path):
    data, _ = scheduled_sample()
    for s in data.sessions:
        if s.section == "BSAI-1A":
            s.course_name = "An Extremely Long Course Name That Must Wrap Inside Its Cell & Never Overflow <b>"
    path = export_section(data, "BSAI-1A", str(tmp_path))  # lab block present in BSAI-1A
    assert pages(path) == 1


def test_benchmark_data_pdfs_fit_one_page_each(tmp_path):
    data = generate(100)
    result = run_pipeline(data)
    assert result.check.passed
    path = export_program(data, "BSAI", str(tmp_path))
    section_count = len([s for s in data.sections.values() if s.program == "BSAI"])
    assert pages(path) == section_count
    teacher = list(data.teachers.values())[0]
    assert pages(export_teacher(data, teacher.teacher_id, str(tmp_path))) == 1
