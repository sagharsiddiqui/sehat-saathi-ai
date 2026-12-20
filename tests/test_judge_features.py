import os
from datetime import date, timedelta

import pytest

from database import db


@pytest.fixture()
def con(tmp_path):
    c = db.init_db(str(tmp_path / "t.db"))
    yield c
    c.close()


def _patient_with_med(con, quantity=4, times=("08:00", "20:00"), **med_kw):
    pid = db.add_patient(con, "Test Patient", 70, family_name="Family",
                         family_email="fam@example.com", family_phone="923001234567")
    med = {"name": "Paracetamol", "strength": "500 mg", "dosage": "1 tablet",
           "quantity": quantity, **med_kw}
    mid, _ = db.add_medicine_with_schedule(con, pid, med, list(times))
    return pid, mid


def test_refill_decrement_warning_no_duplicate(con):
    pid, mid = _patient_with_med(con, quantity=4)  # 2/day -> 2 days left
    low = db.low_stock_medicines(con)
    assert len(low) == 1 and low[0]["days_left"] == 2.0
    assert "دوا ختم ہونے والی ہے" in db.refill_message(low[0])

    created1 = db.record_refill_alerts(con)
    created2 = db.record_refill_alerts(con)
    assert len(created1) == 1 and created2 == []
    refill = [a for a in db.list_alerts(con) if a["level"] == 9]
    assert len(refill) == 1

    dose = db.list_doses(con)[0]
    db.set_dose_status(con, dose["id"], "Taken")
    row = con.execute("SELECT quantity_remaining FROM medicines WHERE id=?", (mid,)).fetchone()
    assert row["quantity_remaining"] == 3
    # Idempotent: marking Taken again does not decrement twice.
    db.set_dose_status(con, dose["id"], "Taken")
    row = con.execute("SELECT quantity_remaining FROM medicines WHERE id=?", (mid,)).fetchone()
    assert row["quantity_remaining"] == 3


def test_demo_shows_low_stock_and_follow_up(con):
    db.load_demo_data(con)
    low_names = {i["medicine_name"] for i in db.low_stock_medicines(con)}
    assert "Cetirizine" in low_names
    follow = db.follow_up_reminders(con)
    assert any(f["medicine_name"] == "Paracetamol" and f["days_until"] == 2 for f in follow)


def test_missed_reason_storage_and_history(con):
    _patient_with_med(con)
    dose = db.list_doses(con)[0]
    db.set_dose_status(con, dose["id"], "Skipped", reason="out_of_stock")
    got = db.get_dose(con, dose["id"])
    assert got["missed_reason"] == "out_of_stock"
    assert "دوا ختم تھی" in db.missed_reason_label(got["missed_reason"])
    history = {h["id"]: h for h in db.dose_history(con)}
    assert history[dose["id"]]["missed_reason"] == "out_of_stock"
    # Taking later clears the reason.
    db.set_dose_status(con, dose["id"], "Taken")
    assert db.get_dose(con, dose["id"])["missed_reason"] is None


def test_weekly_adherence_math(con):
    _patient_with_med(con)
    doses = db.list_doses(con)
    db.set_dose_status(con, doses[0]["id"], "Taken")
    db.set_dose_status(con, doses[1]["id"], "Skipped", reason="forgot")
    weekly = db.weekly_adherence(con)
    assert len(weekly) == 7
    today = weekly[-1]
    assert today["date"] == date.today().isoformat()
    assert today["taken"] == 1 and today["total"] == 2 and today["percent"] == 50.0
    assert all(w["total"] == 0 and w["percent"] == 0.0 for w in weekly[:-1])


def test_follow_up_due_logic(con):
    _patient_with_med(con, follow_up_after_days=2)
    due = db.follow_up_reminders(con, within_days=3)
    assert len(due) == 1 and due[0]["kind"] == "follow_up" and due[0]["days_until"] == 2
    assert db.follow_up_reminders(con, within_days=1) == []


def test_course_end_follow_up(con):
    pid = db.add_patient(con, "Course Patient", 60)
    db.add_medicine_with_schedule(
        con, pid, {"name": "Augmentin", "strength": "625 mg", "duration_days": 3}, ["08:00"])
    due = db.follow_up_reminders(con, within_days=3)
    assert due and due[0]["kind"] == "course_end" and due[0]["days_until"] == 2


def test_emergency_alert_creation(con):
    pid, _ = _patient_with_med(con)
    row, dose, msg = db.create_emergency_alert(con, pid)
    assert row is not None and dose is not None
    assert "مدد چاہیے" in msg
    emergencies = [a for a in db.list_alerts(con) if a["level"] == 10]
    assert len(emergencies) == 1
    assert "Emergency" in emergencies[0]["alert_type"]
    # Second press creates a second log entry (real emergency, not deduped).
    db.create_emergency_alert(con, pid)
    assert len([a for a in db.list_alerts(con) if a["level"] == 10]) == 2


def test_app_smoke_new_features(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    db_file = str(tmp_path / "app.db")
    monkeypatch.setenv("SEHAT_DB_PATH", db_file)
    from pathlib import Path
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"),
                           default_timeout=60).run()
    assert not at.exception
    # Load demo, then check dashboard refill/follow-up text appears somewhere.
    for b in at.button:
        if b.key == "demo_mode_btn":
            b.click().run()
            break
    assert not at.exception
    texts = " ".join(str(getattr(e, "value", "")) for e in at.markdown)
    warnings = " ".join(str(getattr(e, "value", "")) for e in at.warning)
    infos = " ".join(str(getattr(e, "value", "")) for e in at.info)
    assert "دوا ختم ہونے والی ہے" in (texts + warnings + infos)
    # Patient Mode: emergency button present.
    for r in at.radio:
        if r.key == "app_mode":
            r.set_value("👵 مریض موڈ (Patient Mode)").run()
            break
    assert not at.exception
    assert any(b.key and str(b.key).startswith("emergency_") for b in at.button)
    # Press emergency -> confirmation + alert log.
    for b in at.button:
        if b.key and str(b.key).startswith("emergency_"):
            b.click().run()
            break
    assert not at.exception
    check = db.init_db(db_file)
    assert any(a["level"] == 10 for a in db.list_alerts(check))
    check.close()
