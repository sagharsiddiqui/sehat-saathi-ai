import itertools
import os, sys
from datetime import date, datetime, timedelta
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from database import db
from agents.family_alert_agent import escalate_dose
from agents.medicine_safety_agent import safety_checks, safety_flags
from agents.voice_assistant_agent import interpret_confirmation
from services.scheduler_service import check_due_and_escalate

@pytest.fixture()
def con(tmp_path):
    return db.init_db(str(tmp_path/"t.db"))

_pcount=itertools.count(1)
def patient(con,name="Ali",**kw):
    n=next(_pcount); kw.setdefault("family_email",f"patient{n}@example.com"); kw.setdefault("family_phone",f"9230000000{n:02d}")
    return db.add_patient(con,name,65,**kw)

def run_app(tmp_path,monkeypatch):
    monkeypatch.setenv("SEHAT_DB_PATH",str(tmp_path/"app.db"))
    from streamlit.testing.v1 import AppTest
    return AppTest.from_file(os.path.join(os.path.dirname(__file__),"..","app.py"),default_timeout=60).run()

def all_text(at):
    return " ".join(str(getattr(e,"value","")) for a in ("markdown","caption","warning","info","success","error") for e in getattr(at,a,[]))

def make_due(tmp_path):
    c=db.init_db(str(tmp_path/"app.db"))
    c.execute("UPDATE schedules SET reminder_time='00:01'")
    c.execute("UPDATE doses SET scheduled_at=date('now')||'T00:01:00'");c.commit();c.close()

def make_future(tmp_path):
    c=db.init_db(str(tmp_path/"app.db"))
    c.execute("UPDATE schedules SET reminder_time='23:59'")
    c.execute("UPDATE doses SET scheduled_at=date('now')||'T23:59:00'");c.commit();c.close()

# C2/H2/emergency/demo
def test_emergency_dedup_and_no_dose(con):
    pid=patient(con,family_phone="+923001234567")
    assert db.create_emergency_alert(con,pid)[0] is None  # no dose -> no false row
    db.add_medicine_with_schedule(con,pid,{"name":"A"},["08:00"])
    for _ in range(5): db.create_emergency_alert(con,pid)
    assert len([a for a in db.list_alerts(con) if a["level"]==10])==1

def test_demo_reset_only_demo(con):
    other=patient(con,"Other"); db.add_medicine_with_schedule(con,other,{"name":"B"},["08:00"])
    other_dose=[d for d in db.list_doses(con) if d["patient_id"]==other][0]
    db.set_dose_status(con,other_dose["id"],"Taken")
    pid=db.load_demo_data(con)
    demo=[d for d in db.list_doses(con) if d["patient_id"]==pid]
    db.set_dose_status(con,demo[0]["id"],"Taken"); escalate_dose(con,demo[1]["id"],simulate=True)
    db.load_demo_data(con)
    assert all(d["status"]=="Unconfirmed" for d in db.list_doses(con) if d["patient_id"]==pid)
    assert db.get_dose(con,other_dose["id"])["status"]=="Taken"
    assert not [a for a in db.list_alerts(con) if a["patient_name"]=="Demo Patient" and a["level"]<=3]

# H4/medium worker
def test_deactivate_hides_and_reactivate(con):
    pid=patient(con); _,sids=db.add_medicine_with_schedule(con,pid,{"name":"A"},["08:00"])
    db.deactivate_schedule(con,sids[0]); assert db.list_doses(con)==[]
    assert check_due_and_escalate(con,now=db.now_pkt()+timedelta(days=1))==[]
    db.reactivate_schedule(con,sids[0]); assert len(db.list_doses(con))==1

def test_worker_yesterday_and_skipped_not_escalated(con):
    pid=patient(con); db.add_medicine_with_schedule(con,pid,{"name":"A"},["08:00"])
    dose=db.list_doses(con)[0]; y=(date.today()-timedelta(days=1)).isoformat()
    con.execute("UPDATE doses SET dose_date=?,scheduled_at=? WHERE id=?",(y,y+"T08:00:00",dose["id"]));con.commit()
    acted=check_due_and_escalate(con,now=datetime.fromisoformat(y+"T09:00:00"))
    assert len(acted)==1
    pid2=patient(con,"Sara"); db.add_medicine_with_schedule(con,pid2,{"name":"B"},["08:00"])
    d2=[d for d in db.list_doses(con) if d["patient_id"]==pid2][0]
    db.set_dose_status(con,d2["id"],"Skipped",reason="forgot")
    assert escalate_dose(con,d2["id"],simulate=True)==[]

def test_duplicate_contacts_normalized_and_edit(con):
    pid=patient(con,phone="0300 1234567",family_email="Family@Example.com",family_phone="+92 300 7654321")
    with pytest.raises(ValueError): patient(con,"B",phone="+923001234567")
    with pytest.raises(ValueError): patient(con,"B",family_email=" family@example.com ")
    with pytest.raises(ValueError): patient(con,"B",family_phone="03007654321")
    pid2=patient(con,"B")
    with pytest.raises(ValueError): db.update_patient(con,pid2,phone="00923001234567")

