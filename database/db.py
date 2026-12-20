import os, re, sqlite3
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
PKT=ZoneInfo('Asia/Karachi')
def now_pkt():
    return datetime.now(PKT).replace(tzinfo=None)
def today_pkt():
    return now_pkt().date()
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

def normalize_strength(v):
    return re.sub(r"\s+","",str(v or "").strip().lower())
def normalize_phone(v):
    d="".join(ch for ch in str(v or "") if ch.isdigit())
    if d.startswith("0092"): d=d[2:]
    if d.startswith("92") and len(d)>=12: d="0"+d[2:]
    return d
def normalize_email(v): return str(v or "").strip().lower()
def _positive_number(v,label,integer=False):
    if v is None or v=="": return None
    if isinstance(v,bool): raise ValueError(f"{label} must be a positive number.")
    try: n=float(v)
    except (TypeError,ValueError): raise ValueError(f"{label} must be a positive number.")
    if n<=0 or n>100000: raise ValueError(f"{label} must be between 1 and 100000.")
    return int(n) if integer else (int(n) if n.is_integer() else n)
def find_duplicate_medicine(con, patient_id, name, strength=""):
    """Existing active medicine for same patient with same name+strength, or None."""
    rows=con.execute(
        """SELECT m.* FROM medicines m JOIN schedules s ON s.medicine_id=m.id AND s.active=1
           WHERE m.patient_id=? AND LOWER(TRIM(m.name))=LOWER(TRIM(?))""", (patient_id, name or "")).fetchall()
    target=normalize_strength(strength)
    for r in rows:
        if normalize_strength(r["strength"])==target: return r
    return None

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
def csv_safe_value(v):
    return ("'"+str(v)) if isinstance(v,str) and v[:1] in ("=","+","-","@") else v
def missed_reason_label(code):
    for c,ur,en in MISSED_REASONS:
        if c==code: return f"{ur}  |  {en}"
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

def _check_duplicate_contact(con,values,exclude_id=None):
    checks=(("phone",normalize_phone),("family_email",normalize_email),("family_phone",normalize_phone),("family2_email",normalize_email),("family2_phone",normalize_phone))
    rows=con.execute("SELECT * FROM patients").fetchall()
    for field,norm in checks:
        val=norm(values.get(field))
        if not val: continue
        for r in rows:
            if exclude_id is not None and r["id"]==exclude_id: continue
            if norm(r[field])==val:
                raise ValueError(f"A patient with this {field.replace('_',' ')} is already registered.")
