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

def _vision_call(prompt, mime, b64, api_key):
    r=requests.post("https://api.groq.com/openai/v1/chat/completions",
      headers={"Authorization":f"Bearer {api_key}","Content-Type":"application/json"},
      json={"model":os.environ.get("GROQ_VISION_MODEL","qwen/qwen3.8-27b"),
            "messages":[{"role":"user","content":[{"type":"text","text":prompt},
            {"type":"image_url","image_url":{"url":f"data:{mime};base64,{b64}"}}]}],
            "temperature":0},timeout=90)
    r.raise_for_status(); return r.json()["choices"][0]["message"]["content"]

def _parse_json(text):
    m=re.search(r"\{.*\}",text,re.S); return json.loads(m.group(0))

def extract_prescription(file_bytes, filename, api_key=None):
    """Two-pass grounded extraction: (1) verbatim transcription, (2) structure
    ONLY from that transcription. Medicines not grounded in the transcription
    are dropped. Never pretend fallback was AI."""
    if not api_key or requests is None or not filename.lower().endswith((".png",".jpg",".jpeg",".webp")):
        out=json.loads(json.dumps(SAMPLE_EXTRACTION))
        out["note"]="Demo/sample extraction used (no Groq key or unsupported file). Caregiver must verify every field."
        return out
    mime="image/png" if filename.lower().endswith(".png") else "image/jpeg"
    b64=base64.b64encode(file_bytes).decode()
    try:
        # PASS 1: verbatim transcription only — no interpretation
        t_prompt=("Transcribe this prescription image VERBATIM, line by line, exactly as written. "
          "Copy every handwritten and printed word you can actually read, including Urdu script. "
          "For any word you cannot read clearly write [unclear]. "
          "Do NOT guess medicine names. Do NOT add anything not visible. "
          "Return ONLY JSON: {\"lines\":[str],\"patient_name_as_written\":str}")
        t=_parse_json(_vision_call(t_prompt,mime,b64,api_key))
        lines=[str(x) for x in t.get("lines",[])]
        transcript="\n".join(lines)
        # PASS 2: structure strictly from transcription
        s_prompt=("You are structuring a prescription from this VERBATIM transcription:\n---\n"+transcript+"\n---\n"
          "STRICT RULES: Use ONLY medicines whose names appear in the transcription above. "
          "NEVER add a medicine that is not in the transcription. If a name is [unclear], skip it or set needs_review true with low confidence. "
          "Pakistani abbreviations: AC=before meals, DC/PC=after meals, HS=at bedtime, OD=once daily, BD/BID=twice daily, "
          "TD/TID=three times daily, QD/QID=four times daily, SOS=only when needed (no reminder_times, needs_review true), STAT=immediately once. "
          "Patterns like 1+1, 1+0+1, 4+4+4, 2+2+2 mean doses morning+noon+night. "
          "Reminder times: OD 08:00; BD 08:00,20:00; TD 08:00,14:00,20:00; QD 06:00,12:00,18:00,22:00; HS 22:00. "
          "Confidence: handwriting is never above 0.85. Below 0.9 set needs_review true. "
          "Return ONLY JSON: {\"patient_name\":str,\"medicines\":[{\"name\":str,\"strength\":str,\"dosage\":str,"
          "\"frequency\":str,\"timing\":str,\"instructions\":str,\"confidence\":0-1,\"needs_review\":bool,"
          "\"reminder_times\":\"HH:MM, HH:MM\",\"evidence\":\"exact transcription line\"}]}")
        data=_parse_json(_vision_call(s_prompt,mime,b64,api_key))
        # GROUNDING CHECK: drop medicines whose name is not in transcription
        low=transcript.lower(); kept=[]; dropped=[]
        for med in data.get("medicines",[]):
            name=str(med.get("name","")).strip()
            token=name.split()[0].lower() if name else ""
            if token and token in low:
                try: conf=float(med.get("confidence",0.5))
                except (TypeError,ValueError): conf=0.5
                med["confidence"]=min(conf,0.85)
                if med["confidence"]<0.9: med["needs_review"]=True
                kept.append(med)
            else:
                dropped.append(name)
        data["medicines"]=kept; data["source"]="groq_ai"
        data["transcription"]=lines
        note="AI extraction (two-pass, grounded in verbatim transcription) — caregiver verification required before saving."
        if dropped: note+=f" {len(dropped)} ungrounded medicine(s) removed: {', '.join(dropped)}."
        data["note"]=note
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
