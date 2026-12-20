from datetime import datetime, timedelta
from database import db
from agents.family_alert_agent import escalate_dose

def check_due_and_escalate(con,now=None,email_config=None):
    """Separable from UI. Called by alert_worker.py (cron) or manually in app.

    - Unconfirmed/Snoozed doses past scheduled time + grace -> Level 1 + 2.
    - Already-alerted (Missed / Alerted) doses are revisited so Level 3
      second-contact escalation can fire once Level 2 has stayed
      unacknowledged past its timeout (see family_alert_agent).
    Only doses where a NEW alert step was created are reported as acted on.
    """
    now=now or db.now_pkt(); acted=[]
    db.ensure_today_doses(con)
    for dose in db.list_escalation_candidates(con):
        if dose["status"] in ("Unconfirmed","Snoozed"):
            try: scheduled=datetime.fromisoformat(dose["scheduled_at"])
            except Exception: continue
            due_at=scheduled+timedelta(minutes=int(dose["grace_minutes"] or 30))
            if dose["snoozed_until"]:
                try: due_at=max(due_at,datetime.fromisoformat(dose["snoozed_until"]))
                except Exception: pass
            if now<due_at: continue
        elif dose["status"]=="Missed / Alerted":
            pass  # revisit for ack-gated Level 3; escalate_dose decides
        else:
            continue
        steps=escalate_dose(con,dose["id"],email_config=email_config,now=now)
        if any(s.get("created") for s in steps):
            acted.append({"dose_id":dose["id"],"patient":dose["patient_name"],"medicine":dose["medicine_name"],"steps":steps})
    return acted
