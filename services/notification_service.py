import html, os, smtplib, urllib.parse
from datetime import datetime
from email.message import EmailMessage

def _digits(phone):
    return "".join(ch for ch in (phone or "") if ch.isdigit())
def whatsapp_link(phone,message):
    digits=_digits(phone)
    if not digits: return None
    return f"https://wa.me/{digits}?text={urllib.parse.quote(message)}"
def whatsapp_app_link(phone,message):
    """Direct WhatsApp app deep link (no app/web chooser prompt)."""
    digits=_digits(phone)
    if not digits: return None
    return f"whatsapp://send?phone={digits}&text={urllib.parse.quote(message)}"
def whatsapp_web_link(phone,message):
    """WhatsApp Web fallback (opens logged-in web session directly)."""
    digits=_digits(phone)
    if not digits: return None
    return f"https://web.whatsapp.com/send?phone={digits}&text={urllib.parse.quote(message)}"

def send_email(to,subject,body,config=None,html_body=None):
    cfg=config or {}
    host=cfg.get("SMTP_HOST") or os.environ.get("SMTP_HOST")
    user=cfg.get("SMTP_USER") or os.environ.get("SMTP_USER")
    pw=cfg.get("SMTP_PASSWORD") or os.environ.get("SMTP_PASSWORD")
    sender=cfg.get("SMTP_FROM") or os.environ.get("SMTP_FROM") or user
    if not (host and user and pw and to):
        return False,"Email not configured — alert recorded in app log only."
    try:
        msg=EmailMessage(); msg["From"]=sender; msg["To"]=to; msg["Subject"]=subject
        msg.set_content(body)
        if html_body:
            msg.add_alternative(html_body,subtype="html")
        with smtplib.SMTP(host,int(cfg.get("SMTP_PORT") or os.environ.get("SMTP_PORT","587")),timeout=20) as s:
            s.starttls(); s.login(user,pw); s.send_message(msg)
        return True,"Email alert sent."
    except Exception as e:
        return False,f"Email failed ({type(e).__name__}) — alert recorded in app log."

def _dose_time(dose):
    raw=str(dose["scheduled_at"] or "")
    try:
        return datetime.fromisoformat(raw.replace(" ","T")).strftime("%d %b %Y, %I:%M %p PKT")
    except Exception:
        return raw

def _medicine(dose):
    return f"{dose['medicine_name']} {dose['strength'] or ''}".strip()

APP_URL="https://sehat-saathi-ai-pak.streamlit.app/"
def ack_link(dose):
    try:
        did=dose["id"]
    except Exception:
        did=""
    return f"{APP_URL}?ack_dose={did}"

def alert_message(dose):
    """Professional WhatsApp/plain-text alert: Urdu first, English below."""
    when=_dose_time(dose); med=_medicine(dose); patient=dose["patient_name"]
    return (
        "*صحت ساتھی الرٹ — دوا کنفرم نہیں ہوئی*\n"
        "━━━━━━━━━━━━━━━\n"
        f"*مریض:* {patient}\n"
        f"*دوا:* {med}\n"
        f"*مقررہ وقت:* {when}\n"
        "*حالت:* خوراک ابھی تک کنفرم نہیں ہوئی\n"
        "━━━━━━━━━━━━━━━\n"
        "براہ کرم فوراً مریض سے رابطہ کریں اور تصدیق کریں کہ دوا لی گئی ہے یا نہیں۔\n\n"
        "*Sehat Saathi Alert — Dose Not Confirmed*\n"
        "━━━━━━━━━━━━━━━\n"
        f"*Patient:* {patient}\n"
        f"*Medicine:* {med}\n"
        f"*Scheduled time:* {when}\n"
        "*Status:* Dose not confirmed yet\n"
        "━━━━━━━━━━━━━━━\n"
        "Please contact the patient now and confirm whether the dose was taken.\n\n"
        f"✅ الرٹ موصول ہونے کی تصدیق کریں / Confirm you received this alert:\n{ack_link(dose)}\n\n"
        "— صحت ساتھی\n— Sehat Saathi AI"
    )