def add_patient(con,name,age,gender="",conditions="",phone="",family_name="",family_email="",family_phone="",family2_name="",family2_email="",family2_phone=""):
    name=(name or "").strip()
    if not name: raise ValueError("Patient name is required.")
    if not (family_email or "").strip() or "@" not in family_email:
        raise ValueError("Email is required — alerts are sent there.")
    if not (family_phone or "").strip():
        raise ValueError("Cell number is required — WhatsApp alerts are sent there.")
    if not (1 <= int(age) <= 120): raise ValueError("Age must be between 1 and 120.")
    _check_duplicate_contact(con,{"phone":phone,"family_email":family_email,"family_phone":family_phone,"family2_email":family2_email,"family2_phone":family2_phone})
    cur=con.execute("""INSERT INTO patients(name,age,gender,conditions,phone,family_name,family_email,family_phone,family2_name,family2_email,family2_phone)
        VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(name,int(age),gender,conditions,phone,family_name,family_email,family_phone,family2_name,family2_email,family2_phone))
    con.commit(); return cur.lastrowid

def update_patient(con,pid,**kw):
    allowed={"name","age","gender","conditions","phone","family_name","family_email","family_phone","family2_name","family2_email","family2_phone"}
    items=[(k,v) for k,v in kw.items() if k in allowed]
    if not items: return
    _check_duplicate_contact(con,dict(items),exclude_id=pid)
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
        raise ValueError("دوا کا نام لازمی ہے۔\n\nMedicine name is required — empty name cannot be saved.")
    times=[validate_reminder_time(t) for t in (reminder_times or []) if str(t).strip()]
    if not times:
        raise ValueError("کم از کم ایک یاد دہانی کا وقت لازمی ہے۔\n\nAt least one reminder time is required.")
    if len(set(times))!=len(times):
        raise ValueError("ایک ہی وقت دو بار لکھا گیا ہے۔\n\nDuplicate reminder time given.")
    dup=find_duplicate_medicine(con,patient_id,name,med.get("strength",""))
    if dup:
        raise ValueError(
            f"یہ دوا پہلے سے موجود ہے: {name} {med.get('strength','')} — نقل محفوظ نہیں کی گئی۔ "
            f"(Duplicate medicine blocked: {name} {med.get('strength','')} already exists for this patient. "
            "Deactivate the old schedule first if this is a genuine change.)")
    now=now_pkt().isoformat(timespec="seconds")
    qty=_positive_number(med.get("quantity"),"Quantity")
    qty_rem=_positive_number(med.get("quantity_remaining", qty),"Quantity remaining")
    duration=_positive_number(med.get("duration_days"),"Duration days",integer=True)
    follow=med.get("follow_up_date") or None
    if not follow and med.get("follow_up_after_days"):
        follow=(today_pkt()+timedelta(days=int(_positive_number(med["follow_up_after_days"],"Follow-up days",integer=True)))).isoformat()
    cur=con.execute("""INSERT INTO medicines(patient_id,name,strength,dosage,frequency,timing,instructions,quantity,quantity_remaining,duration_days,follow_up_date,verified_by,verified_at)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",(patient_id,name,med.get("strength",""),med.get("dosage",""),med.get("frequency",""),med.get("timing",""),med.get("instructions",""),qty,qty_rem,duration,follow,verified_by,now))
    mid=cur.lastrowid; sched_ids=[]
    for t in times:
        c=con.execute("INSERT INTO schedules(medicine_id,reminder_time,grace_minutes,active) VALUES(?,?,?,1)",(mid,t,grace_minutes))
        sched_ids.append(c.lastrowid)
    con.commit()
    for sid in sched_ids: create_dose_for_today(con,sid)
    audit(con,"medicine_verified",f"medicine_id={mid} verified_by={verified_by} at={now}")
    return mid,sched_ids

def create_dose_for_today(con,schedule_id,on_date=None):
    row=con.execute("""SELECT s.reminder_time,m.duration_days,m.created_at FROM schedules s
      JOIN medicines m ON m.id=s.medicine_id WHERE s.id=? AND s.active=1""",(schedule_id,)).fetchone()
    if not row: return None
    d=on_date or today_pkt()
    if row["duration_days"]:
        try:
            start=date.fromisoformat(str(row["created_at"])[:10])
            if d>start+timedelta(days=int(row["duration_days"])-1): return None
        except Exception: pass
    scheduled=f"{d.isoformat()}T{row['reminder_time']}:00"
    con.execute("INSERT OR IGNORE INTO doses(schedule_id,dose_date,scheduled_at) VALUES(?,?,?)",(schedule_id,d.isoformat(),scheduled))
    con.commit()
    r=con.execute("SELECT id FROM doses WHERE schedule_id=? AND dose_date=? AND scheduled_at=?",(schedule_id,d.isoformat(),scheduled)).fetchone()
    return r["id"] if r else None

def ensure_today_doses(con):
    for r in con.execute("SELECT id FROM schedules WHERE active=1").fetchall(): create_dose_for_today(con,r["id"])

DOSE_SELECT="""SELECT d.*,s.reminder_time,s.grace_minutes,m.id medicine_id,m.name medicine_name,m.strength,m.dosage,m.frequency,m.timing,m.instructions,s.active schedule_active,m.quantity,m.quantity_remaining,m.duration_days,m.follow_up_date,
 p.id patient_id,p.name patient_name,p.family_name,p.family_email,p.family_phone,p.family2_name,p.family2_email,p.family2_phone
 FROM doses d JOIN schedules s ON s.id=d.schedule_id JOIN medicines m ON m.id=s.medicine_id JOIN patients p ON p.id=m.patient_id"""
def list_doses(con,on_date=None):
    ensure_today_doses(con); d=(on_date or today_pkt()).isoformat()
    return con.execute(DOSE_SELECT+" WHERE d.dose_date=? AND s.active=1 ORDER BY d.scheduled_at",(d,)).fetchall()
def get_dose(con,dose_id): return con.execute(DOSE_SELECT+" WHERE d.id=?",(dose_id,)).fetchone()

DOSE_STATUSES={"Unconfirmed","Taken","Skipped","Snoozed","Missed / Alerted"}
def set_dose_status(con,dose_id,status,method="manual",reason=None):
    if status not in DOSE_STATUSES: raise ValueError(f"Invalid dose status: {status}")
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
        (status,now_pkt().isoformat(timespec="seconds"),method,keep_reason,dose_id)); con.commit()

