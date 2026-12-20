import html, os, re
from datetime import datetime, timedelta

import pandas as pd
import streamlit as st

from agents import prescription_agent
from agents.coordinator import Coordinator
from agents.family_alert_agent import escalate_dose, acknowledge
from agents.health_monitoring_agent import follow_up_warnings, refill_warnings
from agents.medicine_safety_agent import safety_checks, safety_flags
from agents.translation_agent import timing_label, urdu_instruction
from agents.voice_assistant_agent import interpret_confirmation
from database import db
from services.groq_service import get_secret, transcribe_audio
from services.notification_service import alert_message, whatsapp_link, whatsapp_app_link, whatsapp_web_link
from services.scheduler_service import check_due_and_escalate
from services.speech_service import (dosage_urdu, medicine_name_urdu, reminder_text,
                                     spoken_time_urdu, strength_urdu, urdu_tts)

st.set_page_config(page_title="Sehat Saathi AI — صحت ساتھی", page_icon="💊", layout="wide")
st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Nastaliq+Urdu:wght@400;500;600;700&family=Noto+Naskh+Arabic:wght@400;500;600;700&display=swap');
/* Bold text throughout (user order): headings/tabs/buttons/labels/metrics 700,
   patient big text 800 (Nastaliq max ~700, browser uses boldest), body 600.
   Urdu typography: Nastaliq for headings/patient-facing big text (beautiful but
   needs tall line-height so strokes are never clipped), Naskh for body/labels
   (readable at small sizes). English keeps the default font via fallback stack. */
