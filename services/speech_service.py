import asyncio, io, re

FEMALE_VOICE = "ur-PK-UzmaNeural"  # female Pakistani Urdu voice (Microsoft Edge TTS)
SPEECH_RATE = "-18%"   # slower than default: elderly listeners need clear, unhurried speech
SPEECH_VOLUME = "+10%"  # slightly louder for clarity

# Common Pakistani medicine names in Urdu script so the Urdu voice pronounces
# them correctly instead of guessing at Latin spelling.
MEDICINE_URDU = {
    "paracetamol": "پیراسیٹامول",
    "oxprelol": "اوکسپریلول", "betaloc": "بیٹالوک", "betalloc": "بیٹالوک",
    "dorzolamidum": "ڈورزولامائیڈم", "cimetidine": "سائمیٹیڈین", "klavucid": "کلاویوسڈ", "nims": "نمز",
    "panadol": "پیناڈول",
    "cetirizine": "سیٹریزین",
    "levocetirizine": "لیووسیٹریزین",
    "augmentin": "آگمنٹن",
    "flagyl": "فلیجل",
    "metronidazole": "میٹرو نیڈازول",
    "brufen": "بروفن",
    "ibuprofen": "آئیبوپروفن",
    "disprin": "ڈسپرین",
    "aspirin": "اسپرین",
    "omeprazole": "اومیپرازول",
    "esomeprazole": "ایسومپرازول",
    "pantoprazole": "پینٹوپرازول",
    "metformin": "میٹفارمن",
    "glimepiride": "گلیمیپرائیڈ",
    "amlodipine": "ایملوڈیپین",
    "losartan": "لوسارٹن",
    "valsartan": "والسارٹن",
    "atenolol": "ایٹینولول",
    "metoprolol": "میٹوپرولول",
    "atorvastatin": "ایٹورواسٹیٹن",
    "rosuvastatin": "روسوواسٹیٹن",
    "salbutamol": "سالبیوٹامول",
    "montelukast": "مونٹیلوکاسٹ",
    "domperidone": "ڈومپیریڈون",
    "motilium": "موٹی لیم",
    "ors": "او آر ایس",
    "amoxicillin": "اموکسیسلن",
    "azithromycin": "ایزیتھرومائسن",
    "ciprofloxacin": "سپروفلوکساسن",
    "levofloxacin": "لیووفلوکساسن",
    "cefixime": "سیفیکسیم",
    "diclofenac": "ڈائکلوفینک",
    "naproxen": "نیپروکسن",
    "tramadol": "ٹراماڈول",
    "gabapentin": "گاباپینٹن",
    "pregabalin": "پریگابالن",
    "furosemide": "فیوروسیمائیڈ",
    "spironolactone": "اسپائرونولیکٹون",
    "warfarin": "وارفرن",
    "clopidogrel": "کلوپیڈوگریل",
    "insulin": "انسولین",
    "thyroxine": "تھائروکسن",
    "levothyroxine": "لیووتھائروکسن",
    "vitamin d": "وٹامن ڈی",
    "vitamin c": "وٹامن سی",
    "calcium": "کیلشیم",
    "iron": "آئرن",
    "folic acid": "فولک ایسڈ",
    "deltacortril": "ڈیلٹاکورٹرل",
    "prednisolone": "پریڈنیسولون",
    "dexamethasone": "ڈیکسامیتھاسون",
    "loratadine": "لوراٹاڈین",
    "fexofenadine": "فیکسوفیناڈین",
    "ranitidine": "رینیٹیڈین",
    "famotidine": "فیموٹیڈین",
    "lactulose": "لیکٹولوز",
    "duphalac": "ڈوفالاک",
    "gravinate": "گریوینیٹ",
    "ondansetron": "اونڈانسیٹرون",
    "buscopan": "بسکوپان",
    "hyoscine": "ہائیوسین",
    "drotaverine": "ڈروٹاویرین",
    "no-spa": "نو سپا",
    "arinac": "ارینک",
    "actifed": "ایکٹی فیڈ",
    "hydryllin": "ہائیڈرلن",
    "ventolin": "وینٹولن",
    "seretide": "سیرے ٹائیڈ",
    "symbicort": "سمبی کورٹ",
    "calpol": "کالپول", "ponstan": "پونسٹان", "ascard": "اسکارڈ", "voltral": "وولٹرل",
    "amoxil": "اموکسل", "cefspan": "سیف اسپین", "azomax": "ایزومیکس", "septran": "سیپٹران",
    "norvasc": "نورواسک", "lasix": "لیسکس", "tenormin": "ٹینورمن", "glucophage": "گلوکوفیج",
    "getryl": "گیٹرل", "risek": "رائزک", "nexium": "نیکسیم", "gaviscon": "گیویسکون",
    "rigix": "رجکس", "telfast": "ٹیلفاسٹ", "singulair": "سنگولئیر", "neurobion": "نیوروبیان",
    "surbex-z": "سربیکس زیڈ", "caltrate": "کالٹریٹ", "bisoprolol": "بائیسوپرولول",
    "enalapril": "اینالاپرل", "sitagliptin": "سیٹاگلپٹن", "empagliflozin": "ایمپاگلیفلوزن",
}

