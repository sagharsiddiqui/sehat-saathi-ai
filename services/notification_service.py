import os, smtplib, urllib.parse
from email.message import EmailMessage
def whatsapp_link(phone,message):
    digits="".join(ch for ch in (phone or "") if ch.isdigit())
    if not digits: return None
    return f"https://wa.me/{digits}?text={urllib.parse.quote(message)}"
def send_email(to,subject,body,config=None):
    cfg=config or {}
    host=cfg.get("SMTP_HOST") or os.environ.get("SMTP_HOST")
    user=cfg.get("SMTP_USER") or os.environ.get("SMTP_USER")
    pw=cfg.get("SMTP_PASSWORD") or os.environ.get("SMTP_PASSWORD")
    sender=cfg.get("SMTP_FROM") or os.environ.get("SMTP_FROM") or user
    if not (host and user and pw and to):
        return False,"Email not configured — alert recorded in app log only."
    try:
        msg=EmailMessage(); msg["From"]=sender; msg["To"]=to; msg["Subject"]=subject; msg.set_content(body)
        with smtplib.SMTP(host,int(cfg.get("SMTP_PORT") or os.environ.get("SMTP_PORT","587")),timeout=20) as s:
            s.starttls(); s.login(user,pw); s.send_message(msg)
        return True,"Email alert sent."
    except Exception as e:
        return False,f"Email failed ({type(e).__name__}) — alert recorded in app log."
def alert_message(dose):
    return (f"🔴 صحت ساتھی الرٹ: {dose['patient_name']} کی دوا {dose['medicine_name']} {dose['strength'] or ''} "
            f"({dose['scheduled_at']}) ابھی تک کنفرم نہیں ہوئی۔ براہ کرم فوراً رابطہ کریں۔\n"
            f"Sehat Saathi Alert: {dose['patient_name']}'s {dose['medicine_name']} {dose['strength'] or ''} "
            f"dose ({dose['scheduled_at']}) is not confirmed yet. Please contact them now.")
