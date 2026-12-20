# Sehat Saathi AI 💊

**Multi-Agent Urdu Voice-Based Medication Assistance System**
Pak Angels Generative & Agentic AI Training — Cohort 12 Mid-Term Hackathon

> Ek line pitch: Sehat Saathi AI buzurg patients ke liye Urdu voice medication companion hai — verified schedule, voice reminder, bol kar dose confirmation, aur dose miss ho to family ko foran alert.

**Safety rule:** AI dose decide nahi karta, diagnosis nahi karta, prescription change nahi karta. Prescription se nikli har information pehle patient/caregiver verify karta hai, phir save hoti hai.

## Core feature: Patient + Family Alert Escalation

1. **Dose due:** Bara visual card (dawa, dose, 🌅 subah / ☀️ dopahar / 🌙 raat, khane se pehle/baad), Urdu voice reminder, **Mark Taken / Mark Skipped / Snooze**.
2. **Reminder repeated:** Grace period mein patient ko dobara reminder.
3. **Grace period over:** Family ko alert — in-app laal alert card + alert log (timestamp ke saath) + email (agar SMTP configured ho) + WhatsApp click-to-send link.
4. **Family acknowledge:** "Main ne dekh liya" button, kis ne kab dekha record hota hai.
5. **Second contact escalation:** Asal (worker) mode mein dusre family contact ko alert tab jata hai jab pehla family alert 30 minute tak acknowledge na ho.
6. **🚨 Simulate Missed Dose** button poora escalation ladder demo ke liye seconds mein live dikhata hai (simulation hai — asal system mein Level 3 acknowledge-timeout ke baad jata hai).
7. **No spam:** Ek dose par har level ka sirf ek alert — duplicates database level par roke gaye hain.

## Other features

- 🔓 Open demo — koi login/password nahi, app kholte hi dashboard (winner-pattern). Upar wazeh banner: **sirf demo/nakli data, asal patient data na daalein**
- 🤖 Live Agent Activity panel — Prescription / Safety / Reminder / Family Alert / Monitoring agents ka asal kaam checkmarks ke saath
- 👤 Patients: add/edit/delete, search, validation, family email masked
- 📸 Prescription AI: upload → extraction (confidence + needs-review flags) → naam mismatch warning + caregiver override audit → editable verification → sirf verified save. Sample prescription demo button bhi hai
- 🗓️ Schedule: insaani labels, tasveeri timing cards, deactivate confirmation ke saath, twice-daily = do reminder rows
- 🎙️ Voice confirmation: mic se "Maine dawa le li" → Groq Whisper → dose Taken. Key na ho to manual + labelled demo simulation
- 📊 Dashboard: foran refresh metrics, adherence, streak, upcoming dose, **refill warning** aur **doctor follow-up reminder**
- 💊 **Refill warning (دوا ختم ہونے والی ہے):** goliyan track hoti hain (Mark Taken par kam hoti hain); 3 din ya kam stock bache to Dashboard + Family Alerts par Urdu+English warning aur alert log entry (roz ek hi, duplicate nahi). Demo mein Cetirizine sirf 2 goliyan ke saath ye warning khud dikhti hai
- 🩺 **Doctor follow-up reminder:** course duration ya follow-up date save ho to 3 din ke andar Dashboard/Family Alerts par yaad dehani (demo: Paracetamol follow-up 2 din baad)
- 📝 **Missed-dose reason:** dose na lene ki wajah (بھول گیا / دوا ختم تھی / طبیعت خراب / باہر تھا / دیگر) Dose Tracking aur Patient Mode se select hoti hai, Reports table + CSV mein dikhti hai
- 🚨 **Emergency button (مدد چاہیے):** Patient Mode mein bara laal button — dabane par family alert log entry + WhatsApp click-to-send link, patient ko imaandar tasdeeq (WhatsApp auto-send nahi hota; number na ho to app saaf kehti hai ke family ko khabar nahi gayi). Button spam par ek minute mein sirf ek emergency alert banta hai
- 📈 Reports: sahi adherence math, **hafta waar (7 din) adherence chart**, per-medicine table, dose history + missed reasons, CSV downloads
- 🎬 One-click Demo Mode: sample patient + medicines + aaj ki doses. **Dobara load karne se demo doses fresh pending reset ho jati hain** (presenter rerun ke liye; dusre patients untouched). Demo Patient delete se protected hai
- 👵 **Patient Mode (مریض موڈ)** — sidebar se mode switch: buzurg patient ke liye simple single screen. Sirf aaj ki doses baray Urdu cards mein (صبح/دوپہر/رات, dawa ka naam Urdu script mein, khane se pehle/baad, اگلی دوا highlighted), baray buttons: **🔊 آواز سنیں** (female Urdu voice), **✅ دوا لے لی**, **⏰ بعد میں یاد دلاؤ**, aur agli dose par bol kar confirmation. Koi table/settings/delete nahi. Caregiver Mode (نگہداشت موڈ) default hai, us mein saare tabs hain.

