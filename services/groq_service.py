import base64, json, os, re
try:
    import requests
except Exception:
    requests=None

SAMPLE_EXTRACTION={
 "patient_name":"Demo Patient","source":"sample_demo",
 "medicines":[
  {"name":"Paracetamol","strength":"500 mg","dosage":"1 tablet","frequency":"Twice daily","timing":"After meals","instructions":"Subah aur raat khane ke baad","confidence":0.98,"needs_review":False,"reminder_times":"08:00, 20:00"},
  {"name":"Cetirizine","strength":"10 mg","dosage":"1 tablet","frequency":"Once daily","timing":"At night","instructions":"Raat ko sone se pehle","confidence":0.96,"needs_review":False,"reminder_times":"22:00"}]}

def get_secret(name, st_module=None):
    if st_module is not None:
        try:
            if name in st_module.secrets: return st_module.secrets[name]
        except Exception: pass
    return os.environ.get(name)

def extract_prescription(file_bytes, filename, api_key=None):
    """Return dict with source clearly labelled. Never pretend fallback was AI."""
    if not api_key or requests is None or not filename.lower().endswith((".png",".jpg",".jpeg",".webp")):
        out=json.loads(json.dumps(SAMPLE_EXTRACTION))
        out["note"]="Demo/sample extraction used (no Groq key or unsupported file). Caregiver must verify every field."
        return out
    mime="image/png" if filename.lower().endswith(".png") else "image/jpeg"
    b64=base64.b64encode(file_bytes).decode()
    prompt=("Extract prescription medicines. Return ONLY JSON: {\"patient_name\":str,\"medicines\":[{\"name\":str,\"strength\":str,"
      "\"dosage\":str,\"frequency\":str,\"timing\":str,\"instructions\":str,\"confidence\":0-1,\"needs_review\":bool,\"reminder_times\":\"HH:MM, HH:MM\"}]}. "
      "Pakistani prescription abbreviations: AC=before meals, DC/PC=after meals, HS=at bedtime, "
      "OD=once daily, BD/BID=twice daily, TD/TID=three times daily, QD/QID=four times daily, "
      "SOS=only when needed (no fixed reminder_times, needs_review true), STAT=immediately once. "
      "Map frequency/timing/instructions from these abbreviations and set reminder_times accordingly "
      "(OD 08:00; BD 08:00,20:00; TD 08:00,14:00,20:00; QD 06:00,12:00,18:00,22:00; HS 22:00). "
      "If the image has no medicine names, return an empty medicines list. "
      "Do not invent unclear fields; set needs_review true and confidence low.")
    try:
        r=requests.post("https://api.groq.com/openai/v1/chat/completions",
          headers={"Authorization":f"Bearer {api_key}","Content-Type":"application/json"},
          json={"model":os.environ.get("GROQ_VISION_MODEL","qwen/qwen3.8-27b"),
                "messages":[{"role":"user","content":[{"type":"text","text":prompt},
                {"type":"image_url","image_url":{"url":f"data:{mime};base64,{b64}"}}]}],
                "temperature":0},timeout=60)
        r.raise_for_status(); text=r.json()["choices"][0]["message"]["content"]
        m=re.search(r"\{.*\}",text,re.S); data=json.loads(m.group(0)); data["source"]="groq_ai"
        data["note"]="AI extraction — caregiver verification required before saving."
        return data
    except Exception as e:
        out=json.loads(json.dumps(SAMPLE_EXTRACTION)); out["source"]="sample_fallback_after_error"
        out["note"]=f"AI extraction failed ({type(e).__name__}); sample/demo extraction shown instead. Verify manually."
        return out

def transcribe_audio(audio_bytes, api_key=None):
    if not api_key or requests is None:
        return {"text":"","source":"unavailable","note":"No Groq key: voice transcription unavailable. Use manual confirmation or demo simulation."}
    try:
        r=requests.post("https://api.groq.com/openai/v1/audio/transcriptions",
          headers={"Authorization":f"Bearer {api_key}"},
          files={"file":("voice.wav",audio_bytes,"audio/wav")},
          data={"model":os.environ.get("GROQ_WHISPER_MODEL","whisper-large-v3-turbo"),"language":"ur"},timeout=60)
        r.raise_for_status(); return {"text":r.json().get("text",""),"source":"groq_whisper","note":"Transcribed with Groq Whisper."}
    except Exception as e:
        return {"text":"","source":"error","note":f"Transcription failed ({type(e).__name__}). Use manual confirmation."}
