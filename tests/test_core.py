import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pytest
from database import db
from agents.family_alert_agent import escalate_dose
from agents.voice_assistant_agent import interpret_confirmation
from agents.medicine_safety_agent import safety_flags
from services.scheduler_service import check_due_and_escalate
from datetime import datetime, timedelta

@pytest.fixture()
def con(tmp_path):
    return db.init_db(str(tmp_path/"test.db"))

def make_patient(con):
    return db.add_patient(con,"Demo Patient",65,family_name="Fam",family_email="fam@example.com",family_phone="923001111111",family2_name="Fam2",family2_email="fam2@example.com")

def test_patient_validation_and_duplicate(con):
    with pytest.raises(ValueError): db.add_patient(con,"",65)
    with pytest.raises(ValueError): db.add_patient(con,"X",999)
    make_patient(con)
    with pytest.raises(ValueError): db.add_patient(con,"Y",50,family_email="fam@example.com")

def test_twice_daily_creates_two_doses_today(con):
    pid=make_patient(con)
    db.add_medicine_with_schedule(con,pid,{"name":"Paracetamol","strength":"500 mg","dosage":"1 tablet","frequency":"Twice daily"},["08:00","20:00"])
    doses=db.list_doses(con)
    assert len(doses)==2
    assert {d["reminder_time"] for d in doses}=={"08:00","20:00"}

def test_alert_escalation_no_duplicates_and_ack(con):
    pid=make_patient(con)
    db.add_medicine_with_schedule(con,pid,{"name":"Paracetamol","strength":"500 mg"},["08:00"])
    dose=db.list_doses(con)[0]
    steps=escalate_dose(con,dose["id"],simulate=True)  # demo: full ladder live
    assert {s["level"] for s in steps}>={1,2,3}
    alerts1=db.list_alerts(con)
    escalate_dose(con,dose["id"],simulate=True)  # again: no spam duplicates
    alerts2=db.list_alerts(con)
    assert len(alerts1)==len(alerts2)
    fam=[a for a in alerts2 if a["level"]==2 and a["channel"]=="in_app"][0]
    db.acknowledge_alert(con,fam["id"],"Family")
    ack=[a for a in db.list_alerts(con) if a["id"]==fam["id"]][0]
    assert ack["acknowledged_by"]=="Family" and ack["acknowledged_at"]

def test_adherence_math(con):
    pid=make_patient(con)
    db.add_medicine_with_schedule(con,pid,{"name":"A"},["08:00","20:00"])
    doses=db.list_doses(con)
    db.set_dose_status(con,doses[0]["id"],"Taken")
    adh=db.adherence(con)
    assert adh["taken"]==1 and adh["total"]==2 and adh["percent"]==50.0

def test_worker_escalates_overdue_only(con):
    pid=make_patient(con)
    db.add_medicine_with_schedule(con,pid,{"name":"A"},["08:00"],grace_minutes=30)
    dose=db.list_doses(con)[0]
    scheduled=datetime.fromisoformat(dose["scheduled_at"])
    assert check_due_and_escalate(con,now=scheduled+timedelta(minutes=10))==[]
    acted=check_due_and_escalate(con,now=scheduled+timedelta(minutes=31))
    assert len(acted)==1
    assert db.get_dose(con,dose["id"])["status"]=="Missed / Alerted"

def test_voice_and_safety():
    assert interpret_confirmation("Maine dawa le li")=="Taken"
    assert interpret_confirmation("dawa nahi li")=="Skipped"
    assert interpret_confirmation("hello") is None
    flags=safety_flags([{"name":"A","strength":"1","confidence":0.5,"needs_review":True},
                        {"name":"A","strength":"1","confidence":0.9}])
    assert len(flags)>=2

def test_demo_data(con):
    pid=db.load_demo_data(con)
    assert db.get_patient(con,pid)["name"]=="Demo Patient"
    assert len(db.list_doses(con))==3

def test_urdu_voice_intents_and_texts():
    assert interpret_confirmation("میں نے دوا لے لی")=="Taken"
    assert interpret_confirmation("kha li")=="Taken"
    assert interpret_confirmation("ho gaya")=="Taken"
    assert interpret_confirmation("نہیں لی")=="Skipped"
    assert interpret_confirmation("بعد میں")=="Snoozed"
    assert interpret_confirmation("baad mein yaad dilao")=="Snoozed"
    from services.speech_service import reminder_text, spoken_time_urdu, FEMALE_VOICE
    assert FEMALE_VOICE=="ur-PK-UzmaNeural"
    txt=reminder_text("Demo Patient","Paracetamol","500 mg","1 tablet","08:00")
    assert "دوا کا وقت" in txt and "صبح آٹھ بجے" in txt
    assert spoken_time_urdu("20:00")=="شام آٹھ بجے"
    from services.notification_service import alert_message
    dose={"patient_name":"Demo Patient","medicine_name":"Paracetamol","strength":"500 mg","scheduled_at":"2026-12-20T08:00:00"}
    msg=alert_message(dose)
    assert "صحت ساتھی الرٹ" in msg and "Sehat Saathi Alert" in msg
    assert "*مریض:* Demo Patient" in msg and "20 Dec 2026, 08:00 AM PKT" in msg
    from services.notification_service import alert_email_html
    html_body=alert_email_html({**dose,"patient_name":"<b>Demo</b>"})
    assert "&lt;b&gt;Demo&lt;/b&gt;" in html_body and "Sehat Saathi Alert" in html_body
