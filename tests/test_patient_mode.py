import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

PATIENT_MODE = "👵 مریض موڈ  |  Patient Mode"


def _run_app(tmp_path, monkeypatch):
    monkeypatch.setenv("SEHAT_DB_PATH", str(tmp_path / "app.db"))
    from streamlit.testing.v1 import AppTest
    app_path = os.path.join(os.path.dirname(__file__), "..", "app.py")
    return AppTest.from_file(app_path, default_timeout=60).run()


def _all_text(at):
    parts = []
    for attr in ("markdown", "caption", "warning", "info", "success", "error"):
        for el in getattr(at, attr, []):
            parts.append(str(getattr(el, "value", "")))
    return " ".join(parts)


def test_patient_mode_empty_state(tmp_path, monkeypatch):
    at = _run_app(tmp_path, monkeypatch)
    assert not at.exception, at.exception
    # default is Caregiver Mode with all tabs
    assert len(at.tabs) == 7
    at.button(key="mode_patient_btn").click().run()
    assert not at.exception, at.exception
    assert len(at.tabs) == 0  # simple screen, no caregiver tabs
    text = _all_text(at)
    assert "ابھی کوئی مریض شامل نہیں ہے" in text
    assert "نگہداشت موڈ" in text
    # no settings/demo controls in patient mode
    assert not [b for b in at.button if b.key == "demo_mode_btn"]


def test_patient_mode_cards_and_mark_taken(tmp_path, monkeypatch):
    at = _run_app(tmp_path, monkeypatch)
    assert not at.exception, at.exception
    [b for b in at.button if b.key == "demo_mode_btn"][0].click().run()
    assert not at.exception, at.exception

    from database import db as _db
    _con=_db.init_db(str(tmp_path/"app.db"))
    _con.execute("UPDATE schedules SET reminder_time='00:01'"); _con.execute("UPDATE doses SET scheduled_at=date('now')||'T00:01:00'"); _con.commit(); _con.close()
    at.button(key="mode_patient_btn").click().run()
    assert not at.exception, at.exception
    assert len(at.tabs) == 0
    text = _all_text(at)
    assert "السلام علیکم" in text
    assert "اگلی دوا" in text
    assert "پیراسیٹامول" in text  # medicine name in Urdu script
    assert "باقی ہے" in text

    from database import db
    con = db.init_db(str(tmp_path / "app.db"))
    doses = db.list_doses(con)
    assert len(doses) == 3
    first = doses[0]
    # big action buttons present for pending dose
    keys = {b.key for b in at.button}
    assert f"patient_listen_{first['id']}" in keys
    assert f"patient_taken_{first['id']}" in keys
    assert f"patient_snooze_{first['id']}" in keys

    [b for b in at.button if b.key == f"patient_taken_{first['id']}"][0].click().run()
    assert not at.exception, at.exception
    assert db.get_dose(con, first["id"])["status"] == "Taken"
    assert db.adherence(con)["taken"] >= 1
    text = _all_text(at)
    assert "شاباش! دوا لے لی گئی" in text
    # taken dose no longer has action buttons
    keys = {b.key for b in at.button}
    assert f"patient_taken_{first['id']}" not in keys


def test_patient_mode_snooze(tmp_path, monkeypatch):
    at = _run_app(tmp_path, monkeypatch)
    [b for b in at.button if b.key == "demo_mode_btn"][0].click().run()
    from database import db as _db
    _con=_db.init_db(str(tmp_path/"app.db"))
    _con.execute("UPDATE schedules SET reminder_time='00:01'"); _con.execute("UPDATE doses SET scheduled_at=date('now')||'T00:01:00'"); _con.commit(); _con.close()
    at.button(key="mode_patient_btn").click().run()
    assert not at.exception, at.exception
    from database import db
    con = db.init_db(str(tmp_path / "app.db"))
    first = db.list_doses(con)[0]
    [b for b in at.button if b.key == f"patient_snooze_{first['id']}"][0].click().run()
    assert not at.exception, at.exception
    assert db.get_dose(con, first["id"])["status"] == "Snoozed"
