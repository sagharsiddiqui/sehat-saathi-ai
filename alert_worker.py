#!/usr/bin/env python3
"""Standalone alert worker — separable from Streamlit UI.

Run every 5 minutes via cron / GitHub Actions / Render/Railway worker so family
alerts can fire even when nobody has the Streamlit app open.

IMPORTANT HONEST LIMITATION: this worker needs access to the SAME database as
the UI. With local SQLite on Streamlit Cloud, a separate worker cannot see the
app's DB while it sleeps. Production fix: cloud DB (Supabase/Postgres) shared
by UI + worker. See README 'Production alert architecture'.
"""
import os, sys
from database import db
from services.scheduler_service import check_due_and_escalate

def main():
    con=db.init_db(os.environ.get("SEHAT_DB_PATH"))
    cfg={k:os.environ.get(k) for k in ("SMTP_HOST","SMTP_PORT","SMTP_USER","SMTP_PASSWORD","SMTP_FROM")}
    acted=check_due_and_escalate(con,email_config=cfg)
    print(f"Checked doses. Escalated {len(acted)} dose(s).")
    for a in acted: print(f"- dose {a['dose_id']}: {a['patient']} / {a['medicine']} -> {len(a['steps'])} alert step(s)")
    return 0
if __name__=="__main__":
    sys.exit(main())
