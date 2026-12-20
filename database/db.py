import os, re, sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

def validate_reminder_time(t):
    """Return normalized HH:MM or raise ValueError (Urdu + English)."""
    s = str(t or "").strip()
    m = re.fullmatch(r"([01]\d|2[0-3]):([0-5]\d)", s)
    if not m:
        raise ValueError(
            f"غلط وقت: '{s}' — وقت 00:00 سے 23:59 کے درمیان HH:MM میں لکھیں، مثلاً 08:00۔ "
            f"(Invalid reminder time '{s}': use HH:MM between 00:00 and 23:59, e.g. 08:00.)")
    return s

def find_duplicate_medicine(con, patient_id, name, strength=""):
    """Existing active medicine for same patient with same name+strength, or None."""
    return con.execute(
        """SELECT m.* FROM medicines m JOIN schedules s ON s.medicine_id=m.id AND s.active=1
           WHERE m.patient_id=? AND LOWER(TRIM(m.name))=LOWER(TRIM(?))
             AND LOWER(TRIM(COALESCE(m.strength,'')))=LOWER(TRIM(COALESCE(?,'') ))
           LIMIT 1""", (patient_id, name or "", strength or "")).fetchone()

def list_patient_medicines(con, patient_id, active_only=True):
    q = "SELECT DISTINCT m.* FROM medicines m"
    if active_only:
        q += " JOIN schedules s ON s.medicine_id=m.id AND s.active=1"
    return con.execute(q + " WHERE m.patient_id=? ORDER BY m.id", (patient_id,)).fetchall()

def db_path():
    p = os.environ.get("SEHAT_DB_PATH")
    if p: return p
    return str(Path(__file__).resolve().parent.parent / "data" / "sehat_saathi.db")

def connect(path=None):
    path = path or db_path()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, check_same_thread=False); con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con

SCHEMA = """
CREATE TABLE IF NOT EXISTS patients(
 id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, age INTEGER NOT NULL,
 gender TEXT, conditions TEXT, phone TEXT, family_name TEXT, family_email TEXT,
 family_phone TEXT, family2_name TEXT, family2_email TEXT, family2_phone TEXT,
 created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS medicines(
 id INTEGER PRIMARY KEY AUTOINCREMENT, patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
 name TEXT NOT NULL, strength TEXT, dosage TEXT, frequency TEXT, timing TEXT,
 instructions TEXT, quantity INTEGER, quantity_remaining INTEGER,
 duration_days INTEGER, follow_up_date TEXT, verified_by TEXT, verified_at TEXT,
 created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS schedules(
 id INTEGER PRIMARY KEY AUTOINCREMENT, medicine_id INTEGER NOT NULL REFERENCES medicines(id) ON DELETE CASCADE,
 reminder_time TEXT NOT NULL, grace_minutes INTEGER DEFAULT 30, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS doses(
 id INTEGER PRIMARY KEY AUTOINCREMENT, schedule_id INTEGER NOT NULL REFERENCES schedules(id) ON DELETE CASCADE,
 dose_date TEXT NOT NULL, scheduled_at TEXT NOT NULL, status TEXT DEFAULT 'Unconfirmed',
 confirmed_at TEXT, input_method TEXT, snoozed_until TEXT, escalation_level INTEGER DEFAULT 0,
 missed_reason TEXT,
 UNIQUE(schedule_id, dose_date, scheduled_at));
CREATE TABLE IF NOT EXISTS alerts(
 id INTEGER PRIMARY KEY AUTOINCREMENT, dose_id INTEGER NOT NULL REFERENCES doses(id) ON DELETE CASCADE,
 level INTEGER NOT NULL, alert_type TEXT NOT NULL, recipient TEXT, channel TEXT,
 status TEXT, sent_at TEXT DEFAULT CURRENT_TIMESTAMP, acknowledged_by TEXT, acknowledged_at TEXT,
 UNIQUE(dose_id, level, channel));
CREATE TABLE IF NOT EXISTS audit_log(
 id INTEGER PRIMARY KEY AUTOINCREMENT, event TEXT, detail TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
"""
MISSED_REASONS=[
 ("forgot","بھول گیا","Forgot"),
 ("out_of_stock","دوا ختم تھی","Medicine finished"),
 ("unwell","طبیعت خراب تھی","Feeling unwell"),
 ("away","باہر تھا","Was away"),
 ("other","دیگر","Other"),
]
def missed_reason_label(code):
    for c,ur,en in MISSED_REASONS:
        if c==code: return f"{ur} ({en})"
    return code or "—"