def test_quantity_duration_strength_and_low_stock_crashproof(con):
    pid=patient(con)
    for med in ({"name":"A","quantity":0},{"name":"A","quantity":"ten"},{"name":"A","duration_days":-1}):
        with pytest.raises(ValueError): db.add_medicine_with_schedule(con,pid,med,["08:00"])
    db.add_medicine_with_schedule(con,pid,{"name":"Paracetamol","strength":"500 mg","quantity":5,"duration_days":1},["08:00"])
    with pytest.raises(ValueError): db.add_medicine_with_schedule(con,pid,{"name":"Paracetamol","strength":"500mg"},["09:00"])
    sid=db.list_schedules(con)[0]["id"]
    assert db.create_dose_for_today(con,sid,on_date=date.today()+timedelta(days=2)) is None
    con.execute("UPDATE medicines SET quantity_remaining='ten'");con.commit()
    assert db.low_stock_medicines(con)==[]

def test_safety_malformed_and_pass_count():
    warnings,passes=safety_checks([{"name":"Paracetamol","strength":"500 mg","confidence":"high"},
                                   {"name":None,"confidence":2.0},"junk", {"name":"Cetirizine","confidence":0.95}])
    assert len(warnings)>=3 and passes==[]
    warnings,passes=safety_checks([{"name":"Paracetamol","confidence":0.98},{"name":"Cetirizine","confidence":0.96}])
    assert warnings==[] and len(passes)==1
    assert safety_flags([{"name":"A","confidence":2.0}])==[]

@pytest.mark.parametrize("phrase,expected",[
 ("le li nahi","Skipped"),("kha li nahi hai","Skipped"),("ho gaya nahi","Skipped"),
 ("دوا ختم ہو گئی","Skipped"),("nahi, le li hai","Taken"),("نہیں، لے لی","Taken"),
 ("دوہ لی لی","Taken"),("لیلی","Taken"),("کھالی","Taken"),("نہیلی","Skipped"),
 ("بات میں یاد دلاؤ","Snoozed"),("baad mein le lunga","Snoozed"),("dawa le li lekin baad mein","Taken"),
])
def test_voice_cases(phrase,expected): assert interpret_confirmation(phrase)==expected

def test_adherence_due_only_and_csv_safe(con):
    pid=patient(con); db.add_medicine_with_schedule(con,pid,{"name":"=cmd"},["00:01","23:59"])
    doses=db.list_doses(con); db.set_dose_status(con,doses[0]["id"],"Taken")
    adh=db.adherence(con,now=datetime.combine(date.today(),datetime.min.time()).replace(hour=12),due_only=True)
    assert adh["total"]==1 and adh["percent"]==100.0
    assert db.csv_safe_value("=2+5")=="'=2+5" and db.csv_safe_value("@x")=="'@x"

# AppTest C1/C3/H1/H3/XSS/safety/emergency honesty
def test_app_edit_patient_loads_selected(tmp_path,monkeypatch):
    c=db.init_db(str(tmp_path/"app.db")); a=db.add_patient(c,"First",60,family_email="first@example.com",family_phone="923003333333"); b=db.add_patient(c,"Second",70,family_email="second@example.com",family_phone="923004444444"); c.close()
    at=run_app(tmp_path,monkeypatch)
    [x for x in at.selectbox if x.key=="edit_pid"][0].set_value(b).run()
    assert [x for x in at.text_input if x.key==f"edit_name_{b}"][0].value=="Second"
    assert [x for x in at.number_input if x.key==f"edit_age_{b}"][0].value==70

def test_app_edit_family_contacts(tmp_path,monkeypatch):
    c=db.init_db(str(tmp_path/"app.db"))
    pid=db.add_patient(c,"Contact Patient",65,family_email="old@example.com",family_phone="923007777777"); c.close()
    at=run_app(tmp_path,monkeypatch)
    assert [x for x in at.text_input if x.key==f"edit_fam_email_{pid}"][0].value=="old@example.com"
    [x for x in at.text_input if x.key==f"edit_fam_email_{pid}"][0].set_value("new@example.com")
    [x for x in at.text_input if x.key==f"edit_fam_phone_{pid}"][0].set_value("923002222222")
    [x for x in at.text_input if x.key==f"edit_fam2_email_{pid}"][0].set_value("second@example.com")
    [b for b in at.button if b.key=="edit_save"][0].click().run()
    c=db.init_db(str(tmp_path/"app.db")); p=db.get_patient(c,pid); c.close()
    assert p["family_email"]=="new@example.com" and p["family_phone"]=="923002222222"
    assert p["family2_email"]=="second@example.com"