.urdu{direction:rtl;text-align:right;font-family:'Noto Naskh Arabic',serif;font-size:1.4rem;line-height:2.1;font-weight:700;padding:0.15em 0}
.urdu-big{direction:rtl;text-align:right;font-family:'Noto Nastaliq Urdu','Noto Naskh Arabic',serif;font-size:2rem;line-height:2.4;font-weight:800;padding:0.3em 0;overflow:visible}
.eng-sub{font-size:0.85rem;opacity:0.75}
h1,h2,h3{font-family:'Noto Nastaliq Urdu','Noto Naskh Arabic',sans-serif !important;font-weight:700 !important;line-height:2.2 !important;padding:0.2em 0;overflow:visible}
div[data-testid="stButton"] button{color:white !important;text-shadow:0 1px 2px rgba(0,0,0,.35);font-family:'Noto Naskh Arabic',sans-serif;font-size:1.2rem;font-weight:700;line-height:1.9;padding:0.7rem 1rem;height:auto;min-height:3.2rem;white-space:normal;overflow:visible}
div[data-testid="stButton"] button p{line-height:1.9;overflow:visible}
div[data-testid="stTabs"] [data-baseweb="tab"]{font-family:'Noto Naskh Arabic',sans-serif;font-size:1.15rem;font-weight:700;line-height:1.9;height:auto;min-height:3rem;padding:0.5rem 0.8rem;white-space:normal;overflow:visible}
div[data-testid="stTabs"] [data-baseweb="tab"] p{line-height:1.9;overflow:visible}
div[data-testid="stMetricLabel"],div[data-testid="stMetricLabel"] p{font-family:'Noto Naskh Arabic',sans-serif;font-size:1.1rem;font-weight:700;line-height:1.9;overflow:visible}
div[data-testid="stMetricValue"],div[data-testid="stMetricValue"] div{font-weight:800}
div[data-testid="stMarkdownContainer"] p,div[data-testid="stCaptionContainer"] p,label p{font-weight:600;line-height:1.8}
div[data-testid="stSidebar"] h2{line-height:2.2 !important}
/* Patient Mode: huge simple cards for elderly users */
.patient-card{direction:rtl;text-align:right;display:flex;flex-direction:column;gap:0.2rem;border:3px solid #2e7d32;border-radius:18px;padding:1rem 1.2rem;margin:0.6rem 0;background:rgba(46,125,50,0.06)}
.patient-card.next{border-color:#e65100;background:rgba(230,81,0,0.10);box-shadow:0 0 0 3px rgba(230,81,0,0.25)}
.patient-card.taken{border-color:#2e7d32;background:rgba(46,125,50,0.14)}
.patient-med{direction:rtl;font-family:'Noto Nastaliq Urdu','Noto Naskh Arabic',serif;font-size:2.3rem;line-height:2.4;font-weight:800}
.patient-line{font-family:'Noto Naskh Arabic',serif;font-size:1.6rem;line-height:2.1;font-weight:700}
.patient-status{font-family:'Noto Naskh Arabic',serif;font-size:1.5rem;line-height:2;font-weight:800}
.emergency-box{direction:rtl;text-align:center;border:4px solid #c62828;border-radius:18px;padding:0.8rem;margin:1rem 0;background:rgba(198,40,40,0.10)}
.emergency-box .patient-line{color:#c62828}
button[kind=primary]{background:#c62828 !important;border-color:#c62828 !important}
.stApp{background:linear-gradient(135deg,#e0f7fa,#e8f5e9,#fff8e1) !important} h1{color:#14532d}
div[data-testid="stSidebar"]{background:linear-gradient(135deg,#e0f7fa,#e8f5e9,#fff8e1);border-right:3px solid #2e7d32} div[data-testid="stSidebar"] label{font-weight:800} div[data-testid="stSidebar"] div[data-testid="stButton"] button{background:linear-gradient(135deg,#3A7BD5,#5B9FE8) !important;color:white !important}
div[data-testid="stTabs"] [data-baseweb="tab"]{border-radius:14px !important;background:#e0f2f1 !important;margin:0 4px !important;padding:0.8rem 1.2rem !important}
div[data-testid="stTabs"] [data-baseweb="tab"][aria-selected="true"]{background:linear-gradient(135deg,#0E7C86,#14a3b0) !important;color:white !important;box-shadow:0 4px 12px rgba(14,124,134,.35)}
div[data-testid="stDownloadButton"] button{border-radius:14px;background:linear-gradient(135deg,#00695c,#26a69a);color:white;font-weight:800;box-shadow:0 4px 14px rgba(20,83,45,.35)} div[data-testid="stButton"] button{border-radius:14px;border:none;background:linear-gradient(135deg,#00838f,#26c6da);color:white;box-shadow:0 4px 14px rgba(46,125,50,.35)} div[data-testid="stButton"] button:hover{transform:translateY(-2px)}
div[data-testid="stHorizontalBlock"]>div:nth-child(1) div[data-testid="stButton"] button{background:linear-gradient(135deg,#0E7C86,#14a3b0) !important}
div[data-testid="stHorizontalBlock"]>div:nth-child(2) div[data-testid="stButton"] button{background:linear-gradient(135deg,#F59E0B,#fbbf24) !important}
div[data-testid="stHorizontalBlock"]>div:nth-child(3) div[data-testid="stButton"] button{background:linear-gradient(135deg,#3A7BD5,#5B9FE8) !important}
div[data-testid="stHorizontalBlock"]>div:nth-child(4) div[data-testid="stButton"] button{background:linear-gradient(135deg,#9CAF88,#b5c9a4) !important}
div[data-testid="stAlert"]{border-radius:16px;border:2px solid #a5d6a7;box-shadow:0 4px 14px rgba(46,125,50,.15);font-weight:700}
input,textarea,select{border-radius:10px !important}
div[data-testid="stDataFrame"]{border:2px solid #2e7d32;border-radius:16px;overflow:hidden;box-shadow:0 4px 14px rgba(46,125,50,.18)}
div[data-testid="stExpander"]{border:2px solid #a5d6a7;border-radius:14px;background:#f7fbf7}
h2,h3{color:#14532d}
div[data-testid="stMetric"]{background:linear-gradient(135deg,#ffffff,#e8f5e9);border:2px solid #2e7d32;border-radius:16px;padding:1rem;box-shadow:0 4px 14px rgba(46,125,50,.15)}
</style>""",unsafe_allow_html=True)
def urdu(text,big=False):
    try:
        text=tr(str(text))
    except Exception:
        pass
    # Wrap Latin/number runs in bidi isolates so mixed Urdu+English never
    # jumps to a strange position (RTL/LTR mixing fix, app-wide).
    safe = html.escape(str(text))
    safe = re.sub(r"(?<![&;A-Za-z])([A-Za-z][A-Za-z0-9 .:/\-]*[A-Za-z0-9]|[A-Za-z])(?![A-Za-z;])",
                  r'<bdi dir="ltr">\1</bdi>', safe)
    st.markdown(f'<div class="{"urdu-big" if big else "urdu"}">{safe}</div>',unsafe_allow_html=True)
def esc(v): return html.escape(str(v or ""))
def format_pkt(value):
    if not value: return "—"
    try:
        dt=datetime.fromisoformat(str(value).replace(" ","T").replace("Z","+00:00"))
        if dt.tzinfo is not None:
            from zoneinfo import ZoneInfo
            dt=dt.astimezone(ZoneInfo("Asia/Karachi")).replace(tzinfo=None)
        return dt.strftime("%d %b %Y, %I:%M %p PKT")
    except Exception:
        return str(value)
def csv_safe(df):
    out=df.copy()
    for col in out.columns:
        out[col]=out[col].map(db.csv_safe_value)
    return out

def dose_is_due(d):
    try:
        return datetime.fromisoformat(str(d["scheduled_at"]).replace(" ","T")) <= db.now_pkt().replace(tzinfo=None)
    except Exception:
        return True

def whatsapp_smart_button(phone, message, label="خاندان کو WhatsApp پر بھیجیں  |  Send to family on WhatsApp"):
    """ONE WhatsApp button only: opens the WhatsApp app directly; if the app
    does not take over in ~1.8s (not installed), opens WhatsApp Web in a new
    tab automatically. No two options, no chooser prompt."""
    app_link = whatsapp_app_link(phone, message)
    web_link = whatsapp_web_link(phone, message)
    if not app_link:
        return False
    try:
        label=tr(label)
    except Exception:
        pass
    import streamlit.components.v1 as components
    components.html(f"""
    <a id="wa-btn" href="{html.escape(app_link, quote=True)}" target="_top"
       style="display:block;text-align:center;background:#128C4B;color:#ffffff;
       padding:14px 20px;border-radius:10px;font-size:18px;font-weight:700;
       text-decoration:none;font-family:sans-serif"><span dir="auto">{html.escape(label)}</span></a>
    <script>
    document.getElementById('wa-btn').addEventListener('click', function() {{
      setTimeout(function() {{
        if (!document.hidden) window.open({web_link!r}, '_blank');
      }}, 1800);
    }});
    </script>""", height=58)
    return True
def secret(name):
    return get_secret(name, st)

def mask_email(email):
    if not email or "@" not in email:
        return email or "—"
    user, domain = email.split("@", 1)
    return (user[:2] + "***@" + domain) if len(user) > 2 else "***@" + domain

def mask_phone(phone):
    digits = "".join(ch for ch in str(phone or "") if ch.isdigit())
    if len(digits) < 7:
        return "***" if digits else "—"
    return digits[:4] + "****" + digits[-2:]

def mask_recipient(recipient):
    if not recipient:
        return "—"
    if "@" in recipient:
        return mask_email(recipient)
    if sum(ch.isdigit() for ch in recipient) >= 7:
        return mask_phone(recipient)
    return recipient

con = db.init_db(os.environ.get("SEHAT_DB_PATH"))
# Family acknowledgement link from email/WhatsApp alert: ?ack_dose=<id>
try:
    _ack_dose = st.query_params.get("ack_dose")
except Exception:
    _ack_dose = None
if _ack_dose:
    try:
        _rows = con.execute("SELECT id FROM alerts WHERE dose_id=? AND level>=2 AND acknowledged_at IS NULL", (int(_ack_dose),)).fetchall()
        for _r in _rows:
            db.acknowledge_alert(con, _r["id"], by="Family (alert link)")
        st.session_state["ack_done"] = len(_rows)
        st.title("💊 صحت ساتھی")
        st.success("✅ شکریہ! آپ کی تصدیق موصول ہو گئی ہے۔ خاندان کو مزید الرٹ نہیں بھیجا جائے گا۔\n\n"
                   "Thank you! Your acknowledgement was received. No further family alerts will be sent for this dose.")
        st.stop()
    except Exception:
        pass
coord = Coordinator(st.session_state)

# ---------- Open demo (no login) ----------
# Hackathon demo opens directly, winner-pattern style. Production version
# needs per-user signup/login (e.g. Supabase Auth) before real patient data.

# ---------- Mode switch: Patient (elderly) vs Caregiver ----------
MODE_PATIENT = "👵 مریض موڈ  |  Patient Mode"
MODE_CAREGIVER = "🧑‍⚕️ نگہداشت موڈ  |  Caregiver Mode"
def trm(text):
    """Bilingual message 'Urdu\n\nEnglish' -> chosen language paragraph."""
    lang=st.session_state.get("ui_lang","both")
    if lang=="both" or not isinstance(text,str) or "\n\n" not in text: return text
    parts=text.split("\n\n")
    if lang=="urdu": return parts[0]
    return parts[-1] if len(parts)>1 else text

def tr(text):
    """Language toggle: 'Urdu | English' label -> chosen language only."""
    lang=st.session_state.get("ui_lang","both")
    if lang=="both" or "  |  " not in str(text): return text
    ur,en=str(text).split("  |  ",1)
    return ur.strip() if lang=="urdu" else en.strip()

def _lang_wrap(fn):
    def wrapped(body, *a, **k):
        if isinstance(body, str):
            body = trm(tr(body))
        return fn(body, *a, **k)
    return wrapped
for _fn in ["warning","info","success","error","header","subheader","caption","write","button",
            "checkbox","text_input","number_input","text_area","expander","download_button",
            "form_submit_button","metric","title","file_uploader","audio_input"]:
    if hasattr(st, _fn):
        setattr(st, _fn, _lang_wrap(getattr(st, _fn)))

with st.sidebar:
    st.caption("زبان | Language")
    lang_choice=st.radio("Language", ["اردو | Urdu","English","دونوں | Both"], index=2,
                         key="ui_lang_choice", label_visibility="collapsed", horizontal=True)
    st.session_state["ui_lang"]={"اردو | Urdu":"urdu","English":"english"}.get(lang_choice,"both")
    st.caption(tr("موڈ منتخب کریں  |  Choose Mode"))
    if "app_mode" not in st.session_state:
        st.session_state["app_mode"]=MODE_CAREGIVER
    if st.button(("● " if st.session_state["app_mode"]==MODE_CAREGIVER else "○ ")+tr(MODE_CAREGIVER), key="mode_caregiver_btn", use_container_width=True):
        st.session_state["app_mode"]=MODE_CAREGIVER; st.rerun()
    if st.button(("● " if st.session_state["app_mode"]==MODE_PATIENT else "○ ")+tr(MODE_PATIENT), key="mode_patient_btn", use_container_width=True):
        st.session_state["app_mode"]=MODE_PATIENT; st.rerun()
    app_mode=st.session_state["app_mode"]

# ---------- Sidebar: agent activity + demo (caregiver only) ----------
with st.sidebar:
    if app_mode == MODE_PATIENT:
        st.caption(tr("نگہداشت کے لیے اوپر سے نگہداشت موڈ منتخب کریں۔  |  Switch to Caregiver Mode above for settings."))
    else:
        st.caption(tr("🤖 ایجنٹ سرگرمی  |  Live Agent Activity"))
        activity = st.session_state.get("agent_activity", [])
        if activity:
            for item in activity[-3:]:
                icon = "✅" if item["status"] == "done" else "⏳" if item["status"] == "working" else "⚠️"
                st.caption(f"{icon} **{item['agent']}** · {item.get('time','')} — {item['detail']}")
        else:
            st.write("ابھی کوئی سرگرمی نہیں ہے۔ نسخہ اپلوڈ کریں یا خوراک چھوٹنے کا ڈیمو چلائیں۔\n\nNo agent activity yet. Upload a prescription or simulate a missed dose.")
        st.divider()
        if st.button(tr("🎬 ڈیمو شروع کریں  |  One-Click Demo Mode"), key="demo_mode_btn"):
            pid = db.load_demo_data(con)
            coord.log("Monitoring Agent", "done", "Demo patient and today's doses loaded.")
            st.success(f"Demo mode loaded (Demo Patient ID {pid}).")
            st.rerun()
        st.caption("⚠️ ایماندارانہ حد: یاد دہانی اور الرٹ کے لیے یہ ایپ یا الرٹ ورکر چلنا ضروری ہے۔\n\n"
                   "Honest limitation: reminders/alerts need this app or the alert worker running. Streamlit-only deployment cannot alert while it sleeps.")

_lang=st.session_state.get("ui_lang","both")
_brand="💊 صحت ساتھی" if _lang=="urdu" else "💊 Sehat Saathi AI" if _lang=="english" else "💊 Sehat Saathi AI — صحت ساتھی"
st.markdown(f'<div style="background:linear-gradient(135deg,#14532d,#0E7C86,#14a3b0);color:white;border-radius:20px;padding:0.9rem 1.4rem;margin:0.6rem 0 1rem;box-shadow:0 8px 24px rgba(20,83,45,.35)"><div style="font-size:2.2rem;font-weight:900;line-height:1.6">{_brand}</div></div>', unsafe_allow_html=True)
if _lang!="english":
    st.write("تصدیق شدہ شیڈول · اردو آواز یاد دہانی · بول کر تصدیق · خاندان کو الرٹ")
if _lang!="urdu":
    st.caption("Verified schedule · Urdu voice · Voice confirmation · Family alert")
if st.session_state.get("ack_done") is not None:
    st.success("✅ شکریہ! آپ کی تصدیق موصول ہو گئی ہے۔ خاندان کو مزید الرٹ نہیں بھیجا جائے گا۔\n\n"
               "Thank you! Your acknowledgement was received. No further family alerts will be sent for this dose.")
st.warning("⚠️ ڈیمو ورژن ہے — صرف ڈیمو/نقلی ڈیٹا استعمال کریں، اصل مریض کا ڈیٹا نہ ڈالیں۔\n\n"
           "Demo version — use demo/fake data only, do not enter real patient data.")
st.info("حفاظت: اے آئی نسخہ پڑھتی ہے لیکن دوا یا خوراک کا فیصلہ نہیں کرتی۔ نگہداشت کرنے والا ہر دوا کی تصدیق کرے۔\n\n"
        "Safety: AI extracts prescription text but does not prescribe or choose doses. A caregiver must verify every medicine before reminders start.")
groq_key = secret("GROQ_API_KEY")
if not groq_key:
    st.info("Demo mode: no GROQ_API_KEY configured. Sample extraction and manual confirmation work; "
            "AI extraction/Whisper need the key in Streamlit secrets.")

email_config = {k: secret(k) for k in ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM")}

# ---------- Patient Mode: simple elderly screen ----------
def _patient_status_urdu(status):
    if st.session_state.get("ui_lang")=="english":
        return {"Taken": "✅ Taken", "Skipped": "Not taken", "Snoozed": "⏰ Pending",
                "Unconfirmed": "⏰ Pending", "Missed / Alerted": "⚠️ Overdue — pending"}.get(status, "⏰ Pending")
    return {"Taken": "✅ لے لی", "Skipped": "نہیں لی", "Snoozed": "⏰ باقی ہے",
            "Unconfirmed": "⏰ باقی ہے", "Missed / Alerted": "⚠️ وقت گزر گیا — باقی ہے"}.get(status, "⏰ باقی ہے")

def render_emergency_button(patient):
    st.markdown('<div class="emergency-box"><div class="patient-line">'
                + trm('اگر طبیعت خراب ہو یا مدد چاہیے تو یہ بٹن دبائیں۔\n\nIf you feel unwell or need help, press this button.')+'</div></div>',
                unsafe_allow_html=True)
    if st.button(tr("🚨 مدد چاہیے  |  Emergency Help"), key=f"emergency_{patient['id']}",
                 type="primary", use_container_width=True):
        row, dose, msg = db.create_emergency_alert(con, patient["id"])
        # Emergency: email family automatically — patient may not be able to tap WhatsApp.
        _emailed=False
        if patient["family_email"]:
            try:
                from services.notification_service import send_email as _se
                _ok,_detail=_se(patient["family_email"],
                    f"🚨 Sehat Saathi Emergency — {patient['name']} needs help",
                    msg, email_config)
                _emailed=bool(_ok)
            except Exception:
                _emailed=False
        link = whatsapp_link(patient["family_phone"], msg)
        st.session_state["emergency_done"] = {
            "patient_id": patient["id"], "link": link, "logged": row is not None,
            "phone": patient["family_phone"], "msg": msg, "emailed": _emailed}
        st.rerun()
    done = st.session_state.get("emergency_done")
    if done and done.get("patient_id") == patient["id"]:
        if done.get("logged") and done.get("link"):
            urdu("✅ مدد کا الرٹ ریکارڈ ہو گیا ہے۔ آرام سے بیٹھیں۔", big=True)
            if done.get("emailed"):
                urdu("✉️ گھر والوں کو ای میل بھیج دی گئی ہے۔", big=True)
                try:
                    from services.speech_service import urdu_tts as _utts
                    _audio,_note=_utts("گھر والوں کو ای میل بھیج دی گئی ہے۔ آرام کریں، مدد آ رہی ہے۔")
                    if _audio: st.audio(_audio, format="audio/mp3", autoplay=True)
                except Exception:
                    pass
            st.caption("Emergency alert recorded" + (" and emailed to family automatically." if done.get("emailed") else ".") + " WhatsApp below is click-to-send only.")
            whatsapp_smart_button(done.get("phone"), done.get("msg",""),
                                  "خاندان کو WhatsApp پر فوراً بھیجیں  |  Send to family on WhatsApp now")
        elif done.get("logged"):
            urdu("⚠️ مدد کا الرٹ ایپ میں ریکارڈ ہو گیا ہے، لیکن گھر والوں کا WhatsApp نمبر موجود نہیں۔", big=True)
            st.caption("Alert recorded in app log only — family was NOT notified automatically. Please call family or ask caregiver to add a WhatsApp number.")
        else:
            urdu("⚠️ گھر والوں کو خبر نہیں بھیجی جا سکی۔ براہ کرم فون پر رابطہ کریں۔", big=True)
            st.caption("Family could NOT be notified (no dose/alert record). Please phone family directly or ask caregiver for help.")

def render_patient_mode():
    patients = db.list_patients(con)
    if not patients:
        urdu("ابھی کوئی مریض شامل نہیں ہے۔", big=True)
        urdu("نگہداشت کرنے والے سے کہیں: نگہداشت موڈ میں جا کر ڈیمو شروع کریں یا مریض شامل کریں۔")
        st.caption("No patient yet. Caregiver: switch to Caregiver Mode and load Demo Mode or add a patient.")
        return
    if len(patients) > 1:
        pid = st.selectbox(tr("مریض منتخب کریں  |  Choose Patient"), [p["id"] for p in patients],
                           format_func=lambda i: db.get_patient(con, i)["name"], key="patient_mode_pid")
    else:
        pid = patients[0]["id"]
    patient = db.get_patient(con, pid)
    urdu(f"السلام علیکم، {patient['name']}!", big=True)
    urdu("یہ آپ کی آج کی دوائیں ہیں۔  |  These are your medicines for today.")
    render_emergency_button(patient)
    doses = [d for d in db.list_doses(con) if d["patient_id"] == pid]
    if not doses:
        urdu("آج کوئی دوا نہیں ہے۔ آرام کریں۔", big=True)
        urdu("اگر دوا ہونی چاہیے تو نگہداشت کرنے والے کو بتائیں۔")
        st.caption("No doses today. Please tell your caregiver if a medicine is missing.")
        return
    pending = [d for d in doses if d["status"] in ("Unconfirmed", "Snoozed", "Missed / Alerted")]
    next_id = pending[0]["id"] if pending else None
    for d in doses:
        is_next = d["id"] == next_id
        is_taken = d["status"] == "Taken"
        card_class = "patient-card" + (" next" if is_next else " taken" if is_taken else "")
        med_urdu = medicine_name_urdu(d["medicine_name"])
        strength = strength_urdu(d["strength"] or "")
        dose_line = dosage_urdu(d["dosage"] or "")
        food = tr(timing_label(d["reminder_time"], d["instructions"]))
        when = spoken_time_urdu(d["reminder_time"])
        _lang_now=st.session_state.get("ui_lang","both")
        heading = ("⭐ اگلی دوا" if is_next else "آج کی دوا") if _lang_now!="english" else ("⭐ Next medicine" if is_next else "Today's medicine")
        if _lang_now=="english":
            med_urdu=d["medicine_name"]; strength=d["strength"] or ""; dose_line=d["dosage"] or ""; when=d["reminder_time"]
        elif _lang_now=="both":
            med_urdu=med_urdu+" · "+d["medicine_name"]
        if _lang_now=="both":
            def _row(ur,en,big=False):
                fs="2.3rem" if big else "1.6rem"; lh="2.4" if big else "2.1"
                return f'<div style="display:flex;justify-content:space-between;align-items:center;gap:2rem"><div style="text-align:left;font-size:{fs};line-height:{lh};font-weight:800">{esc(ur)}</div><div dir="ltr" style="text-align:right;font-size:{fs};line-height:{lh};font-weight:800">{esc(en)}</div></div>'
            st.markdown(f'<div class="{card_class}"><div class="patient-status">{heading} · {food}</div>'+_row(medicine_name_urdu(d["medicine_name"]),d["medicine_name"],True)+_row(strength,d["strength"] or "")+_row(dose_line,d["dosage"] or "")+_row(when,d["reminder_time"])+f'<div class="patient-status">{_patient_status_urdu(d["status"])}</div></div>', unsafe_allow_html=True)
        else:
            st.markdown(
            f'<div class="{card_class}" style="{"direction:ltr;text-align:left" if _lang_now=="english" else ""}">'
            f'<div class="patient-status">{heading} · {food}</div>'
            f'<div class="patient-med">{esc(med_urdu)}</div>'
            + (f'<div class="patient-line">{esc(strength)}</div>' if strength else "")
            + (f'<div class="patient-line">{esc(dose_line)}</div>' if dose_line else "")
            + f'<div class="patient-line">{when}</div>'
            f'<div class="patient-status">{_patient_status_urdu(d["status"])}</div>'
            f'</div>', unsafe_allow_html=True)
        st.caption(f"{d['medicine_name']} {d['strength'] or ''} · {d['reminder_time']} · {d['status']}")
        if is_taken:
            urdu("🎉 شاباش! دوا لے لی گئی۔  |  Well done! Medicine taken.", big=True)
            continue
        if d["status"] == "Skipped":
            urdu("یہ دوا نہیں لی گئی۔ نگہداشت کرنے والے کو بتا دیا جائے گا۔")
            if d["missed_reason"]:
                urdu(f"وجہ: {db.missed_reason_label(d['missed_reason'])}")
            continue
        if not dose_is_due(d):
            urdu("⏳ ابھی وقت نہیں ہوا۔  |  Not due yet.")
            st.caption(tr("بٹن وقت پر کھلیں گے۔  |  Not due yet — buttons open at dose time."))
            # voice listen still allowed below via listen-only button
            if st.button(tr("🔊 آواز سنیں  |  Listen"), key=f"patient_listen_{d['id']}", use_container_width=True):
                text = reminder_text(d["patient_name"], d["medicine_name"], d["strength"] or "",
                                     d["dosage"] or "", d["reminder_time"], d["instructions"] or "")
                audio, note = urdu_tts(text); urdu(text, big=True); st.caption(note)
                if audio: st.audio(audio, format="audio/mp3")
            continue
        cols = st.columns(3)
        if cols[0].button(tr("🔊 آواز سنیں  |  Listen"), key=f"patient_listen_{d['id']}", use_container_width=True):
            text = reminder_text(d["patient_name"], d["medicine_name"], d["strength"] or "",
                                 d["dosage"] or "", d["reminder_time"], d["instructions"] or "")
            audio, note = urdu_tts(text)
            urdu(text, big=True)
            st.caption(note)
            if audio:
                st.audio(audio, format="audio/mp3")
            coord.log("Reminder Agent", "done",
                      f"Patient Mode Urdu voice reminder for dose #{d['id']}." if audio
                      else "Patient Mode voice generation failed; text shown.")
        if cols[1].button(tr("✅ دوا لے لی  |  I took it"), key=f"patient_taken_{d['id']}", use_container_width=True):
            db.set_dose_status(con, d["id"], "Taken", "patient_mode")
            coord.log("Monitoring Agent", "done", f"Patient Mode: dose #{d['id']} marked Taken.")
            st.rerun()
        if cols[2].button(tr("⏰ بعد میں یاد دلاؤ  |  Remind me later"), key=f"patient_snooze_{d['id']}", use_container_width=True):
            db.snooze_dose(con, d["id"], 10)
            coord.log("Reminder Agent", "done", f"Patient Mode: dose #{d['id']} snoozed 10 minutes.")
            st.rerun()
        with st.expander(tr("دوا نہیں لی — وجہ بتائیں  |  I did not take it — tell us why")):
            reason_cols = st.columns(len(db.MISSED_REASONS))
            for idx, (code, ur, en) in enumerate(db.MISSED_REASONS):
                if reason_cols[idx].button(f"{ur}\n({en})", key=f"patient_skip_{d['id']}_{code}",
                                           use_container_width=True):
                    db.set_dose_status(con, d["id"], "Skipped", "patient_mode", reason=code)
                    coord.log("Monitoring Agent", "done",
                              f"Patient Mode: dose #{d['id']} skipped, reason {code}.")
                    st.rerun()
        if is_next:
            st.divider()
            urdu("🎙️ بول کر بھی بتا سکتے ہیں  |  You can also say: I took my medicine")
            if st.session_state.get("last_voice_transcript"):
                urdu(f"آخری آواز: {st.session_state['last_voice_transcript']}")
            audio_in = st.audio_input("بولیں  |  Record your voice", key=f"patient_voice_input_{d['id']}")
            if st.button(tr("🎙️ آواز سمجھیں  |  Confirm by Voice"), key=f"patient_voice_confirm_{d['id']}"):
                if audio_in is None:
                    st.warning("پہلے آواز ریکارڈ کریں، یا اوپر والا بٹن دبائیں۔ "
                               "(Record first, or use the button above.)")
                else:
                    result = transcribe_audio(audio_in.getvalue(), groq_key)
                    status = interpret_confirmation(result["text"])
                    st.session_state["last_voice_transcript"] = result["text"]
                    urdu(f"آپ نے کہا: {result['text'] or '—'}")
                    st.caption(result["note"])
                    if status == "Snoozed":
                        db.snooze_dose(con, d["id"], 10)
                        coord.log("Voice Assistant Agent", "done", "Patient Mode voice: snoozed.")
                        st.rerun()
                    elif status:
                        db.set_dose_status(con, d["id"], status, "patient_mode_voice")
                        coord.log("Voice Assistant Agent", "done", f"Patient Mode voice confirmation: {status}.")
                        st.rerun()
                    else:
                        st.warning("آواز سمجھ نہیں آئی۔ براہ کرم بٹن دبائیں۔ "
                                   "(Voice not understood — please use the button.)")

if app_mode == MODE_PATIENT:
    render_patient_mode()
    st.caption(tr("دوا کا فیصلہ ڈاکٹر اور نگہداشت کرنے والا کرتا ہے۔  |  AI does not decide doses."))
    st.stop()

def simulate_missed():
    pending = [d for d in db.list_doses(con) if d["status"] in ("Unconfirmed", "Snoozed")]
    if not pending:
        st.warning("کوئی باقی خوراک نہیں ہے۔ پہلے ڈیمو شروع کریں۔\n\nNo pending dose to simulate. Load Demo Mode first.")
        return
    due = [d for d in pending if dose_is_due(d)]
    simulated_future = False
    if due:
        dose = due[0]
    else:
        # Demo-friendly: simulate next dose but restore its status afterwards
        # so a future dose is never shown as actually missed/overdue.
        dose = pending[0]; simulated_future = True
    prior_status = dose["status"]
    coord.log("Reminder Agent", "done", f"{'[Simulation] ' if simulated_future else ''}Dose due: {dose['medicine_name']} for {dose['patient_name']}; reminder repeated.")
    steps = escalate_dose(con, dose["id"], email_config=email_config, simulate=True)
    if simulated_future:
        con.execute("UPDATE doses SET status=? WHERE id=?", (prior_status, dose["id"])); con.commit()
        steps = [{"level": 0, "label": "Simulation note",
                  "note": "اگلی خوراک کا وقت ابھی نہیں ہوا — یہ صرف ڈیمو سیمولیشن تھی، خوراک اصل میں مس نہیں ہوئی۔\n\nFuture dose simulated for demo only; not actually missed."}] + steps
    coord.log("Family Alert Agent", "done", f"Escalation complete for dose #{dose['id']} ({len(steps)} alert steps recorded).")
    st.session_state["last_simulation"] = steps
    st.rerun()

tabs = st.tabs([tr(x) for x in ["🏠 ڈیش بورڈ  |  Dashboard", "👤 مریض  |  Patients", "📸 نسخہ  |  Prescription AI", "🗓️ دوا کا شیڈول  |  Schedule",
                "💊 خوراک  |  Dose Tracking", "🔴 خاندان الرٹ  |  Family Alerts", "📈 رپورٹ  |  Reports"]])

# ---------- Dashboard ----------
with tabs[0]:
    m = db.metrics(con)
    adh = db.adherence(con, due_only=True)
    def metric_card(col, urdu_label, english_label, value):
        col.markdown(
            f'<div style="background:linear-gradient(135deg,#ffffff,#e8f5e9);border:2px solid #2e7d32;border-radius:16px;padding:14px 16px;box-shadow:0 4px 14px rgba(46,125,50,.18)">'
            + (f'<div dir="rtl" style="text-align:right;font-family:\'Noto Naskh Arabic\',serif;font-size:1.15rem;font-weight:700;line-height:1.9">{urdu_label}</div>' if st.session_state.get("ui_lang","both")!="english" else "")
            + (f'<div dir="ltr" style="text-align:left;min-width:40%;font-size:.82rem;opacity:.65;margin-top:2px">{english_label}</div>' if st.session_state.get("ui_lang","both")!="urdu" else "")
            + f'<div style="font-size:2rem;font-weight:800;margin-top:6px">{value}</div></div>',
            unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns(4)
    metric_card(c1, "رجسٹرڈ مریض", "Patients", m["patients"])
    metric_card(c2, "تصدیق شدہ دوائیں", "Medicines", m["medicines"])
    metric_card(c3, "آج کی خوراکیں", "Today's Doses", m["today_doses"])
    metric_card(c4, "آج لی گئی", "Taken Today", m["taken_today"])
    st.write("")
    metric_card(st, "وقت پر خوراکوں کی پابندی", f"Adherence of Due Doses — {adh['taken']} of {adh['total']} due doses taken", f"{adh['percent']}%")
    streak = db.adherence_streak(con)
    if streak:
        st.success(f"🔥 سلسلہ  |  Streak: آخری {streak} خوراکیں مسلسل لی گئیں۔\n\nLast {streak} due dose(s) taken in a row.")
    db.record_refill_alerts(con)
    for w in refill_warnings(con):
        st.warning(w)
    for w in follow_up_warnings(con):
        st.info(w)
    doses = db.list_doses(con)
    upcoming = [d for d in doses if d["status"] in ("Unconfirmed", "Snoozed")]
    if upcoming:
        d = upcoming[0]
        st.subheader(tr("⏰ اگلی خوراک  |  Next / Due Dose"))
        st.markdown(f'<div style="background:linear-gradient(135deg,#ffffff,#e8f5e9);border:2px solid #2e7d32;border-radius:16px;padding:1rem 1.2rem;margin:0.8rem 0 0.4rem;box-shadow:0 4px 14px rgba(46,125,50,.18)"><b style="font-size:1.35rem;color:#14532d">💊 {esc(d["patient_name"])} — {esc(d["medicine_name"])} {esc(d["strength"])}</b></div>', unsafe_allow_html=True)
        st.write(f"{tr(timing_label(d['reminder_time'], d['instructions']))} · {d['dosage'] or ''} · "
                 f"Time {d['reminder_time']} · Status: **{d['status']}**")
    elif doses:
        st.success("✅ آج کی تمام خوراکیں مکمل ہو گئیں۔\n\nAll of today's doses are resolved.")
    elif m["patients"]:
        st.write("آج کوئی خوراک نہیں ہے۔\n\nNo doses today.")
    else:
        st.write("No unconfirmed doses right now. Load Demo Mode to see the full flow.")
    col_a, col_b = st.columns(2)
    if col_a.button(tr("🚨 خوراک چھوٹنے کا ڈیمو  |  Simulate Missed Dose"), key="simulate_dashboard"):
        simulate_missed()
    if col_b.button(tr("🔍 خوراکیں چیک کریں  |  Check Due Doses"), key="check_due_btn"):
        acted = check_due_and_escalate(con, email_config=email_config)
        coord.log("Family Alert Agent", "done", f"Due-dose check escalated {len(acted)} dose(s).")
        st.success(f"Checked. Escalated {len(acted)} dose(s).")
        st.rerun()
    alerts = db.list_alerts(con, 10)
    unack = [a for a in alerts if a["level"] >= 2 and a["channel"] not in ("email", "whatsapp_click_to_send") and not a["acknowledged_at"]]
    if unack:
        st.subheader(tr("🔴 خاندان کے الرٹ  |  Family Alerts"))
        for a in unack:
            st.markdown(f'<div style="background:linear-gradient(135deg,#ffebee,#ffcdd2);border:2px solid #c62828;border-radius:16px;padding:1rem 1.2rem;margin:0.6rem 0;box-shadow:0 4px 14px rgba(198,40,40,.25)"><b style="font-size:1.25rem;color:#b71c1c">🔴 {esc(a["patient_name"])} — {esc(a["medicine_name"])}</b><br><span>{tr("خوراک کنفرم نہیں ہوئی  |  Dose not confirmed")} · Level {a["level"]} · {format_pkt(a["sent_at"])}</span></div>', unsafe_allow_html=True)

# ---------- Patients ----------
with tabs[1]:
    st.subheader(tr("نیا مریض شامل کریں  |  Add Patient"))
    with st.form("add_patient_form", clear_on_submit=True):
        name = st.text_input(tr("مریض کا نام  |  Patient Name *"), key="p_name")
        fam_email = st.text_input(tr("ای میل  |  Email *"), key="p_fam_email")
        fam_phone = st.text_input(tr("موبائل نمبر (واٹس ایپ)  |  Cell Number (WhatsApp) *"), key="p_fam_phone")
        age, gender, conditions, phone, fam_name = 65, "", "", "", ""
        fam2_name = fam2_email = fam2_phone = ""
        if st.form_submit_button(tr("محفوظ کریں  |  Save Patient")):
            try:
                pid = db.add_patient(con, name, age, gender, conditions, phone, fam_name, fam_email,
                                     fam_phone, fam2_name, fam2_email, fam2_phone)
                coord.log("Monitoring Agent", "done", f"Patient registered: {name} (ID {pid}).")
                for _k in list(st.session_state.keys()):
                    if _k.startswith("p_"): st.session_state.pop(_k, None)
                st.success(f"Patient saved with ID {pid}.")
                st.rerun()
            except ValueError as e:
                st.error(str(e))
    search = st.text_input(tr("مریض تلاش کریں  |  Search Patients"), key="patient_search")
    patients = db.list_patients(con, search)
    if patients:
        st.dataframe(pd.DataFrame([{
            "ID": p["id"], "Patient": p["name"], "Age": p["age"], "Conditions": p["conditions"] or "—",
            "Family": p["family_name"] or "—", "Family Email": mask_email(p["family_email"]),
        } for p in patients]), width='stretch')
    else:
        st.write("No matching patient.")
    if patients:
        st.subheader(tr("مریض میں تبدیلی / حذف  |  Edit / Delete Patient"))
        pid_sel = st.selectbox(tr("مریض منتخب کریں  |  Select Patient"), [p["id"] for p in patients],
                               format_func=lambda i: f"{i} — {db.get_patient(con, i)['name']}", key="edit_pid")
        p = db.get_patient(con, pid_sel)
        new_name = st.text_input("Edit Name", value=p["name"], key=f"edit_name_{pid_sel}")
        new_age = st.number_input("Edit Age", min_value=0, max_value=150, value=int(p["age"]), key=f"edit_age_{pid_sel}")
        gender_opts = ["", "Female", "Male", "Other"]
        new_gender = st.selectbox("Edit Gender", gender_opts,
                                  index=gender_opts.index(p["gender"]) if p["gender"] in gender_opts else 0,
                                  key=f"edit_gender_{pid_sel}")
        new_conditions = st.text_input("Edit Medical Conditions / Notes", value=p["conditions"] or "", key=f"edit_conditions_{pid_sel}")
        new_phone = st.text_input("Edit Patient Phone", value=p["phone"] or "", key=f"edit_phone_{pid_sel}")
        new_fam_name = st.text_input("Edit Family Contact Name", value=p["family_name"] or "", key=f"edit_fam_name_{pid_sel}")
        new_fam_email = st.text_input("Edit Family Email", value=p["family_email"] or "", key=f"edit_fam_email_{pid_sel}")
        new_fam_phone = st.text_input(tr("Edit Family WhatsApp Phone  |  with country code"), value=p["family_phone"] or "", key=f"edit_fam_phone_{pid_sel}")
        new_fam2_name = st.text_input(tr("Edit Second Family Contact Name  |  escalation"), value=p["family2_name"] or "", key=f"edit_fam2_name_{pid_sel}")
        new_fam2_email = st.text_input("Edit Second Family Email", value=p["family2_email"] or "", key=f"edit_fam2_email_{pid_sel}")
        new_fam2_phone = st.text_input("Edit Second Family WhatsApp Phone", value=p["family2_phone"] or "", key=f"edit_fam2_phone_{pid_sel}")
        if st.button(tr("💾 تبدیلیاں محفوظ کریں  |  Save Changes"), key="edit_save"):
            try:
                db.update_patient(con, pid_sel, name=new_name, age=new_age, gender=new_gender,
                                  conditions=new_conditions, phone=new_phone, family_name=new_fam_name,
                                  family_email=new_fam_email, family_phone=new_fam_phone,
                                  family2_name=new_fam2_name, family2_email=new_fam2_email,
                                  family2_phone=new_fam2_phone)
                st.success("Patient updated."); st.rerun()
            except ValueError as e:
                st.error(str(e))
        is_demo = p["name"] == "Demo Patient"
        if is_demo:
            st.caption("ڈیمو مریض حذف نہیں ہوتا — ڈیمو دوبارہ لوڈ کرنے سے ری سیٹ ہو جاتا ہے۔\n\nDemo Patient is protected from deletion; reloading Demo Mode resets it.")
        confirm_del = st.checkbox(tr("میں اس مریض اور اس کا ڈیٹا حذف کرنے کی تصدیق کرتا ہوں  |  I confirm deleting this patient and their data"), key=f"confirm_delete_patient_{pid_sel}")
        if st.button(tr("🗑️ مریض حذف کریں  |  Delete Patient"), key="delete_patient_btn", disabled=is_demo):
            if confirm_del:
                db.delete_patient(con, pid_sel)
                st.session_state.pop(f"confirm_delete_patient_{pid_sel}", None)
                st.success("Patient deleted."); st.rerun()
            else:
                st.warning("Tick the confirmation box first.")

# ---------- Prescription AI ----------
with tabs[2]:
    st.subheader(tr("نسخے کی تصویر اپلوڈ کریں  |  Prescription AI"))
    patients = db.list_patients(con)
    if not patients:
        st.warning("Pehle patient register karein ya Demo Mode load karein.")
    else:
        pid = st.selectbox("Patient", [p["id"] for p in patients],
                           format_func=lambda i: f"{i} — {db.get_patient(con, i)['name']}", key="rx_pid")
        patient = db.get_patient(con, pid)
        uploaded = st.file_uploader("نسخے کی تصویر اپلوڈ کریں  |  Upload prescription image / PDF", type=["png", "jpg", "jpeg", "webp", "pdf", "bmp", "gif", "tiff", "heic"], key="rx_upload")
        col1, col2 = st.columns(2)
        if col1.button(tr("نسخہ پڑھیں  |  Extract with AI"), key="extract_btn", disabled=uploaded is None):
            coord.log("Prescription Agent", "working", "Reading prescription…")
            result = prescription_agent.extract(uploaded.getvalue(), uploaded.name, groq_key)
            st.session_state["extraction"] = result
            coord.log("Prescription Agent", "done", f"Extraction source: {result.get('source')}.")
            st.rerun()
        if col2.button(tr("نمونہ نسخہ استعمال کریں  |  Sample Demo"), key="sample_rx_btn"):
            st.session_state["extraction"] = prescription_agent.sample()
            coord.log("Prescription Agent", "done", "Sample prescription extraction loaded for demo.")
            st.rerun()
        ext = st.session_state.get("extraction")
        if ext:
            st.info(ext.get("note", ""))
            st.write(f"**Extraction source:** `{ext.get('source')}` · **Name on prescription:** {ext.get('patient_name') or '—'}")
            def _norm_name(n):
                import re as _re
                return " ".join(_re.sub(r"[^a-z0-9 ]"," ",str(n or "").lower()).split())
            _rx_name=_norm_name(ext.get("patient_name")); _pt_name=_norm_name(patient["name"])
            mismatch = bool(_rx_name) and _rx_name != _pt_name and _rx_name not in _pt_name and _pt_name not in _rx_name
            override = False
            if mismatch:
                st.warning(f"⚠️ Name mismatch: prescription says “{ext['patient_name']}”, selected patient is “{patient['name']}”.")
                override = st.checkbox(tr("Caregiver override: I confirm this prescription belongs to the selected patient  |  audit note will be saved"),
                                       key="rx_override")
            meds = ext.get("medicines", [])
            if not meds:
                st.warning("اس تصویر میں کوئی دوا نہیں ملی۔ براہ کرم اصل نسخے کی صاف تصویر اپلوڈ کریں جس میں دوا کا نام لکھا ہو۔ "
                           "(No medicine found in this image. Please upload a clear photo of the actual prescription with medicine names.)")
            existing_names = [m["name"] for m in db.list_patient_medicines(con, pid)]
            flags, passes = safety_checks(meds, existing_names=existing_names)
            for f in flags:
                st.info("💡 "+f)
            for ok in passes:
                st.success(ok)
            coord.log("Safety Agent", "done", f"{len(flags)} safety warning(s) found.")
            edited = []
            for i, med in enumerate(meds):
                st.markdown(f"#### Medicine {i+1} — confidence {int(float(med.get('confidence') or 0)*100)}%"
                            + (" · "+tr("براہ کرم چیک کریں  |  please verify") if med.get("needs_review") else ""))
                e = {}
                e["name"] = st.text_input("Medicine Name", value=med.get("name", ""), key=f"med_name_{i}")
                e["strength"] = st.text_input("Strength", value=med.get("strength", ""), key=f"med_strength_{i}")
                e["dosage"] = st.text_input("Dosage", value=med.get("dosage", ""), key=f"med_dosage_{i}")
                e["frequency"] = st.text_input("Frequency", value=med.get("frequency", ""), key=f"med_freq_{i}")
                e["timing"] = st.text_input("Timing", value=med.get("timing", ""), key=f"med_timing_{i}")
                e["instructions"] = st.text_input(tr("Instructions  |  Urdu/simple"), value=med.get("instructions", ""), key=f"med_instr_{i}")
                e["quantity"] = st.number_input(tr("گولیاں باقی  |  Tablets remaining, 0 = unknown"), min_value=0, value=int(med.get("quantity") or 0), key=f"med_qty_{i}") or None
                e["duration_days"] = st.number_input(tr("کورس کے دن  |  Course duration days, 0 = unknown"), min_value=0, value=int(med.get("duration_days") or 0), key=f"med_duration_{i}") or None
                e["follow_up_after_days"] = st.number_input(tr("ڈاکٹر سے دوبارہ ملاقات کتنے دن بعد  |  Follow-up after days, 0 = none"), min_value=0, value=0, key=f"med_followup_{i}") or None
                e["reminder_times"] = st.text_input("Reminder Times (HH:MM, comma separated)",
                                                    value=med.get("reminder_times", "08:00"), key=f"med_times_{i}")
                _codes={"OD":"دن میں ایک بار · Once daily","BD":"دن میں دو بار · Twice daily","BID":"دن میں دو بار · Twice daily",
                        "TD":"دن میں تین بار · Three times daily","TID":"دن میں تین بار · Three times daily",
                        "QD":"دن میں چار بار · Four times daily","QID":"دن میں چار بار · Four times daily",
                        "AC":"کھانے سے پہلے · Before meals","DC":"کھانے کے بعد · After meals","PC":"کھانے کے بعد · After meals",
                        "HS":"سونے سے پہلے · At bedtime","SOS":"جب ضرورت ہو · When needed"}
                _f=str(e["frequency"] or "").strip().upper(); _t=str(e["timing"] or "").strip().upper()
                _mean=[_codes[c] for c in (_f,_t) if c in _codes]
                if _mean:
                    st.markdown("**💡 " + " | ".join(_mean) + "**")
                st.caption(urdu_instruction(e))
                edited.append(e)
            verified = st.checkbox("Caregiver verification: I checked every medicine, dose and time above", key="rx_verified")
            if st.button(tr("✅ تصدیق شدہ دوائیں محفوظ کریں  |  Save Verified Medicines"), key="save_meds_btn", disabled=not meds):
                if mismatch and not override:
                    st.error("Name mismatch hai — caregiver override tick karein ya sahi patient select karein.")
                elif not verified:
                    st.error("Caregiver verification checkbox lazmi hai.")
                elif any(not e["reminder_times"].strip() for e in edited):
                    st.error("Har medicine ke reminder times lazmi hain.")
                else:
                    # Validate EVERYTHING before saving anything (no partial save):
                    # medicine name, HH:MM times, duplicates vs existing + within batch.
                    try:
                        prepared = []
                        seen_keys = set()
                        for e in edited:
                            name = str(e.get("name") or "").strip()
                            if not name:
                                raise ValueError("دوا کا نام لازمی ہے۔\n\nMedicine name is required.")
                            times = [db.validate_reminder_time(t)
                                     for t in e["reminder_times"].split(",") if t.strip()]
                            if not times:
                                raise ValueError("کم از کم ایک وقت لازمی ہے۔\n\nAt least one reminder time is required.")
                            key = (name.lower(), str(e.get("strength") or "").strip().lower())
                            if key in seen_keys:
                                raise ValueError(f"نقل دوا: {name} دو بار لکھی گئی ہے۔\n\nDuplicate medicine in this prescription: {name}.")
                            seen_keys.add(key)
                            if db.find_duplicate_medicine(con, pid, name, e.get("strength", "")):
                                raise ValueError(
                                    f"یہ دوا پہلے سے موجود ہے: {name} {e.get('strength','')} — نقل محفوظ نہیں کی گئی۔ "
                                    f"(Duplicate blocked: {name} already exists for this patient.)")
                            med = {k: v for k, v in e.items() if k != "reminder_times"}
                            prepared.append((med, times))
                    except ValueError as ve:
                        st.error(str(ve))
                        prepared = None
                    if prepared:
                        try:
                            for med, times in prepared:
                                db.add_medicine_with_schedule(con, pid, med, times, verified_by="Caregiver")
                        except ValueError as ve:
                            st.error(str(ve))
                        else:
                            if mismatch and override:
                                db.audit(con, "name_mismatch_override",
                                         f"prescription={ext.get('patient_name')} patient={patient['name']} at={db.now_pkt().isoformat(timespec='seconds')}")
                            coord.log("Reminder Agent", "done", "Verified schedule saved; today's doses created for all reminder times.")
                            st.session_state.pop("extraction", None)
                            st.success(f"✅ Verified medicines saved for {patient['name']} at {db.now_pkt().strftime('%I:%M %p PKT')}. "
                                       "Audit: Verified by caregiver.")
                            st.rerun()

# ---------- Schedule ----------
with tabs[3]:
    st.subheader(tr("دوا کا شیڈول  |  Medication Schedule"))
    schedules = db.list_schedules(con, active_only=True)
    if schedules:
        for s in schedules:
            st.markdown(f'<div style="background:linear-gradient(135deg,#ffffff,#e8f5e9);border:2px solid #2e7d32;border-radius:16px;padding:1rem 1.2rem;margin:0.6rem 0;box-shadow:0 4px 14px rgba(46,125,50,.18)"><b style="font-size:1.3rem;color:#14532d">{esc(s["patient_name"])} — {esc(s["medicine_name"])} {esc(s["strength"])}</b><br><span style="font-size:1.1rem">{tr(timing_label(s["reminder_time"], s["instructions"]))} · {s["reminder_time"]} · {s["dosage"] or ""} · {s["frequency"] or ""}</span></div>', unsafe_allow_html=True)
        st.dataframe(pd.DataFrame([{
            "Patient": s["patient_name"], "Medicine": s["medicine_name"], "Strength": s["strength"] or "—",
            "Dosage": s["dosage"] or "—", "Frequency": s["frequency"] or "—",
            "Reminder Time": s["reminder_time"],
            "Tablets Left": s["quantity_remaining"] if s["quantity_remaining"] is not None else "—",
            "Follow-up": s["follow_up_date"] or "—",
            "Active": "Yes" if s["active"] else "No",
        } for s in schedules]), width='stretch')
        sched_by_id = {s["id"]: s for s in schedules}
        sid = st.selectbox("Choose a schedule to deactivate", [s["id"] for s in schedules],
                           format_func=lambda i: f"{sched_by_id[i]['patient_name']} — {sched_by_id[i]['medicine_name']} {sched_by_id[i]['strength'] or ''} · {sched_by_id[i]['reminder_time']}",
                           key="deactivate_sid")
        confirm = st.checkbox("I confirm deactivating this schedule", key=f"confirm_deactivate_{sid}")
        if st.button("⏸️ Deactivate Schedule", key="deactivate_btn"):
            if confirm:
                db.deactivate_schedule(con, sid)
                st.session_state.pop(f"confirm_deactivate_{sid}", None)
                st.success("Schedule deactivated. Today's pending doses for it are hidden."); st.rerun()
            else:
                st.warning("Tick the confirmation box first.")
    else:
        st.write("No active schedules. Load Demo Mode or save verified medicines.")

    inactive = [x for x in db.list_schedules(con, active_only=False) if not x["active"]]
    if inactive:
        st.subheader(tr("بند شیڈول دوبارہ شروع کریں  |  Reactivate Schedule"))
        inactive_by_id = {x["id"]: x for x in inactive}
        rid = st.selectbox("Choose an inactive schedule", [x["id"] for x in inactive],
                           format_func=lambda i: f"{inactive_by_id[i]['patient_name']} — {inactive_by_id[i]['medicine_name']} {inactive_by_id[i]['strength'] or ''} · {inactive_by_id[i]['reminder_time']}",
                           key="reactivate_sid")
        if st.button("▶️ Reactivate Schedule", key="reactivate_btn"):
            db.reactivate_schedule(con, rid); st.success("Schedule reactivated."); st.rerun()

# ---------- Dose Tracking ----------
with tabs[4]:
    st.subheader(tr("آج کی خوراکیں  |  Today's Doses"))
    if st.button(tr("🚨 خوراک چھوٹنے کا ڈیمو  |  Simulate Missed Dose"), key="simulate_dose_tab"):
        simulate_missed()
    doses = db.list_doses(con)
    if not doses:
        st.write("No doses today. Load Demo Mode.")
    for d in doses:
        st.markdown(f'<div style="background:linear-gradient(135deg,#ffffff,#e8f5e9);border:2px solid #2e7d32;border-radius:16px;padding:1rem 1.2rem;margin:0.8rem 0 0.4rem;box-shadow:0 4px 14px rgba(46,125,50,.18)"><b style="font-size:1.35rem;color:#14532d">💊 {esc(d["patient_name"])} — {esc(d["medicine_name"])} {esc(d["strength"])}</b></div>', unsafe_allow_html=True)
        st.write(f"{tr(timing_label(d['reminder_time'], d['instructions']))} · {d['dosage'] or ''} · "
                 f"Time {d['reminder_time']} · Status: **{d['status']}**"
                 + (f" · Snoozed until {format_pkt(d['snoozed_until'])}" if d["snoozed_until"] else "")
                 + (f" · وجہ  |  Reason: {db.missed_reason_label(d['missed_reason'])}" if d["missed_reason"] else "")
                 + (f" · گولیاں باقی  |  Tablets left: {d['quantity_remaining']}" if d["quantity_remaining"] is not None else ""))
        resolved = d["status"] in ("Taken", "Skipped")
        future = not dose_is_due(d)
        if future and not resolved:
            urdu("⏳ ابھی وقت نہیں ہوا۔")
            st.caption(tr("بٹن وقت پر کھلیں گے۔  |  Not due yet — buttons open at dose time."))
        if resolved:
            st.caption("✅ یہ خوراک مکمل ہو چکی ہے۔\n\nResolved — status cannot be flipped here.")
        reason_sel = st.selectbox(tr("نہ لینے کی وجہ  |  Reason if skipped"),
                                  [c for c, _, _ in db.MISSED_REASONS],
                                  format_func=db.missed_reason_label, key=f"reason_{d['id']}",
                                  disabled=resolved or future)
        cols = st.columns(4)
        if cols[0].button(tr(f"✅ دوا لے لی  |  Mark Taken #{d['id']}"), key=f"taken_{d['id']}", disabled=resolved or future):
            db.set_dose_status(con, d["id"], "Taken", "manual")
            coord.log("Monitoring Agent", "done", f"Dose #{d['id']} marked Taken.")
            st.rerun()
        if cols[1].button(tr(f"⏭️ نہیں لی  |  Mark Skipped #{d['id']}"), key=f"skipped_{d['id']}", disabled=resolved or future):
            db.set_dose_status(con, d["id"], "Skipped", "manual", reason=reason_sel); st.rerun()
        if cols[2].button(tr(f"😴 بعد میں یاد دلاؤ  |  Snooze 10 min #{d['id']}"), key=f"snooze_{d['id']}", disabled=resolved or future):
            db.snooze_dose(con, d["id"], 10)
            coord.log("Reminder Agent", "done", f"Dose #{d['id']} snoozed 10 minutes.")
            st.rerun()
        if cols[3].button(tr(f"🔊 اردو آواز سنیں  |  Urdu Voice Reminder #{d['id']}"), key=f"voice_{d['id']}"):
            text = reminder_text(d["patient_name"], d["medicine_name"], d["strength"] or "", d["dosage"] or "", d["reminder_time"], d["instructions"] or "")
            audio, note = urdu_tts(text)
            urdu(text, big=True); st.caption(note)
            if audio:
                st.audio(audio, format="audio/mp3")
                st.download_button(tr("⬇️ آواز ڈاؤن لوڈ کریں  |  Download Voice Reminder"), audio,
                                   f"sehat-saathi-reminder-{d['id']}.mp3", "audio/mp3", key=f"dl_voice_{d['id']}")
            coord.log("Reminder Agent", "done", f"Urdu voice reminder generated for dose #{d['id']}." if audio else "Urdu voice generation failed; text shown.")
    st.divider()
    st.subheader(tr("🎙️ بول کر تصدیق کریں — «میں نے دوا لے لی»  |  Voice Confirmation"))
    voice_doses = [d for d in doses if d["status"] not in ("Taken", "Skipped") and dose_is_due(d)]
    if voice_doses:
        voice_by_id = {d["id"]: d for d in voice_doses}
        vid = st.selectbox("Dose for voice confirmation", [d["id"] for d in voice_doses],
                           format_func=lambda i: f"{voice_by_id[i]['patient_name']} — {voice_by_id[i]['medicine_name']} {voice_by_id[i]['strength'] or ''} · {voice_by_id[i]['reminder_time']}",
                           key="voice_dose_id")
        audio_in = st.audio_input("بولیں: «میں نے دوا لے لی»  |  Record your voice", key="voice_input")
        if st.button(tr("🎙️ آواز سمجھیں اور تصدیق کریں  |  Transcribe & Confirm"), key="transcribe_btn"):
            if audio_in is None:
                st.warning("Pehle voice record karein, ya demo simulation use karein.")
            else:
                result = transcribe_audio(audio_in.getvalue(), groq_key)
                st.write(f"Transcript: {result['text'] or '—'}")
                st.caption(result["note"])
                status = interpret_confirmation(result["text"])
                if status == "Snoozed":
                    db.snooze_dose(con, vid, 10)
                    coord.log("Voice Assistant Agent", "done", "Voice: baad mein — dose snoozed 10 minutes.")
                    st.success("ٹھیک ہے، 10 منٹ بعد یاد دلائیں گے۔\n\nSnoozed."); st.rerun()
                elif status:
                    db.set_dose_status(con, vid, status, "voice")
                    coord.log("Voice Assistant Agent", "done", f"Voice confirmation understood: {status}.")
                    st.success(f"Dose marked {status} by voice."); st.rerun()
                else:
                    st.warning("Voice samajh nahi aayi. Manual button use karein.")
        if st.button(tr("Demo Voice Simulation: “Maine dawa le li”  |  labelled demo, no mic"), key="demo_voice_btn"):
            status = interpret_confirmation("Maine dawa le li")
            db.set_dose_status(con, vid, status, "voice_demo_simulation")
            coord.log("Voice Assistant Agent", "done", "DEMO simulation transcript understood: Taken. (Not real mic transcription.)")
            st.success("Demo simulation: dose marked Taken. Ye asal mic transcription nahi thi.")
            st.rerun()

# ---------- Family Alerts ----------
with tabs[5]:
    st.markdown('<div style="background:linear-gradient(135deg,#b71c1c,#e53935);color:white;border-radius:16px;padding:1rem 1.2rem;margin:0.6rem 0;box-shadow:0 4px 14px rgba(183,28,28,.3)"><b style="font-size:1.4rem">'+tr("خاندان کے الرٹ اور لاگ  |  Family Alerts & Log")+'</b></div>', unsafe_allow_html=True)
    st.write("ترتیب: خوراک کا وقت → یاد دہانی دوبارہ → مہلت ختم → خاندان کو الرٹ (ایپ + ای میل + واٹس ایپ) → خاندان کی تصدیق → دوسرے رابطے کو الرٹ۔ اصل نظام میں دوسرا الرٹ تب جاتا ہے جب پہلا 30 منٹ تک تصدیق نہ ہو؛ ڈیمو بٹن پورا سلسلہ فوراً دکھاتا ہے۔\n\n"
             "Flow: Dose Due → Reminder Repeated → Grace Period Over → Family Alert (in-app + email + WhatsApp) → Family Acknowledge → Second Contact. In the real system the second alert goes only if the first is not acknowledged in 30 minutes; the Simulate button shows the full ladder instantly for demo.")
    if st.button(tr("🚨 خوراک چھوٹنے کا ڈیمو  |  Simulate Missed Dose"), key="simulate_alerts_tab"):
        simulate_missed()
    st.divider()
    st.subheader(tr("✉️ ای میل سیٹ اپ ٹیسٹ  |  Email Setup Test"))
    test_email = st.text_input(tr("ٹیسٹ ای میل  |  Test Email Address"), key="test_email_addr")
    if st.button(tr("✉️ ٹیسٹ ای میل بھیجیں  |  Send Test Email"), key="send_test_email_btn"):
        if not test_email or "@" not in test_email:
            st.error("Sahi email likhein.\n\nPlease enter a valid email address.")
        else:
            from services.notification_service import send_email as _send_test, test_email_html as _test_html
            ok, note = _send_test(test_email, "Sehat Saathi AI — Email Setup Test",
                "السلام علیکم! یہ صحت ساتھی AI کی ٹیسٹ ای میل ہے۔ ای میل الرٹ سیٹ اپ درست کام کر رہا ہے۔\n\n"
                "Hello! This is a test email from Sehat Saathi AI. Your email alert setup is working correctly.",
                email_config, html_body=_test_html())
            if ok:
                st.success("ٹیسٹ ای میل بھیج دی گئی۔ ان باکس چیک کریں۔\n\nTest email sent. Please check your inbox.")
            else:
                st.error(f"ای میل نہیں گئی: {note}\n\nEmail could not be sent: {note}")
    db.record_refill_alerts(con)
    for w in refill_warnings(con):
        st.warning(w)
    for w in follow_up_warnings(con):
        st.info(w)
    sim = st.session_state.get("last_simulation")
    if sim:
        st.success("Last simulation steps:")
        for step in sim:
            st.write(f"Level {step['level']} — {step['label']}: {step['note']}")
    doses = [d for d in db.list_doses(con) if d["status"] == "Missed / Alerted"]
    for d in doses:
        link = whatsapp_link(d["family_phone"], alert_message(d))
        wa_msg = alert_message(d)
        st.error(f"🔴 {esc(d['patient_name'])} کی {esc(d['medicine_name'])} کی خوراک کنفرم نہیں ہوئی۔\n\n{esc(d['patient_name'])} — {esc(d['medicine_name'])} {esc(d['strength'])} dose {format_pkt(d['scheduled_at'])} not confirmed.")
        if link:
            whatsapp_smart_button(d["family_phone"], wa_msg)
        else:
            st.caption("Family WhatsApp number nahi diya gaya — in-app/email alert log mein record hai.")
    alerts = db.list_alerts(con, 50)
    if alerts:
        st.dataframe(pd.DataFrame([{
            "Patient": a["patient_name"], "Medicine": a["medicine_name"], "Alert Type": a["alert_type"],
            "Level": a["level"], "Recipient": mask_recipient(a["recipient"]),
            "Channel": a["channel"], "Status": a["status"], "Sent At  |  PKT": format_pkt(a["sent_at"]),
            "Acknowledged By": a["acknowledged_by"] or "—", "Acknowledged At  |  PKT": format_pkt(a["acknowledged_at"]) if a["acknowledged_at"] else "—",
        } for a in alerts]), width='stretch')
        unack = [a for a in alerts if a["level"] >= 2 and a["channel"] not in ("email", "whatsapp_click_to_send") and not a["acknowledged_at"]]
        for a in unack:
            _ack_lang=st.session_state.get("ui_lang","both")
            _ack_word={"urdu":"تصدیق کریں","english":"Acknowledge"}.get(_ack_lang,"تصدیق کریں | Acknowledge")
            st.markdown(f'<div style="background:#fff8e1;border:2px solid #F59E0B;border-radius:14px;padding:0.8rem 1rem;margin:0.6rem 0"><b>🔔 {esc(a["patient_name"])} — {esc(a["medicine_name"])}</b><br><small>{format_pkt(a["sent_at"])}</small></div>', unsafe_allow_html=True)
            if st.button(f"✅ {_ack_word}", key=f"ack_{a['id']}", use_container_width=True):
                acknowledge(con, a["id"], by="Family")
                coord.log("Family Alert Agent", "done", f"Alert #{a['id']} acknowledged by family.")
                st.rerun()
    else:
        st.write("No alerts yet. Simulate a missed dose to see the full escalation.")


def make_pdf(df, title):
    try:
        import fitz
        doc=fitz.open(); page=doc.new_page(); y=50
        page.insert_text((50,y),title,fontsize=16); y+=30
        for _,row in df.iterrows():
            line=" | ".join(str(v) for v in row.values)
            page.insert_text((50,y),line[:110],fontsize=9); y+=16
            if y>780: page=doc.new_page(); y=50
        return doc.tobytes()
    except Exception:
        return b""

# ---------- Reports ----------
with tabs[6]:
    st.subheader(tr("دوا کی پابندی رپورٹ  |  Adherence Report"))
    adh = db.adherence(con, due_only=True)
    st.metric(tr("وقت پر خوراکوں کی پابندی  |  Adherence of Due Doses"), f"{adh['percent']}%",
              help=f"{adh['taken']} taken of {adh['total']} due doses  |  future excluded")
    breakdown = " · ".join(f"{k}: {v}" for k, v in sorted(adh["counts"].items())) or "—"
    st.write(f"Taken: {adh['taken']} · Due total: {adh['total']} · {breakdown}")
    st.subheader(tr("📅 ہفتہ وار پابندی — آخری 7 دن  |  Weekly Adherence, Last 7 Days"))
    weekly = db.weekly_adherence(con)
    if any(w["total"] for w in weekly):
        wdf = pd.DataFrame([{"Day": f"{w['day']} {w['date'][5:]}", "Date": w["date"],
                             "Adherence %": w["percent"], "Taken": w["taken"], "Total": w["total"],
                             "Note": "No doses" if not w["total"] else ""} for w in weekly])
        try:
            import altair as alt
            chart = alt.Chart(wdf).mark_bar().encode(
                x=alt.X("Day:N", sort=list(wdf["Day"]), title="Day  |  chronological"),
                y=alt.Y("Adherence %:Q", scale=alt.Scale(domain=[0, 100])),
                tooltip=["Date", "Taken", "Total", "Adherence %", "Note"])
            st.altair_chart(chart, width='stretch')
        except Exception:
            st.bar_chart(wdf.set_index("Day")["Adherence %"])
        st.dataframe(wdf, width='stretch')
    else:
        st.write("ابھی ہفتہ وار ڈیٹا نہیں ہے۔\n\nNo weekly data yet — load Demo Mode.")
    rows = db.per_medicine_adherence(con)
    if rows:
        df = pd.DataFrame([{
            "Patient": r["patient_name"], "Medicine": r["medicine_name"], "Strength": r["strength"] or "—",
            "Taken": r["taken"], "Total Doses": r["total"],
            "Adherence %": round(100 * r["taken"] / r["total"], 1) if r["total"] else 0,
        } for r in rows])
        st.dataframe(df, width='stretch')
        _dc=st.columns(2)
        _dc[0].download_button(tr("رپورٹ ڈاؤن لوڈ کریں  |  Download CSV"), csv_safe(df).to_csv(index=False).encode(),
                           "sehat_saathi_adherence.csv", "text/csv", key="csv_btn")
        _dc[1].download_button(tr("📄 رپورٹ PDF ڈاؤن لوڈ کریں  |  Download PDF Report"), make_pdf(df,"Sehat Saathi AI - Adherence Report"),
                           "sehat_saathi_adherence.pdf", "application/pdf", key="pdf_btn")
        st.bar_chart(df.set_index("Medicine")["Adherence %"])
    else:
        st.write("No dose data yet.")
    st.subheader(tr("🗂️ خوراک کی تفصیل اور وجوہات  |  Dose History & Missed Reasons"))
    history = db.dose_history(con, 100)
    if history:
        hdf = pd.DataFrame([{
            "Date": h["dose_date"], "Time": h["reminder_time"], "Patient": h["patient_name"],
            "Medicine": h["medicine_name"], "Strength": h["strength"] or "—",
            "Status": h["status"],
            "Missed Reason": db.missed_reason_label(h["missed_reason"]) if h["missed_reason"] else "—",
            "Confirmed At  |  PKT": format_pkt(h["confirmed_at"]) if h["confirmed_at"] else "—",
            "Method": h["input_method"] or "—",
            "Family Email": mask_email(h["family_email"]), "Family Phone": mask_phone(h["family_phone"]),
        } for h in history])
        st.dataframe(hdf, width='stretch')
        _hc=st.columns(2)
        _hc[0].download_button(tr("تفصیلی رپورٹ ڈاؤن لوڈ کریں  |  Download Dose History CSV"),
                           csv_safe(hdf).to_csv(index=False).encode(),
                           "sehat_saathi_dose_history.csv", "text/csv", key="history_csv_btn")
        _hc[1].download_button(tr("📄 تفصیلی رپورٹ PDF ڈاؤن لوڈ کریں  |  Download Dose History PDF"), make_pdf(hdf,"Sehat Saathi AI - Dose History"),
                           "sehat_saathi_dose_history.pdf", "application/pdf", key="history_pdf_btn")

st.caption("ہیکاتھون پروٹوٹائپ ہے۔ اے آئی تشخیص یا خوراک کا فیصلہ نہیں کرتی — نگہداشت کرنے والے کی تصدیق ضروری ہے۔\n\n"
           "Hackathon prototype. AI does not diagnose or decide doses — caregiver verification is required.")