def _migrate(con):
    """Migration-safe column adds for databases created before these features."""
    med_cols={r[1] for r in con.execute("PRAGMA table_info(medicines)")}
    for col,typ in (("quantity_remaining","INTEGER"),("duration_days","INTEGER"),("follow_up_date","TEXT")):
        if col not in med_cols: con.execute(f"ALTER TABLE medicines ADD COLUMN {col} {typ}")
    dose_cols={r[1] for r in con.execute("PRAGMA table_info(doses)")}
    if "missed_reason" not in dose_cols:
        con.execute("ALTER TABLE doses ADD COLUMN missed_reason TEXT")
    con.execute("UPDATE medicines SET quantity_remaining=quantity WHERE quantity_remaining IS NULL AND quantity IS NOT NULL")
    con.commit()

def init_db(path=None):
    con=connect(path); con.executescript(SCHEMA); _migrate(con); con.commit(); return con

def audit(con,event,detail=""):
    con.execute("INSERT INTO audit_log(event,detail) VALUES(?,?)",(event,detail)); con.commit()

def add_patient(con,name,age,gender="",conditions="",phone="",family_name="",family_email="",family_phone="",family2_name="",family2_email="",family2_phone=""):
    name=(name or "").strip()
    if not name: raise ValueError("Patient name is required.")
    if not (1 <= int(age) <= 120): raise ValueError("Age must be between 1 and 120.")
    for field,val in (("phone",phone),("family_email",family_email)):
        if val and con.execute(f"SELECT 1 FROM patients WHERE {field}=?",(val,)).fetchone():
            raise ValueError(f"A patient with this {field.replace('_',' ')} is already registered.")
    cur=con.execute("""INSERT INTO patients(name,age,gender,conditions,phone,family_name,family_email,family_phone,family2_name,family2_email,family2_phone)
        VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(name,int(age),gender,conditions,phone,family_name,family_email,family_phone,family2_name,family2_email,family2_phone))
    con.commit(); return cur.lastrowid

def update_patient(con,pid,**kw):
    allowed={"name","age","gender","conditions","phone","family_name","family_email","family_phone","family2_name","family2_email","family2_phone"}
    items=[(k,v) for k,v in kw.items() if k in allowed]
    if "name" in kw and not str(kw["name"]).strip(): raise ValueError("Patient name is required.")
    if "age" in kw and not (1<=int(kw["age"])<=120): raise ValueError("Age must be between 1 and 120.")
    con.execute(f"UPDATE patients SET {','.join(k+'=?' for k,_ in items)} WHERE id=?",[v for _,v in items]+[pid]); con.commit()

def delete_patient(con,pid):
    con.execute("DELETE FROM patients WHERE id=?",(pid,)); con.commit()

def list_patients(con,search=""):
    if search: return con.execute("SELECT * FROM patients WHERE name LIKE ? ORDER BY id",(f"%{search}%",)).fetchall()
    return con.execute("SELECT * FROM patients ORDER BY id").fetchall()

def get_patient(con,pid): return con.execute("SELECT * FROM patients WHERE id=?",(pid,)).fetchone()

def add_medicine_with_schedule(con,patient_id,med,reminder_times,grace_minutes=30,verified_by="Caregiver"):
    name=str(med.get("name") or "").strip()
    if not name:
        raise ValueError("دوا کا نام لازمی ہے۔ (Medicine name is required — empty name cannot be saved.)")
    times=[validate_reminder_time(t) for t in (reminder_times or []) if str(t).strip()]
    if not times:
        raise ValueError("کم از کم ایک یاد دہانی کا وقت لازمی ہے۔ (At least one reminder time is required.)")
    if len(set(times))!=len(times):
        raise ValueError("ایک ہی وقت دو بار لکھا گیا ہے۔ (Duplicate reminder time given.)")
    dup=find_duplicate_medicine(con,patient_id,name,med.get("strength",""))
    if dup:
        raise ValueError(
            f"یہ دوا پہلے سے موجود ہے: {name} {med.get('strength','')} — نقل محفوظ نہیں کی گئی۔ "
            f"(Duplicate medicine blocked: {name} {med.get('strength','')} already exists for this patient. "
            "Deactivate the old schedule first if this is a genuine change.)")
    now=datetime.now().isoformat(timespec="seconds")
    qty=med.get("quantity")
    qty_rem=med.get("quantity_remaining", qty)
    follow=med.get("follow_up_date") or None
    if not follow and med.get("follow_up_after_days"):
        follow=(date.today()+timedelta(days=int(med["follow_up_after_days"]))).isoformat()
    cur=con.execute("""INSERT INTO medicines(patient_id,name,strength,dosage,frequency,timing,instructions,quantity,quantity_remaining,duration_days,follow_up_date,verified_by,verified_at)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",(patient_id,name,med.get("strength",""),med.get("dosage",""),med.get("frequency",""),med.get("timing",""),med.get("instructions",""),qty,qty_rem,med.get("duration_days") or None,follow,verified_by,now))
    mid=cur.lastrowid; sched_ids=[]
    for t in times:
        c=con.execute("INSERT INTO schedules(medicine_id,reminder_time,grace_minutes,active) VALUES(?,?,?,1)",(mid,t,grace_minutes))
        sched_ids.append(c.lastrowid)
    con.commit()
    for sid in sched_ids: create_dose_for_today(con,sid)
    audit(con,"medicine_verified",f"medicine_id={mid} verified_by={verified_by} at={now}")
    return mid,sched_ids

def create_dose_for_today(con,schedule_id,on_date=None):
    row=con.execute("SELECT reminder_time FROM schedules WHERE id=? AND active=1",(schedule_id,)).fetchone()
    if not row: return None
    d=on_date or date.today()
    scheduled=f"{d.isoformat()}T{row['reminder_time']}:00"
    con.execute("INSERT OR IGNORE INTO doses(schedule_id,dose_date,scheduled_at) VALUES(?,?,?)",(schedule_id,d.isoformat(),scheduled))
    con.commit()
    r=con.execute("SELECT id FROM doses WHERE schedule_id=? AND dose_date=? AND scheduled_at=?",(schedule_id,d.isoformat(),scheduled)).fetchone()
    return r["id"] if r else None

def ensure_today_doses(con):
    for r in con.execute("SELECT id FROM schedules WHERE active=1").fetchall(): create_dose_for_today(con,r["id"])

DOSE_SELECT="""SELECT d.*,s.reminder_time,s.grace_minutes,m.id medicine_id,m.name medicine_name,m.strength,m.dosage,m.frequency,m.timing,m.instructions,m.quantity,m.quantity_remaining,m.duration_days,m.follow_up_date,
 p.id patient_id,p.name patient_name,p.family_name,p.family_email,p.family_phone,p.family2_name,p.family2_email,p.family2_phone
 FROM doses d JOIN schedules s ON s.id=d.schedule_id JOIN medicines m ON m.id=s.medicine_id JOIN patients p ON p.id=m.patient_id"""
def list_doses(con,on_date=None):
    ensure_today_doses(con); d=(on_date or date.today()).isoformat()
    return con.execute(DOSE_SELECT+" WHERE d.dose_date=? ORDER BY d.scheduled_at",(d,)).fetchall()
def get_dose(con,dose_id): return con.execute(DOSE_SELECT+" WHERE d.id=?",(dose_id,)).fetchone()

def set_dose_status(con,dose_id,status,method="manual",reason=None):
    row=con.execute("""SELECT d.status,m.id medicine_id FROM doses d JOIN schedules s ON s.id=d.schedule_id
      JOIN medicines m ON m.id=s.medicine_id WHERE d.id=?""",(dose_id,)).fetchone()
    if not row: raise ValueError("Dose not found.")
    old=row["status"]
    if status=="Taken" and old!="Taken":
        con.execute("UPDATE medicines SET quantity_remaining=MAX(0,quantity_remaining-1) WHERE id=? AND quantity_remaining IS NOT NULL",(row["medicine_id"],))
    elif old=="Taken" and status!="Taken":
        con.execute("UPDATE medicines SET quantity_remaining=quantity_remaining+1 WHERE id=? AND quantity_remaining IS NOT NULL",(row["medicine_id"],))
    keep_reason=reason if status in ("Skipped","Missed / Alerted") else None
    con.execute("UPDATE doses SET status=?,confirmed_at=?,input_method=?,missed_reason=? WHERE id=?",
        (status,datetime.now().isoformat(timespec="seconds"),method,keep_reason,dose_id)); con.commit()

def snooze_dose(con,dose_id,minutes=10):
    until=(datetime.now()+timedelta(minutes=minutes)).isoformat(timespec="seconds")
    con.execute("UPDATE doses SET snoozed_until=?,status='Snoozed' WHERE id=?",(until,dose_id)); con.commit(); return until

def list_schedules(con,active_only=True):
    q="""SELECT s.id,s.reminder_time,s.grace_minutes,s.active,m.name medicine_name,m.strength,m.dosage,m.frequency,m.timing,m.instructions,m.quantity_remaining,m.follow_up_date,p.name patient_name
    FROM schedules s JOIN medicines m ON m.id=s.medicine_id JOIN patients p ON p.id=m.patient_id"""
    if active_only: q+=" WHERE s.active=1"
    return con.execute(q+" ORDER BY p.name,s.reminder_time").fetchall()

def deactivate_schedule(con,sid):
    con.execute("UPDATE schedules SET active=0 WHERE id=?",(sid,)); con.commit()

def get_alert(con,dose_id,level,channel):
    return con.execute("SELECT * FROM alerts WHERE dose_id=? AND level=? AND channel=?",
        (dose_id,level,channel)).fetchone()

def record_alert(con,dose_id,level,alert_type,recipient,channel,status,sent_at=None):
    sent_at=sent_at or datetime.now().isoformat(timespec="seconds")
    cur=con.execute("INSERT OR IGNORE INTO alerts(dose_id,level,alert_type,recipient,channel,status,sent_at) VALUES(?,?,?,?,?,?,?)",
        (dose_id,level,alert_type,recipient,channel,status,sent_at)); con.commit()
    created=cur.rowcount>0
    row=con.execute("SELECT * FROM alerts WHERE dose_id=? AND level=? AND channel=?",(dose_id,level,channel)).fetchone()
    if created and level<=3:
        con.execute("UPDATE doses SET escalation_level=MAX(escalation_level,?) WHERE id=?",(level,dose_id)); con.commit()
    return row,created

def list_alerts(con,limit=50):
    return con.execute("""SELECT a.*,p.name patient_name,m.name medicine_name,d.scheduled_at FROM alerts a
      JOIN doses d ON d.id=a.dose_id JOIN schedules s ON s.id=d.schedule_id JOIN medicines m ON m.id=s.medicine_id
      JOIN patients p ON p.id=m.patient_id ORDER BY a.id DESC LIMIT ?""",(limit,)).fetchall()

def acknowledge_alert(con,alert_id,by="Family"):
    con.execute("UPDATE alerts SET status='Acknowledged',acknowledged_by=?,acknowledged_at=? WHERE id=?",
        (by,datetime.now().isoformat(timespec="seconds"),alert_id)); con.commit()

def adherence(con):
    rows=con.execute("SELECT status,COUNT(*) c FROM doses GROUP BY status").fetchall()
    counts={r["status"]:r["c"] for r in rows}
    taken=counts.get("Taken",0); total=sum(counts.values())
    pct=round(100*taken/total,1) if total else 0.0
    return {"taken":taken,"total":total,"percent":pct,"counts":counts}

def per_medicine_adherence(con):
    return con.execute("""SELECT p.name patient_name,m.name medicine_name,m.strength,
      SUM(CASE WHEN d.status='Taken' THEN 1 ELSE 0 END) taken,COUNT(d.id) total
      FROM doses d JOIN schedules s ON s.id=d.schedule_id JOIN medicines m ON m.id=s.medicine_id JOIN patients p ON p.id=m.patient_id
      GROUP BY m.id ORDER BY p.name,m.name""").fetchall()

def metrics(con):
    ensure_today_doses(con); today=date.today().isoformat()
    q=lambda sql,*a: con.execute(sql,a).fetchone()[0]
    return {"patients":q("SELECT COUNT(*) FROM patients"),
      "medicines":q("SELECT COUNT(DISTINCT m.id) FROM medicines m JOIN schedules s ON s.medicine_id=m.id WHERE s.active=1"),
      "today_doses":q("SELECT COUNT(*) FROM doses WHERE dose_date=?",today),
      "taken_today":q("SELECT COUNT(*) FROM doses WHERE dose_date=? AND status='Taken'",today)}

def low_stock_medicines(con,days_threshold=3):
    """Active medicines with <= days_threshold days of stock left."""
    rows=con.execute("""SELECT p.name patient_name,p.family_name,p.family_email,p.family_phone,
      m.id medicine_id,m.name medicine_name,m.strength,m.quantity_remaining,COUNT(s.id) per_day
      FROM medicines m JOIN patients p ON p.id=m.patient_id
      JOIN schedules s ON s.medicine_id=m.id AND s.active=1
      WHERE m.quantity_remaining IS NOT NULL GROUP BY m.id""").fetchall()
    out=[]
    for r in rows:
        per_day=max(r["per_day"],1); days=r["quantity_remaining"]/per_day
        if days<=days_threshold:
            out.append({**dict(r),"per_day":per_day,"days_left":round(days,1)})
    return out

def refill_message(item):
    return (f"⚠️ دوا ختم ہونے والی ہے: {item['patient_name']} کی {item['medicine_name']} {item.get('strength') or ''} "
            f"صرف {item['quantity_remaining']} گولی باقی ہیں (تقریباً {item['days_left']} دن)۔ براہ کرم نئی دوا لے آئیں۔\n"
            f"Refill warning: {item['patient_name']}'s {item['medicine_name']} has only "
            f"{item['quantity_remaining']} tablet(s) left (about {item['days_left']} day(s)). Please refill.")

def record_refill_alerts(con,on_date=None):
    """One refill alert per medicine per day (unique dose+level+channel)."""
    ensure_today_doses(con); today=(on_date or date.today()).isoformat(); created=[]
    for item in low_stock_medicines(con):
        dose=con.execute("""SELECT d.id FROM doses d JOIN schedules s ON s.id=d.schedule_id
          WHERE s.medicine_id=? AND d.dose_date=? ORDER BY d.scheduled_at LIMIT 1""",
          (item["medicine_id"],today)).fetchone()
        if not dose: continue
        row,was_created=record_alert(con,dose["id"],9,"Refill Warning — دوا ختم ہونے والی ہے",
            item["family_name"] or item["family_email"] or "Family",f"refill_{today}",
            refill_message(item))
        if was_created: created.append(row)
    return created

def weekly_adherence(con,end_date=None):
    end=end_date or date.today(); out=[]
    for i in range(6,-1,-1):
        d=end-timedelta(days=i)
        row=con.execute("""SELECT SUM(CASE WHEN status='Taken' THEN 1 ELSE 0 END) taken,COUNT(*) total
          FROM doses WHERE dose_date=?""",(d.isoformat(),)).fetchone()
        taken=row["taken"] or 0; total=row["total"] or 0
        out.append({"date":d.isoformat(),"day":d.strftime("%a"),"taken":taken,"total":total,
                    "percent":round(100*taken/total,1) if total else 0.0})
    return out

def dose_history(con,limit=100):
    return con.execute(DOSE_SELECT+" ORDER BY d.scheduled_at DESC LIMIT ?",(limit,)).fetchall()

def follow_up_reminders(con,within_days=3,today=None):
    """Course ending or doctor follow-up due within N days (incl. overdue)."""
    today=today or date.today(); out=[]
    rows=con.execute("""SELECT p.name patient_name,m.id medicine_id,m.name medicine_name,m.strength,
      m.duration_days,m.follow_up_date,m.created_at FROM medicines m
      JOIN patients p ON p.id=m.patient_id
      JOIN schedules s ON s.medicine_id=m.id AND s.active=1 GROUP BY m.id""").fetchall()
    for r in rows:
        due=None; kind=None
        if r["follow_up_date"]:
            try: due=date.fromisoformat(str(r["follow_up_date"])[:10]); kind="follow_up"
            except ValueError: pass
        if due is None and r["duration_days"]:
            try:
                start=date.fromisoformat(str(r["created_at"])[:10])
                due=start+timedelta(days=int(r["duration_days"])-1); kind="course_end"
            except (ValueError,TypeError): pass
        if due and due<=today+timedelta(days=within_days):
            out.append({**dict(r),"due_date":due.isoformat(),"kind":kind,
                        "days_until":(due-today).days})
    return sorted(out,key=lambda x:x["due_date"])

def create_emergency_alert(con,patient_id):
    """Patient pressed مدد چاہیے. Logs a family alert (attached to today's
    nearest dose so it appears in the alert log) and returns (row, dose)."""
    patient=get_patient(con,patient_id)
    if not patient: raise ValueError("Patient not found.")
    ensure_today_doses(con)
    dose=con.execute(DOSE_SELECT+""" WHERE p.id=? ORDER BY
      CASE WHEN d.dose_date=? THEN 0 ELSE 1 END,
      CASE WHEN d.status IN ('Unconfirmed','Snoozed','Missed / Alerted') THEN 0 ELSE 1 END,
      d.scheduled_at LIMIT 1""",(patient_id,date.today().isoformat())).fetchone()
    msg=(f"🚨 مدد چاہیے: {patient['name']} نے مدد کا بٹن دبایا ہے۔ براہ کرم فوراً رابطہ کریں۔\n"
         f"Emergency: {patient['name']} pressed the help button. Please contact them now.")
    if not dose:
        audit(con,"emergency_no_dose",msg); return None,None,msg
    stamp=datetime.now().strftime("%Y%m%d%H%M%S%f")
    row,created=record_alert(con,dose["id"],10,"Emergency — مدد چاہیے",
        patient["family_name"] or patient["family_phone"] or "Family",
        f"emergency_{stamp}",msg)
    audit(con,"emergency_alert",msg)
    return row,dose,msg

def load_demo_data(con):
    existing=con.execute("SELECT id FROM patients WHERE name='Demo Patient'").fetchone()
    if existing: pid=existing["id"]
    else:
        pid=add_patient(con,"Demo Patient",65,"","Demo conditions (sample only)","","Demo Family","demo-family@example.com","","Demo Family 2","demo-family2@example.com","")
        add_medicine_with_schedule(con,pid,{"name":"Paracetamol","strength":"500 mg","dosage":"1 tablet","frequency":"Twice daily","timing":"After meals","instructions":"Subah aur raat khane ke baad","quantity":20,"duration_days":5,"follow_up_after_days":2},["08:00","20:00"])
        add_medicine_with_schedule(con,pid,{"name":"Cetirizine","strength":"10 mg","dosage":"1 tablet","frequency":"Once daily","timing":"At night","instructions":"Raat ko sone se pehle","quantity":2,"duration_days":5},["22:00"])
    # Demo-only refresh so judges always see refill + follow-up examples.
    con.execute("""UPDATE medicines SET quantity_remaining=2 WHERE patient_id=? AND name='Cetirizine'
      AND (quantity_remaining IS NULL OR quantity_remaining>2)""",(pid,))
    con.execute("""UPDATE medicines SET follow_up_date=? WHERE patient_id=? AND name='Paracetamol'""",
        ((date.today()+timedelta(days=2)).isoformat(),pid))
    con.commit(); ensure_today_doses(con); record_refill_alerts(con); return pid