def snooze_dose(con,dose_id,minutes=10):
    row=con.execute("SELECT status FROM doses WHERE id=?",(dose_id,)).fetchone()
    if not row: raise ValueError("Dose not found.")
    if row["status"] in ("Taken","Skipped"): raise ValueError("Resolved dose cannot be snoozed.")
    minutes=_positive_number(minutes,"Snooze minutes",integer=True)
    until=(now_pkt()+timedelta(minutes=minutes)).isoformat(timespec="seconds")
    con.execute("UPDATE doses SET snoozed_until=?,status='Snoozed' WHERE id=?",(until,dose_id)); con.commit(); return until

def list_schedules(con,active_only=True):
    q="""SELECT s.id,s.reminder_time,s.grace_minutes,s.active,m.name medicine_name,m.strength,m.dosage,m.frequency,m.timing,m.instructions,m.quantity_remaining,m.follow_up_date,p.name patient_name
    FROM schedules s JOIN medicines m ON m.id=s.medicine_id JOIN patients p ON p.id=m.patient_id"""
    if active_only: q+=" WHERE s.active=1"
    return con.execute(q+" ORDER BY p.name,s.reminder_time").fetchall()

def deactivate_schedule(con,sid):
    con.execute("UPDATE schedules SET active=0 WHERE id=?",(sid,)); con.commit()
def reactivate_schedule(con,sid):
    con.execute("UPDATE schedules SET active=1 WHERE id=?",(sid,)); con.commit(); create_dose_for_today(con,sid)

def get_alert(con,dose_id,level,channel):
    return con.execute("SELECT * FROM alerts WHERE dose_id=? AND level=? AND channel=?",
        (dose_id,level,channel)).fetchone()

def record_alert(con,dose_id,level,alert_type,recipient,channel,status,sent_at=None):
    sent_at=sent_at or now_pkt().isoformat(timespec="seconds")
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
        (by,now_pkt().isoformat(timespec="seconds"),alert_id)); con.commit()

def adherence(con,now=None,due_only=False):
    now=now or now_pkt()
    if due_only:
        rows=con.execute("""SELECT d.status,COUNT(*) c FROM doses d JOIN schedules s ON s.id=d.schedule_id
          WHERE s.active=1 AND d.scheduled_at<=? GROUP BY d.status""",(now.isoformat(timespec="seconds"),)).fetchall()
    else:
        rows=con.execute("SELECT status,COUNT(*) c FROM doses GROUP BY status").fetchall()
    counts={r["status"]:r["c"] for r in rows}
    taken=counts.get("Taken",0); total=sum(counts.values())
    pct=round(100*taken/total,1) if total else 0
    if pct==int(pct): pct=int(pct)
    return {"taken":taken,"total":total,"percent":pct,"counts":counts}
def adherence_streak(con,now=None):
    now=now or now_pkt(); streak=0
    rows=con.execute("""SELECT d.status FROM doses d JOIN schedules s ON s.id=d.schedule_id
      WHERE s.active=1 AND d.scheduled_at<=? ORDER BY d.scheduled_at DESC,d.id DESC""",
      (now.isoformat(timespec="seconds"),)).fetchall()
    for r in rows:
        if r["status"]=="Taken": streak+=1
        elif r["status"] in ("Skipped","Missed / Alerted"): break
    return streak

def per_medicine_adherence(con):
    return con.execute("""SELECT p.name patient_name,m.name medicine_name,m.strength,
      SUM(CASE WHEN d.status='Taken' THEN 1 ELSE 0 END) taken,COUNT(d.id) total
      FROM doses d JOIN schedules s ON s.id=d.schedule_id JOIN medicines m ON m.id=s.medicine_id JOIN patients p ON p.id=m.patient_id
      GROUP BY m.id ORDER BY p.name,m.name""").fetchall()

def metrics(con):
    ensure_today_doses(con); today=today_pkt().isoformat()
    q=lambda sql,*a: con.execute(sql,a).fetchone()[0]
    return {"patients":q("SELECT COUNT(*) FROM patients"),
      "medicines":q("SELECT COUNT(DISTINCT m.id) FROM medicines m JOIN schedules s ON s.medicine_id=m.id WHERE s.active=1"),
      "today_doses":q("SELECT COUNT(*) FROM doses d JOIN schedules s ON s.id=d.schedule_id WHERE d.dose_date=? AND s.active=1",today),
      "taken_today":q("SELECT COUNT(*) FROM doses d JOIN schedules s ON s.id=d.schedule_id WHERE d.dose_date=? AND d.status='Taken' AND s.active=1",today)}