## اردو پہلے (Urdu-first) + خواتین کی آواز (Female voice)

- **Urdu is the core language:** primary UI labels Urdu script mein hain, chhota English subtitle saath hai. Patient-facing cards/buttons baray font mein hain. Urdu blocks RTL CSS se right-aligned hain (Streamlit RTL limited hai, is liye scoped CSS use hua hai).
- **Voice:** Urdu voice reminder **female Pakistani Urdu voice `ur-PK-UzmaNeural`** (Microsoft Edge TTS, `edge-tts`) se banti hai, **slow clear rate (-18%) aur volume +10%** ke saath taake buzurg asaani se samjhein. Reminder text chhoti paused Urdu sentences mein hota hai; medicine naam Urdu script mein bole jate hain (Paracetamol → پیراسیٹامول) aur strength/dose Urdu alfaaz mein (500 mg → پانچ سو ملی گرام، 1 tablet → ایک گولی). Agar network/service available na ho to gTTS Urdu fallback hai — wahan gender select nahi hota, app ye baat saaf likhti hai. Text card hamesha screen par rehta hai.
- **Urdu fonts:** Google Fonts **Noto Nastaliq Urdu** headings/patient big text ke liye (line-height 2.4, text clip nahi hota) aur **Noto Naskh Arabic** body/labels/tabs/buttons ke liye.
- **Voice confirmation** Urdu script aur Roman Urdu dono samajhta hai: «میں نے دوا لے لی», "kha li", "ho gaya", «نہیں لی», «بعد میں» (snooze).
- Family alert message Urdu + English dono mein jata hai. Reports headings Urdu-first hain.
- Note: gTTS/Edge TTS ki Urdu quality network aur service par munhasir hai — demo se pehle ek dafa sun kar check karein.

## Tech stack

Python · Streamlit · SQLite · Groq API (vision extraction + Whisper) · edge-tts female Urdu voice ur-PK-UzmaNeural (gTTS fallback) · SMTP email · WhatsApp click-to-send (wa.me)

App **bina API key ke bhi demo mode mein poori chalti hai** — sample extraction clearly labelled hoti hai, kabhi jhoota dawa nahi ke AI ne parha.

## Run locally

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   |   Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

> **Sid ke Windows laptop par:** bare `python` Microsoft Store kholta hai. Hamesha full path use karein:
> `"C:\Users\Saghar Siddique\AppData\Local\Python\bin\python.exe" -m streamlit run app.py`
> `.bat` files use na karein.

**Koi login nahi hai** — hackathon demo seedha khulta hai. Sirf demo/nakli data istemal karein, asal patient data bilkul na daalein. Production version mein har user ka signup/login (Supabase Auth) lazmi hoga, taake har family sirf apne patients dekhe.

## Secrets (Streamlit Cloud → Settings → Secrets)

`.streamlit/secrets.toml.example` dekhein. Real values kabhi GitHub par commit na karein. `APP_PASSWORD` ab nahi chahiye — demo mein login nahi hai.

```toml
GROQ_API_KEY = ""        # optional: AI extraction + Whisper ke liye
SMTP_HOST = ""           # optional: family email alerts ke liye
SMTP_PORT = "587"
SMTP_USER = ""
SMTP_PASSWORD = ""
SMTP_FROM = ""
```

## ⚠️ Alerts jab app band ho — honest limitation + production architecture

**Sach ye hai:** Streamlit-only deployment mein app so jaye to scheduler ruk jata hai aur alert nahi jayega. Local SQLite ke saath alag worker app ki database dekh bhi nahi sakta. Demo mein is liye app khula rakhein aur Simulate button se flow dikhayein — **ye dawa kabhi na karein ke band app se alert jayega.**

