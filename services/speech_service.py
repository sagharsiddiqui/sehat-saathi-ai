import asyncio, io
FEMALE_VOICE="ur-PK-UzmaNeural"  # female Pakistani Urdu voice (Microsoft Edge TTS)

def _edge_tts(text):
    import edge_tts
    async def run():
        buf=io.BytesIO()
        async for chunk in edge_tts.Communicate(text,FEMALE_VOICE).stream():
            if chunk["type"]=="audio": buf.write(chunk["data"])
        return buf.getvalue()
    return asyncio.run(run())

def urdu_tts(text):
    """Female Urdu voice first (edge-tts ur-PK-UzmaNeural).
    Fallback: gTTS Urdu (gender not selectable there — stated honestly).
    Returns (audio_bytes_or_None, note_urdu_first). Text card must always stay visible."""
    try:
        audio=_edge_tts(text)
        if audio: return audio,"🔊 خواتین کی اردو آواز (Uzma) — Female Urdu voice (ur-PK-UzmaNeural)."
        raise RuntimeError("empty audio")
    except Exception as e:
        try:
            from gtts import gTTS
            buf=io.BytesIO(); gTTS(text=text,lang="ur").write_to_fp(buf)
            return buf.getvalue(),("🔊 اردو آواز تیار ہے (gTTS) — نوٹ: اس میں آواز کا انتخاب نہیں ہوتا۔ "
                                   "Urdu voice via gTTS fallback; female voice service unavailable right now.")
        except Exception:
            return None,"⚠️ آواز نہیں بن سکی۔ براہ کرم اسکرین پر لکھا پیغام پڑھیں۔ (Voice could not be generated; read the text card.)"

def spoken_time_urdu(reminder_time):
    try:
        h,m=[int(x) for x in str(reminder_time).split(":")[:2]]
    except Exception:
        return ""
    part="صبح" if h<12 else "دوپہر" if h<17 else "شام" if h<21 else "رات"
    h12=h%12 or 12
    return f"{part} {h12} بجے" + (f" {m} منٹ" if m else "")

def reminder_text(patient,medicine,strength,dosage,reminder_time=""):
    when=spoken_time_urdu(reminder_time)
    return (f"السلام علیکم {patient}۔ آپ کی دوا کا وقت ہو گیا ہے۔"
            + (f" وقت: {when}۔" if when else "")
            + f" {medicine} {strength}، {dosage} لے لیں، اور پھر بتائیں: میں نے دوا لے لی۔")