_ONES = ["صفر", "ایک", "دو", "تین", "چار", "پانچ", "چھ", "سات", "آٹھ", "نو", "دس",
         "گیارہ", "بارہ", "تیرہ", "چودہ", "پندرہ", "سولہ", "سترہ", "اٹھارہ", "انیس"]
_TENS = {20: "بیس", 30: "تیس", 40: "چالیس", 50: "پچاس", 60: "ساٹھ", 70: "ستر", 80: "اسی", 90: "نوے"}
# Urdu compound numbers 21-99 are irregular; cover the common strength values.
_COMPOUND = {
    21: "اکیس", 22: "بائیس", 23: "تیئیس", 24: "چوبیس", 25: "پچیس", 26: "چھبیس", 27: "ستائیس", 28: "اٹھائیس", 29: "انتیس",
    31: "اکتیس", 32: "بتیس", 33: "تینتیس", 34: "چونتیس", 35: "پینتیس", 36: "چھتیس", 37: "سینتیس", 38: "اڑتیس", 39: "انتالیس",
    41: "اکتالیس", 42: "بیالیس", 43: "تینتالیس", 44: "چوالیس", 45: "پینتالیس", 46: "چھیالیس", 47: "سینتالیس", 48: "اڑتالیس", 49: "انچاس",
    51: "اکیاون", 52: "باون", 53: "ترپن", 54: "چون", 55: "پچپن", 56: "چھپن", 57: "ستاون", 58: "اٹھاون", 59: "انسٹھ",
    61: "اکسٹھ", 62: "باسٹھ", 63: "ترسٹھ", 64: "چونسٹھ", 65: "پینسٹھ", 66: "چھیاسٹھ", 67: "سڑسٹھ", 68: "اڑسٹھ", 69: "انہتر",
    71: "اکہتر", 72: "بہتر", 73: "تہتر", 74: "چوہتر", 75: "پچھتر", 76: "چھہتر", 77: "ستتر", 78: "اٹھہتر", 79: "اناسی",
    81: "اکاسی", 82: "بیاسی", 83: "تراسی", 84: "چوراسی", 85: "پچاسی", 86: "چھیاسی", 87: "ستاسی", 88: "اٹھاسی", 89: "نواسی",
    91: "اکانوے", 92: "بانوے", 93: "ترانوے", 94: "چورانوے", 95: "پچانوے", 96: "چھیانوے", 97: "ستانوے", 98: "اٹھانوے", 99: "ننانوے",
}