**Production fix (alert engine UI se alag banaya gaya hai):**

```
Streamlit UI ──┐
               ├── Cloud DB (Supabase / Postgres) ── alert_worker.py (har 5 minute)
Family phone ──┘         doses + alerts tables        cron / GitHub Actions / Render / Railway
```

- `alert_worker.py` standalone script hai: due/unconfirmed doses check karke family alerts bhejta/record karta hai. UI khuli ho ya na ho, worker chalta rahe to alert jayega — **basharte ke worker aur UI ek hi cloud database share karein.**
- `.github/workflows/alert-worker.yml.example` GitHub Actions cron template hai (har 5 minute). Enable karne ke liye repo mein manually rename karke `alert-worker.yml` karein aur secrets set karein. Note: GitHub cron 5 minute se kam nahi hota aur delay ho sakta hai.
- Behtar production option: Render/Railway par hamesha chalne wala worker + Supabase Postgres.
- Migration path: `database/db.py` ke functions wahi rahenge, sirf connection SQLite se Postgres par jayega.

Worker manually chalana:

```bash
python alert_worker.py
```

## Presenter notes (QA fixes)
- Future dose Taken/Skipped/Snooze nahi ho sakti — «ابھی وقت نہیں ہوا» dikhta hai; buttons dose time par khulte hain. Resolved dose ka status flip nahi hota.
- Simulate Missed Dose: due dose ho to wahi simulate hoti hai; koi due dose na ho to agli dose **labelled simulation** ke tor par chalti hai aur us ka status wapas pending kar diya jata hai — future dose asal mein missed nahi dikhti.
- Safety Agent sirf asal warnings ginta hai; duplicate check pass ho to ✓ pass alag dikhta hai, flag nahi.
- Saare timestamps PKT (Asia/Karachi) mein dikhte hain.

## 90-second demo script (judges ke liye)

1. App kholein (koi login nahi) → **One-Click Demo Mode** dabayein. (5s)
2. **Prescription AI** → Sample Prescription → extraction, confidence, safety flags dikhayein → caregiver verify tick → Save. Agent panel mein checkmarks dikhayein. (25s)
3. Sidebar se **👵 مریض موڈ (Patient Mode)** on karein → buzurg ki simple screen: اگلی دوا bara Urdu card → **🔊 آواز سنیں** (female Urdu voice) sunayein → **✅ دوا لے لی** dabayein → "شاباش!" confirmation. **🚨 مدد چاہیے** emergency button bhi dikhayein. Phir نگہداشت موڈ par wapas aayein — Dashboard par **دوا ختم ہونے والی ہے** refill warning aur doctor follow-up reminder khud nazar aayega. (25s)
4. **🚨 Simulate Missed Dose** → reminder repeat → family laal alert → alert log → WhatsApp link → Family Acknowledge. (30s)
5. **Reports** → hafta waar adherence chart, missed-dose reasons aur CSV dikhayein. Aakhri line: "AI dose decide nahi karta, caregiver verify karta hai — aur dose miss ho to family ko khabar milti hai." (10s)

## Tests

```bash
python -m pytest tests/ -v
```

DB logic, alert escalation (no duplicates), adherence math, refill stock/warning, missed-dose reasons, weekly adherence, follow-up logic, emergency alert, worker overdue logic, aur Streamlit AppTest (open access + demo banner, demo mode, simulate missed dose, mark taken, Patient Mode cards/mark-taken/snooze/empty state/emergency) cover hain.

## Project structure

```
app.py                  Streamlit UI
alert_worker.py         Standalone alert worker (cron ke liye)
agents/                 coordinator, prescription, reminder, family_alert,
                        medicine_safety, health_monitoring, translation, voice_assistant
database/db.py          SQLite schema + queries
services/               groq, speech (edge-tts female ur-PK-UzmaNeural primary, gTTS fallback), notification (email/WhatsApp), scheduler
tests/                  pytest + AppTest
.github/workflows/      alert worker cron template (.example)
```

## Team

- **Leader / UI & Integration:** Saghar Siddique
- Muskan Zahid · Farhan Murtaza · Saif Ullah

*Hackathon prototype — demo data only, real patient data na daalein. Ye app doctor/pharmacist ki salah ka badal nahi hai.*
