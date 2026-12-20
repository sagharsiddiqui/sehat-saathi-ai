"""Regression tests for independent-QA fixes (19 Dec 2026)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pytest
from datetime import datetime, timedelta
from database import db
from agents.family_alert_agent import escalate_dose
from agents.voice_assistant_agent import interpret_confirmation
from services.scheduler_service import check_due_and_escalate

@pytest.fixture()
def con(tmp_path):
    return db.init_db(str(tmp_path / "qa.db"))

def make_patient(con):
    return db.add_patient(con, "Demo Patient", 65, family_name="Fam",
                          family_email="fam@example.com", family_phone="+923001234567",
                          family2_name="Fam2", family2_email="fam2@example.com",
                          family2_phone="+923009876543")

# 1. Reminder-time + empty-name validation
@pytest.mark.parametrize("bad", ["25:99", "24:00", "8:60", "abc", "8am", "08:0", "-1:00"])
def test_invalid_reminder_times_rejected(con, bad):
    pid = make_patient(con)
    with pytest.raises(ValueError):
        db.add_medicine_with_schedule(con, pid, {"name": "Paracetamol"}, [bad])
    assert db.list_schedules(con) == []  # nothing partially saved

def test_valid_times_accepted_and_normalized(con):
    assert db.validate_reminder_time("08:00") == "08:00"
    assert db.validate_reminder_time("23:59") == "23:59"
    assert db.validate_reminder_time("00:00") == "00:00"

def test_empty_medicine_name_rejected(con):
    pid = make_patient(con)
    for bad_name in ("", "   ", None):
        with pytest.raises(ValueError):
            db.add_medicine_with_schedule(con, pid, {"name": bad_name}, ["08:00"])
    assert db.list_schedules(con) == []

def test_no_reminder_time_rejected(con):
    pid = make_patient(con)
    with pytest.raises(ValueError):
        db.add_medicine_with_schedule(con, pid, {"name": "A"}, [])

# 2. Medicines metric = distinct medicines, not schedules
def test_metrics_counts_distinct_medicines(con):
    pid = make_patient(con)
    db.add_medicine_with_schedule(con, pid, {"name": "Paracetamol", "strength": "500 mg"}, ["08:00", "20:00"])
    db.add_medicine_with_schedule(con, pid, {"name": "Cetirizine", "strength": "10 mg"}, ["22:00"])
    m = db.metrics(con)
    assert m["medicines"] == 2          # 2 medicines...
    assert m["today_doses"] == 3        # ...but 3 schedules/doses

# 3. Voice negation must never be Taken
@pytest.mark.parametrize("phrase", [
    "dawa nahi le li", "maine dawa nahi li", "nahi kha li", "nahin khayi",
    "dawa nahi kha li", "abhi nahi li",
    "میں نے دوا نہیں لی", "دوا نہیں کھائی", "نہیں لی", "دوا نہیں لے لی",
])
def test_voice_negation_is_skipped_never_taken(phrase):
    assert interpret_confirmation(phrase) == "Skipped"

@pytest.mark.parametrize("phrase,expected", [
    ("Maine dawa le li", "Taken"), ("kha li", "Taken"), ("ho gaya", "Taken"),
    ("میں نے دوا لے لی", "Taken"), ("کھا لی", "Taken"),
    ("baad mein yaad dilao", "Snoozed"), ("بعد میں", "Snoozed"),
])
def test_voice_positive_phrases_still_work(phrase, expected):
    assert interpret_confirmation(phrase) == expected

# 5. Duplicate prescription save blocked
def test_duplicate_medicine_save_blocked(con):
    pid = make_patient(con)
    db.add_medicine_with_schedule(con, pid, {"name": "Paracetamol", "strength": "500 mg"}, ["08:00", "20:00"])
    with pytest.raises(ValueError, match="Duplicate|نقل"):
        db.add_medicine_with_schedule(con, pid, {"name": "paracetamol", "strength": "500 mg"}, ["08:00"])
    assert len(db.list_schedules(con)) == 2  # no duplicate schedules created
    # Different strength is a different medicine: allowed
    db.add_medicine_with_schedule(con, pid, {"name": "Paracetamol", "strength": "250 mg"}, ["12:00"])
    assert len(db.list_schedules(con)) == 3

def test_duplicate_allowed_after_deactivate(con):
    pid = make_patient(con)
    _, sids = db.add_medicine_with_schedule(con, pid, {"name": "A", "strength": "1"}, ["08:00"])
    db.deactivate_schedule(con, sids[0])
    db.add_medicine_with_schedule(con, pid, {"name": "A", "strength": "1"}, ["09:00"])  # genuine change

# 7. Level 3 ack-gated in real mode; simulation shows full ladder
def test_level3_waits_for_ack_timeout_in_real_mode(con):
    pid = make_patient(con)
    db.add_medicine_with_schedule(con, pid, {"name": "A"}, ["08:00"], grace_minutes=30)
    dose = db.list_doses(con)[0]
    scheduled = datetime.fromisoformat(dose["scheduled_at"])
    # Worker escalates after grace: Level 1+2 only, no Level 3 yet
    acted = check_due_and_escalate(con, now=scheduled + timedelta(minutes=31))
    assert len(acted) == 1
    assert {a["level"] for a in db.list_alerts(con)} == {1, 2}
    # Still no Level 3 before ack timeout (level2 sent_at is real now)
    lvl2 = db.get_alert(con, dose["id"], 2, "in_app")
    sent = datetime.fromisoformat(lvl2["sent_at"])
    assert check_due_and_escalate(con, now=sent + timedelta(minutes=10)) == []
    assert {a["level"] for a in db.list_alerts(con)} == {1, 2}
    # After 30 min unacknowledged: Level 3 fires via worker revisit
    acted = check_due_and_escalate(con, now=sent + timedelta(minutes=31))
    assert len(acted) == 1
    assert {a["level"] for a in db.list_alerts(con)} == {1, 2, 3}
    # Repeat reminder 1 fires at +90 (30m escalation + 60m), repeat 2 at +150
    acted = check_due_and_escalate(con, now=sent + timedelta(minutes=90))
    assert len(acted) == 1
    assert 4 in {a["level"] for a in db.list_alerts(con)}
    acted = check_due_and_escalate(con, now=sent + timedelta(minutes=150))
    assert 5 in {a["level"] for a in db.list_alerts(con)}
    # Max 2 repeats: re-run later creates nothing new
    n = len(db.list_alerts(con))
    assert check_due_and_escalate(con, now=sent + timedelta(minutes=600)) == []
    assert len(db.list_alerts(con)) == n
    assert len(db.list_alerts(con)) == n

def test_level3_never_fires_after_acknowledge(con):
    pid = make_patient(con)
    db.add_medicine_with_schedule(con, pid, {"name": "A"}, ["08:00"], grace_minutes=30)
    dose = db.list_doses(con)[0]
    scheduled = datetime.fromisoformat(dose["scheduled_at"])
    check_due_and_escalate(con, now=scheduled + timedelta(minutes=31))
    lvl2 = db.get_alert(con, dose["id"], 2, "in_app")
    db.acknowledge_alert(con, lvl2["id"], "Family")
    sent = datetime.fromisoformat(lvl2["sent_at"])
    assert check_due_and_escalate(con, now=sent + timedelta(minutes=120)) == []
    assert {a["level"] for a in db.list_alerts(con)} == {1, 2}

def test_simulate_shows_full_ladder_labelled(con):
    pid = make_patient(con)
    db.add_medicine_with_schedule(con, pid, {"name": "A"}, ["08:00"])
    dose = db.list_doses(con)[0]
    steps = escalate_dose(con, dose["id"], simulate=True)
    assert {s["level"] for s in steps} >= {1, 2, 3}
    lvl3_notes = [s["note"] for s in steps if s["level"] == 3]
    assert any("Simulation" in n for n in lvl3_notes)