def urdu_number_words(n):
    """Integer -> Urdu words (0-9999). Returns '' for anything else."""
    try:
        n = int(n)
    except (TypeError, ValueError):
        return ""
    if n < 0 or n > 9999:
        return ""
    if n < 20:
        return _ONES[n]
    if n < 100:
        if n in _TENS:
            return _TENS[n]
        return _COMPOUND.get(n, "")
    if n < 1000:
        hundreds, rest = divmod(n, 100)
        head = "سو" if hundreds == 1 else f"{_ONES[hundreds]} سو"
        return head + (f" {urdu_number_words(rest)}" if rest else "")
    thousands, rest = divmod(n, 1000)
    head = "ایک ہزار" if thousands == 1 else f"{_ONES[thousands]} ہزار"
    return head + (f" {urdu_number_words(rest)}" if rest else "")


def medicine_name_urdu(name):
    """Transliterate known medicine names to Urdu script for clear TTS.
    Unknown names are kept as-is (caller separates them with pauses)."""
    text = str(name or "").strip()
    if not text:
        return ""
    lowered = text.lower()
    for latin in sorted(MEDICINE_URDU, key=len, reverse=True):
        pattern = r"(?<![A-Za-z])" + re.escape(latin) + r"(?![A-Za-z])"
        lowered = re.sub(pattern, MEDICINE_URDU[latin], lowered)
    # If anything was transliterated, use the Urdu form; otherwise original.
    return lowered if lowered != text.lower() else text


_UNIT_URDU = {
    "mg": "ملی گرام", "mcg": "مائیکرو گرام", "g": "گرام", "gm": "گرام",
    "ml": "ملی لیٹر", "iu": "یونٹ", "units": "یونٹ", "unit": "یونٹ",
}


def strength_urdu(strength):
    """'500 mg' -> 'پانچ سو ملی گرام'; '2.5 mg' -> 'دو اعشاریہ پانچ ملی گرام'."""
    text = str(strength or "").strip()
    if not text:
        return ""
    m = re.match(r"^(\d+(?:\.\d+)?)\s*([A-Za-z]+)?$", text)
    if not m:
        return medicine_name_urdu(text)
    number, unit = m.group(1), (m.group(2) or "").lower()
    if "." in number:
        whole, frac = number.split(".")
        spoken = urdu_number_words(int(whole)) + " اعشاریہ " + " ".join(
            _ONES[int(d)] for d in frac)
    else:
        spoken = urdu_number_words(int(number))
    if not spoken:
        spoken = number
    return (spoken + " " + _UNIT_URDU.get(unit, unit)).strip()


def dosage_urdu(dosage):
    """'1 tablet' -> 'ایک گولی'; '2 tablets' -> 'دو گولیاں'; 'half tablet' -> 'آدھی گولی'."""
    text = str(dosage or "").strip()
    if not text:
        return "ایک گولی"
    low = text.lower()
    if "half" in low or "1/2" in low or "آدھی" in text:
        return "آدھی گولی"
    m = re.search(r"(\d+(?:\.\d+)?)", low)
    qty = float(m.group(1)) if m else 1
    qty_words = urdu_number_words(int(qty)) if qty == int(qty) else str(qty)
    if "capsule" in low:
        unit = "کیپسول"
    elif "spoon" in low or "tsp" in low:
        unit = "چمچ"
    elif "drop" in low:
        unit = "قطرے"
    elif "puff" in low:
        unit = "کش"
    elif "ml" in low:
        return f"{qty_words} ملی لیٹر"
    else:
        unit = "گولی" if qty == 1 else "گولیاں"
    return f"{qty_words} {unit}".strip()


