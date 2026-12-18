import os

from streamlit.testing.v1 import AppTest

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.py")


def click(at, label):
    """Click the button with this label and rerun."""
    for button in at.button:
        if button.label == label:
            button.click().run()
            return
    raise AssertionError("no button " + label)


def go(at, page):
    at.sidebar.radio(key="page").set_value(page).run()


def loaded_app():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    click(at, "Load sample data")
    return at


def test_full_flow_keeps_state_between_pages():
    at = loaded_app()
    assert at.session_state["data"] is not None
    go(at, "Generate")
    click(at, "Build timetable")
    assert not at.exception
    assert at.session_state["result"].placed == 12
    go(at, "Data")  # leaving and coming back must not lose anything
    assert at.session_state["data"] is not None and at.session_state["result"] is not None
    go(at, "Check")
    assert any("0 clashes" in s.value for s in at.success)
    go(at, "View")
    assert not at.exception and len(at.dataframe) == 1
    go(at, "Export")
    assert not at.exception


def test_exam_page():
    at = loaded_app()
    go(at, "Exam")
    click(at, "Build exam schedule")
    assert not at.exception
    assert at.session_state["exam"].check.passed


def test_pages_ask_for_data_first():
    at = AppTest.from_file(APP, default_timeout=60).run()
    go(at, "Generate")
    assert any("Nothing here yet" in i.value for i in at.info)
    go(at, "Export")
    assert not at.exception


def test_bad_upload_shows_all_errors():
    from scheduler.loader import ValidationError
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.session_state["errors"] = ["a problem", "another problem"]
    at.run()
    text = " ".join(m.value for m in at.markdown)
    assert "a problem" in text and "another problem" in text