def low_stock_medicines(con,days_threshold=3):
    """Active medicines with <= days_threshold days of stock left."""
    rows=con.execute("""SELECT p.name patient_name,p.family_name,p.family_email,p.family_phone,
      m.id medicine_id,m.name medicine_name,m.strength,m.quantity_remaining,COUNT(s.id) per_day
      FROM medicines m JOIN patients p ON p.id=m.patient_id
      JOIN schedules s ON s.medicine_id=m.id AND s.active=1
      WHERE m.quantity_remaining IS NOT NULL GROUP BY m.id""").fetchall()
    out=[]
    for r in rows:
        try: qty=float(r["quantity_remaining"])
        except (TypeError,ValueError): continue
        per_day=max(r["per_day"],1); days=qty/per_day
        if days<=days_threshold:
            out.append({**dict(r),"quantity_remaining":qty,"per_day":per_day,"days_left":round(days,1)})
    return out

def _fmt_num(v):
    try:
        f=float(v); return str(int(f)) if f==int(f) else str(f)
    except (TypeError,ValueError):
        return str(v)

def refill_message(item):
    qty=_fmt_num(item['quantity_remaining']); days=_fmt_num(item['days_left'])
    return (f"⚠️ دوا ختم ہونے والی ہے: {item['patient_name']} کی {item['medicine_name']} {item.get('strength') or ''} "
            f"صرف {qty} گولی باقی ہیں (تقریباً {days} دن)۔ براہ کرم نئی دوا لے آئیں۔\n\n"
            f"Refill warning: {item['patient_name']}'s {item['medicine_name']} has only "
            f"{qty} tablet(s) left (about {days} day(s)). Please refill.")

def record_refill_alerts(con,on_date=None):
    """One refill alert per medicine per day (unique dose+level+channel)."""
    ensure_today_doses(con); today=(on_date or date.today()).isoformat(); created=[]
    for item in low_stock_medicines(con):
        dose=con.execute("""SELECT d.id FROM doses d JOIN schedules s ON s.id=d.schedule_id
          WHERE s.medicine_id=? AND d.dose_date=? ORDER BY d.scheduled_at LIMIT 1""",
          (item["medicine_id"],today)).fetchone()
        if not dose: continue
        row,was_created=record_alert(con,dose["id"],9,"دوا ختم ہونے والی ہے  |  Refill Warning",
            item["family_name"] or item["family_email"] or "Family",f"refill_{today}",
            refill_message(item))
        if was_created: created.append(row)
    return created

def weekly_adherence(con,end_date=None):
    end=end_date or today_pkt(); out=[]
    for i in range(6,-1,-1):
        d=end-timedelta(days=i)
        row=con.execute("""SELECT SUM(CASE WHEN status='Taken' THEN 1 ELSE 0 END) taken,COUNT(*) total
          FROM doses WHERE dose_date=?""",(d.isoformat(),)).fetchone()
        taken=row["taken"] or 0; total=row["total"] or 0
        out.append({"date":d.isoformat(),"day":d.strftime("%a"),"taken":taken,"total":total,
                    "percent":round(100*taken/total,1) if total else None})
    return out

def dose_history(con,limit=100):
    return con.execute(DOSE_SELECT+" ORDER BY d.scheduled_at DESC LIMIT ?",(limit,)).fetchall()