def test_app_add_form_clears_and_demo_delete_protected(tmp_path,monkeypatch):
    at=run_app(tmp_path,monkeypatch)
    [x for x in at.text_input if x.key=="p_name"][0].set_value("New Patient")
    [x for x in at.text_input if x.key=="p_fam_email"][0].set_value("newpatient@example.com")
    [x for x in at.text_input if x.key=="p_fam_phone"][0].set_value("923008888888")
    [b for b in at.button if "Save Patient" in b.label][0].click().run()
    assert [x for x in at.text_input if x.key=="p_name"][0].value in ("",None)
    [b for b in at.button if b.key=="demo_mode_btn"][0].click().run()
    c=db.init_db(str(tmp_path/"app.db")); demo=[p for p in db.list_patients(c) if p["name"]=="Demo Patient"][0]; c.close()
    [x for x in at.selectbox if x.key=="edit_pid"][0].set_value(demo["id"]).run()
    assert [b for b in at.button if b.key=="delete_patient_btn"][0].disabled

def test_app_simulate_future_restores_status(tmp_path,monkeypatch):
    at=run_app(tmp_path,monkeypatch)
    [b for b in at.button if b.key=="demo_mode_btn"][0].click().run(); make_future(tmp_path); at.run()
    [b for b in at.button if b.key=="simulate_dashboard"][0].click().run()
    c=db.init_db(str(tmp_path/"app.db"))
    assert all(d["status"]=="Unconfirmed" for d in db.list_doses(c))
    assert any(a["level"]>=2 for a in db.list_alerts(c))
    assert "Future dose simulated" in all_text(at)

def test_app_future_and_resolved_buttons_disabled(tmp_path,monkeypatch):
    at=run_app(tmp_path,monkeypatch)
    [b for b in at.button if b.key=="demo_mode_btn"][0].click().run(); make_future(tmp_path); at.run()
    c=db.init_db(str(tmp_path/"app.db")); first=db.list_doses(c)[0]
    assert [b for b in at.button if b.key==f"taken_{first['id']}"][0].disabled
    assert "ابھی وقت نہیں ہوا" in all_text(at)
    make_due(tmp_path); at.run()
    [b for b in at.button if b.key==f"taken_{first['id']}"][0].click().run()
    assert [b for b in at.button if b.key==f"skipped_{first['id']}"][0].disabled

def test_app_xss_escaped_patient_mode(tmp_path,monkeypatch):
    c=db.init_db(str(tmp_path/"app.db")); db.add_patient(c,"<img src=x onerror=alert(1)>",65,family_email="xss@example.com",family_phone="923005555555"); c.close()
    at=run_app(tmp_path,monkeypatch); at.button(key="mode_patient_btn").click().run()
    text=all_text(at); assert "&lt;" in text and "<img src=x" not in text

def test_app_safety_count_and_no_none(tmp_path,monkeypatch):
    at=run_app(tmp_path,monkeypatch)
    [b for b in at.button if b.key=="demo_mode_btn"][0].click().run()
    # fresh patient so sample meds are not duplicates
    [x for x in at.text_input if x.key=="p_name"][0].set_value("Fresh")
    [x for x in at.text_input if x.key=="p_fam_email"][0].set_value("fresh@example.com")
    [x for x in at.text_input if x.key=="p_fam_phone"][0].set_value("923009999999")
    [b for b in at.button if "Save Patient" in b.label][0].click().run()
    c=db.init_db(str(tmp_path/"app.db")); fresh=[p for p in db.list_patients(c) if p["name"]=="Fresh"][0]; c.close()
    [x for x in at.selectbox if x.key=="rx_pid"][0].set_value(fresh["id"]).run()
    [b for b in at.button if b.key=="sample_rx_btn"][0].click().run(); at.run()
    text=all_text(at)
    assert "Duplicate therapy check pass" in text and "0 safety warning" in text
    assert "\nNone\n" not in text and not [m for m in at.markdown if str(m.value).strip()=="None"]

def test_app_emergency_honest_no_whatsapp(tmp_path,monkeypatch):
    c=db.init_db(str(tmp_path/"app.db")); pid=db.add_patient(c,"No Phone",65,family_email="nophone@example.com",family_phone="923006666666")
    c.execute("UPDATE patients SET family_phone='' WHERE id=?",(pid,)); c.commit()
    db.add_medicine_with_schedule(c,pid,{"name":"A"},["08:00"]); c.close()
    at=run_app(tmp_path,monkeypatch); at.button(key="mode_patient_btn").click().run()
    [b for b in at.button if b.key==f"emergency_{pid}"][0].click().run()
    text=all_text(at)
    assert "NOT notified automatically" in text and "گھر والوں کو خبر کر دی گئی" not in text

def test_streak_and_weekly_chronological(con):
    pid=patient(con); db.add_medicine_with_schedule(con,pid,{"name":"A"},["00:01","00:02"])
    doses=db.list_doses(con)
    db.set_dose_status(con,doses[0]["id"],"Taken"); db.set_dose_status(con,doses[1]["id"],"Skipped",reason="forgot")
    assert db.adherence_streak(con,now=datetime.combine(date.today(),datetime.min.time()).replace(hour=12))==0
    db.set_dose_status(con,doses[1]["id"],"Taken")
    assert db.adherence_streak(con,now=datetime.combine(date.today(),datetime.min.time()).replace(hour=12))==2
    weekly=db.weekly_adherence(con)
    assert [w["date"] for w in weekly]==sorted(w["date"] for w in weekly)