def alert_email_html(dose):
    """Professional HTML email alert with the same Urdu-first content."""
    when=html.escape(_dose_time(dose)); med=html.escape(_medicine(dose))
    patient=html.escape(str(dose["patient_name"]))
    row=lambda label,value:(
        f'<tr><td style="padding:8px 12px;color:#5b6b7a;font-size:14px;white-space:nowrap">{label}</td>'
        f'<td style="padding:8px 12px;color:#14202b;font-size:15px;font-weight:600">{value}</td></tr>')
    return f"""<!DOCTYPE html>
<html lang="ur"><body style="margin:0;padding:24px;background:#eef3f6;font-family:Segoe UI,Arial,sans-serif">
<div style="max-width:560px;margin:0 auto;background:#ffffff;border-radius:14px;overflow:hidden;box-shadow:0 2px 10px rgba(20,32,43,.12)">
  <div style="background:#c0392b;color:#ffffff;padding:18px 22px">
    <div style="font-size:20px;font-weight:700">🔴 صحت ساتھی الرٹ</div>
    <div style="font-size:14px;opacity:.92">Sehat Saathi Alert — Dose Not Confirmed</div>
  </div>
  <div style="padding:18px 22px">
    <p style="margin:0 0 14px;font-size:15px;color:#14202b;line-height:1.7">
      درج ذیل خوراک مقررہ وقت پر کنفرم نہیں ہوئی۔ براہ کرم فوراً مریض سے رابطہ کریں اور تصدیق کریں کہ دوا لی گئی ہے یا نہیں۔</p>
    <table style="width:100%;border-collapse:collapse;background:#f6f9fb;border-radius:10px">
      {row("👤 مریض · Patient",patient)}
      {row("💊 دوا · Medicine",med)}
      {row("🕐 مقررہ وقت · Scheduled",when)}
      {row("⚠️ حالت · Status","خوراک کنفرم نہیں ہوئی · Not confirmed yet")}
    </table>
    <p style="margin:14px 0 0;font-size:14px;color:#5b6b7a;line-height:1.6">
      The dose above was not confirmed at its scheduled time. Please contact the patient now and confirm whether it was taken.</p>
    <p style="margin:18px 0 0;text-align:center">
      <a href="{ack_link(dose)}" style="display:inline-block;background:#1e7d32;color:#ffffff;text-decoration:none;font-weight:700;padding:12px 22px;border-radius:10px">✅ الرٹ موصول ہو گیا · I received this alert</a>
    </p>
  </div>
  <div style="padding:12px 22px;background:#f6f9fb;color:#5b6b7a;font-size:12px">
    صحت ساتھی — یہ خودکار الرٹ ہے، طبی مشورہ نہیں۔<br>Sehat Saathi AI — This is an automated alert, not medical advice.
  </div>
</div></body></html>"""


def test_email_html():
    """Professional HTML test email in the same style as the alert email."""
    return """<!DOCTYPE html>
<html lang="ur"><body style="margin:0;padding:24px;background:#eef3f6;font-family:Segoe UI,Arial,sans-serif">
<div style="max-width:560px;margin:0 auto;background:#ffffff;border-radius:14px;overflow:hidden;box-shadow:0 2px 10px rgba(20,32,43,.12)">
  <div style="background:#1e7d32;color:#ffffff;padding:18px 22px">
    <div style="font-size:20px;font-weight:700">✅ صحت ساتھی — ای میل ٹیسٹ</div>
    <div style="font-size:14px;opacity:.92">Sehat Saathi AI — Email Setup Test</div>
  </div>
  <div style="padding:18px 22px">
    <p style="margin:0 0 14px;font-size:15px;color:#14202b;line-height:1.7">
      السلام علیکم! یہ صحت ساتھی کی ٹیسٹ ای میل ہے۔ ای میل الرٹ سیٹ اپ درست کام کر رہا ہے۔</p>
    <p style="margin:0;font-size:14px;color:#5b6b7a;line-height:1.6">
      Hello! This is a test email from Sehat Saathi AI. Your email alert setup is working correctly.</p>
  </div>
  <div style="padding:12px 22px;background:#f6f9fb;color:#5b6b7a;font-size:12px">
    صحت ساتھی — یہ خودکار ٹیسٹ ای میل ہے۔<br>Sehat Saathi AI — This is an automated test email.
  </div>
</div></body></html>"""