def follow_up_reminders(con,within_days=3,today=None):
    """Course ending or doctor follow-up due within N days (incl. overdue)."""
    today=today or today_pkt(); out=[]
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
      d.scheduled_at LIMIT 1""",(patient_id,today_pkt().isoformat())).fetchone()
    _t=now_pkt().strftime("%d %b %Y, %I:%M %p PKT")
    msg=(f"*🚨 ہنگامی الرٹ — مدد چاہیے*\n"
         f"━━━━━━━━━━━━━━\n"
         f"*مریض:* {patient['name']}\n"
         f"*وقت:* {_t}\n"
         f"*صورتحال:* مریض نے مدد کا بٹن دبایا ہے۔\n"
         f"*کارروائی:* براہ کرم فوراً رابطہ کریں۔\n"
         f"━━━━━━━━━━━━━━\n"
         f"*EMERGENCY ALERT — Help Needed*\n"
         f"*Patient:* {patient['name']}\n"
         f"*Time:* {_t}\n"
         f"*Situation:* The patient pressed the help button.\n"
         f"*Action:* Please contact them immediately.\n"
         f"— صحت ساتھی\n— Sehat Saathi AI")
    recent=con.execute("""SELECT a.* FROM alerts a JOIN doses d ON d.id=a.dose_id
      JOIN schedules s ON s.id=d.schedule_id JOIN medicines m ON m.id=s.medicine_id
      WHERE m.patient_id=? AND a.level=10 AND a.sent_at>=? ORDER BY a.id DESC LIMIT 1""",
      (patient_id,(now_pkt()-timedelta(minutes=1)).isoformat(timespec="seconds"))).fetchone()
    if recent:
        return recent,dose,msg
    if not dose:
        audit(con,"emergency_no_dose",msg); return None,None,msg
    stamp=now_pkt().strftime("%Y%m%d%H%M%S%f")
    row,created=record_alert(con,dose["id"],10,"مدد چاہیے  |  Emergency",
        patient["family_name"] or patient["family_phone"] or "Family",
        f"emergency_{stamp}",msg)
    audit(con,"emergency_alert",msg)
    return row,dose,msg

def list_escalation_candidates(con):
    ensure_today_doses(con)
    return con.execute(DOSE_SELECT+""" WHERE s.active=1 AND d.status IN
      ('Unconfirmed','Snoozed','Missed / Alerted') ORDER BY d.scheduled_at""").fetchall()
def load_demo_data(con):
    existing=con.execute("SELECT id FROM patients WHERE name='Demo Patient'").fetchone()
    if existing: pid=existing["id"]
    else:
        pid=add_patient(con,"Demo Patient",65,"","Demo conditions (sample only)","","Demo Family","demo-family@example.com","923000000000","Demo Family 2","demo-family2@example.com","")
        add_medicine_with_schedule(con,pid,{"name":"Paracetamol","strength":"500 mg","dosage":"1 tablet","frequency":"Twice daily","timing":"After meals","instructions":"Subah aur raat khane ke baad","quantity":20,"duration_days":5,"follow_up_after_days":2},["08:00","20:00"])
        add_medicine_with_schedule(con,pid,{"name":"Cetirizine","strength":"10 mg","dosage":"1 tablet","frequency":"Once daily","timing":"At night","instructions":"Raat ko sone se pehle","quantity":2,"duration_days":5},["22:00"])
    # Demo-only refresh so judges always see refill + follow-up examples.
    con.execute("""UPDATE medicines SET quantity_remaining=2 WHERE patient_id=? AND name='Cetirizine'
      AND (quantity_remaining IS NULL OR quantity_remaining>2)""",(pid,))
    con.execute("""UPDATE medicines SET follow_up_date=? WHERE patient_id=? AND name='Paracetamol'""",
        ((today_pkt()+timedelta(days=2)).isoformat(),pid))
    con.commit(); ensure_today_doses(con)
    # Presenter rerun: reset ONLY demo patient's today doses/alerts/stock.
    con.execute("""DELETE FROM alerts WHERE dose_id IN (SELECT d.id FROM doses d
      JOIN schedules s ON s.id=d.schedule_id JOIN medicines m ON m.id=s.medicine_id
      WHERE m.patient_id=? AND d.dose_date=?)""",(pid,today_pkt().isoformat()))
    con.execute("""UPDATE doses SET status='Unconfirmed',confirmed_at=NULL,input_method=NULL,
      snoozed_until=NULL,escalation_level=0,missed_reason=NULL WHERE dose_date=? AND schedule_id IN
      (SELECT s.id FROM schedules s JOIN medicines m ON m.id=s.medicine_id WHERE m.patient_id=?)""",
      (today_pkt().isoformat(),pid))
    con.execute("UPDATE medicines SET quantity_remaining=20 WHERE patient_id=? AND name='Paracetamol'",(pid,))
    con.execute("UPDATE medicines SET quantity_remaining=2 WHERE patient_id=? AND name='Cetirizine'",(pid,))
    # Seed past week so reports/chart show adherence for judges.
    for back in range(1,7):
        day=(today_pkt()-timedelta(days=back)).isoformat()
        for sch in con.execute("SELECT s.id,s.reminder_time FROM schedules s JOIN medicines m ON m.id=s.medicine_id WHERE m.patient_id=?",(pid,)).fetchall():
            st='Taken' if back%3 else 'Skipped'
            con.execute("INSERT OR IGNORE INTO doses(schedule_id,dose_date,reminder_time,scheduled_at,status,confirmed_at,input_method) VALUES(?,?,?,?,?,?,?)",
                (sch["id"],day,sch["reminder_time"],f"{day} {sch['reminder_time']}:00",st,f"{day} {sch['reminder_time']}:05" if st=='Taken' else None,'manual' if st=='Taken' else None))
    con.commit(); record_refill_alerts(con); return pid
