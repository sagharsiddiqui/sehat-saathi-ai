from datetime import datetime, timedelta

from database import db
from services.notification_service import send_email, alert_message, alert_email_html, whatsapp_link

LEVELS={1:"Patient reminder repeated",2:"Family Alert",3:"Second contact escalation",4:"Repeat reminder 1 (no acknowledgement)",5:"Repeat reminder 2 (no acknowledgement)"}
REPEAT_AFTER_MINUTES=60
MAX_REPEATS=2
LEVEL3_AFTER_MINUTES=30

def _family_alert(con,dose,level,recipient_name,recipient_email,recipient_phone,email_config=None,now=None):
    """Record/send one alert level. Idempotent: an existing alert row for the
    same dose+level+channel is never re-sent (no duplicate emails)."""
    msg=alert_message(dose); results=[]
    row,created=db.record_alert(con,dose["id"],level,LEVELS[level],recipient_name or "Family","in_app","Recorded in family dashboard",sent_at=now.isoformat(timespec="seconds") if now else None)
    results.append((row,created,"In-app family alert recorded."))
    if recipient_email:
        existing=db.get_alert(con,dose["id"],level,"email")
        if existing:
            results.append((existing,False,"Email alert already recorded earlier — not re-sent."))
        else:
            subject=f"🔴 Sehat Saathi Alert — {dose['patient_name']}: {dose['medicine_name']} dose not confirmed"
            ok,note=send_email(recipient_email,subject,msg,email_config,html_body=alert_email_html(dose))
            row2,created2=db.record_alert(con,dose["id"],level,LEVELS[level],recipient_email,"email",note,sent_at=now.isoformat(timespec="seconds") if now else None)
            results.append((row2,created2,note))
    link=whatsapp_link(recipient_phone,msg)
    if link:
        row3,created3=db.record_alert(con,dose["id"],level,LEVELS[level],recipient_phone,"whatsapp_click_to_send","WhatsApp click-to-send link ready (not auto-sent)",sent_at=now.isoformat(timespec="seconds") if now else None)
        results.append((row3,created3,link))
    return results

def _level3_due(con,dose_id,now,level3_after_minutes):
    """Level 3 fires only if Level 2 family alert is still unacknowledged
    after the timeout. Returns True/False."""
    lvl2=db.get_alert(con,dose_id,2,"in_app")
    if not lvl2 or lvl2["acknowledged_at"]:
        return False
    try:
        sent=datetime.fromisoformat(str(lvl2["sent_at"]).replace(" ","T"))
    except Exception:
        return False
    return now >= sent + timedelta(minutes=level3_after_minutes)

def escalate_dose(con,dose_id,email_config=None,simulate=False,now=None,
                  level3_after_minutes=LEVEL3_AFTER_MINUTES):
    """Run escalation ladder. Idempotent per level/channel (no spam duplicates).

    Real (worker) mode: Level 1 + Level 2 immediately; Level 3 second-contact
    only after Level 2 stays unacknowledged for level3_after_minutes.
    Simulate mode (demo button): full ladder shown live in seconds, labelled
    as simulation — it does not wait for acknowledgement/timeout.
    """
    dose=db.get_dose(con,dose_id)
    if not dose: raise ValueError("Dose not found.")
    if dose["status"] in ("Taken","Skipped") or not dose["schedule_active"]: return []
    now=now or db.now_pkt()
    steps=[]
    row,created=db.record_alert(con,dose_id,1,LEVELS[1],dose["patient_name"],"in_app","Patient reminder repeated",sent_at=now.isoformat(timespec="seconds"))
    steps.append({"level":1,"label":LEVELS[1],"created":created,"note":"Patient ko dobara Urdu reminder bheja gaya (in-app)."})
    for row,created,note in _family_alert(con,dose,2,dose["family_name"],dose["family_email"],dose["family_phone"],email_config,now=now):
        steps.append({"level":2,"label":LEVELS[2],"created":created,"note":note,"alert_id":row["id"] if row else None})
    has_second=bool(dose["family2_email"] or dose["family2_phone"] or dose["family2_name"])
    if has_second and (simulate or _level3_due(con,dose_id,now,level3_after_minutes)):
        for row,created,note in _family_alert(con,dose,3,dose["family2_name"],dose["family2_email"],dose["family2_phone"],email_config,now=now):
            note_out=note
            if simulate:
                note_out=(note+" [Simulation: asal system mein ye dusra alert tab jata hai jab pehla "
                          f"family alert {level3_after_minutes} minute tak acknowledge na ho.]")
            steps.append({"level":3,"label":LEVELS[3],"created":created,"note":note_out,"alert_id":row["id"] if row else None})
    # Repeat reminders: max 2, one hour apart, only while unacknowledged.
    lvl2=db.get_alert(con,dose_id,2,"in_app")
    if lvl2 and not lvl2["acknowledged_at"] and not simulate:
        try:
            base=datetime.fromisoformat(str(lvl2["sent_at"]).replace(" ","T"))
        except Exception:
            base=None
        if base:
            for i in range(1,MAX_REPEATS+1):
                if now >= base+timedelta(minutes=30+REPEAT_AFTER_MINUTES*i):
                    for row,created,note in _family_alert(con,dose,3+i,dose["family_name"],dose["family_email"],dose["family_phone"],email_config,now=now):
                        steps.append({"level":3+i,"label":LEVELS[3+i],"created":created,"note":note,"alert_id":row["id"] if row else None})
    if dose["status"] not in ("Taken","Skipped"):
        con.execute("UPDATE doses SET status='Missed / Alerted' WHERE id=?",(dose_id,)); con.commit()
    return steps

def acknowledge(con,alert_id,by="Family"):
    db.acknowledge_alert(con,alert_id,by)