def _instruction_sentence(instructions):
    """Clear food/sleep instruction sentence, or '' if none recognised."""
    text = str(instructions or "")
    low = text.lower()
    if "کھانے کے بعد" in text or "after meal" in low or "after food" in low or "khane ke baad" in low:
        return "یہ دوا کھانے کے بعد لیں۔"
    if "کھانے سے پہلے" in text or "before meal" in low or "before food" in low or "khane se pehle" in low:
        return "یہ دوا کھانے سے پہلے لیں۔"
    if "سونے سے پہلے" in text or "before sleep" in low or "at bedtime" in low or "sone se pehle" in low:
        return "یہ دوا سونے سے پہلے لیں۔"
    if "خالی پیٹ" in text or "empty stomach" in low or "khali pait" in low:
        return "یہ دوا خالی پیٹ لیں۔"
    if re.search(r"[؀-ۿ]", text):
        clean = text.strip().rstrip("۔.")
        return clean + "۔" if clean else ""
    return ""


def _edge_communicate(text):
    import edge_tts
    return edge_tts.Communicate(text, FEMALE_VOICE, rate=SPEECH_RATE, volume=SPEECH_VOLUME)


def _edge_tts(text):
    async def run():
        buf = io.BytesIO()
        async for chunk in _edge_communicate(text).stream():
            if chunk["type"] == "audio":
                buf.write(chunk["data"])
        return buf.getvalue()
    return asyncio.run(run())


def urdu_tts(text):
    """Female Urdu voice first (edge-tts ur-PK-UzmaNeural, slowed for clarity).
    Fallback: gTTS Urdu (gender not selectable there — stated honestly).
    Returns (audio_bytes_or_None, note_urdu_first). Text card must always stay visible."""
    try:
        audio = _edge_tts(text)
        if audio:
            return audio, "🔊 خواتین کی اردو آواز  |  Uzma — Female Urdu voice (ur-PK-UzmaNeural)."
        raise RuntimeError("empty audio")
    except Exception:
        try:
            from gtts import gTTS
            buf = io.BytesIO()
            gTTS(text=text, lang="ur", slow=True).write_to_fp(buf)
            return buf.getvalue(), ("🔊 اردو آواز تیار ہے  |  gTTS — نوٹ: اس میں آواز کا انتخاب نہیں ہوتا۔ "
                                     "Urdu voice via gTTS fallback; female voice service unavailable right now.")
        except Exception:
            return None, "⚠️ آواز نہیں بن سکی۔ براہ کرم اسکرین پر لکھا پیغام پڑھیں۔\n\nVoice could not be generated; read the text card."


def spoken_time_urdu(reminder_time):
    try:
        h, m = [int(x) for x in str(reminder_time).split(":")[:2]]
    except Exception:
        return ""
    part = "صبح" if h < 12 else "دوپہر" if h < 17 else "شام" if h < 21 else "رات"
    h12 = h % 12 or 12
    spoken = f"{part} {urdu_number_words(h12)} بجے"
    if m:
        spoken += f" {urdu_number_words(m)} منٹ"
    return spoken


def reminder_text(patient, medicine, strength, dosage, reminder_time="", instructions=""):
    """Short, paused Urdu sentences optimised for clear TTS for elderly listeners.
    Medicine names/strength/dose are spoken in Urdu words, not Latin/digits."""
    sentences = ["السلام علیکم۔", "آپ کی دوا کا وقت ہو گیا ہے۔"]
    when = spoken_time_urdu(reminder_time)
    if when:
        sentences.append(f"وقت ہے۔ {when}۔")
    med = medicine_name_urdu(medicine)
    if med:
        sentences.append(f"دوا کا نام ہے۔ {med}۔")
    spoken_strength = strength_urdu(strength)
    if spoken_strength:
        sentences.append(f"طاقت ہے۔ {spoken_strength}۔")
    sentences.append(f"براہ کرم۔ {dosage_urdu(dosage)} لے لیں۔")
    instruction = _instruction_sentence(instructions)
    if instruction:
        sentences.append(instruction)
    sentences.append("دوا لینے کے بعد۔ براہ کرم بتائیں۔ میں نے دوا لے لی۔")
    return " ".join(sentences)
