import re

TAKEN_WORDS=["le li","le liya","kha li","kha liya","ho gaya","ho gayi","taken","done","confirm",
             "دوا لے لی","لے لی","کھا لی","کھائی","ہو گیا","ہو گئی","میں نے دوا لے لی"]
# Negation MUST be checked before taken keywords: "dawa nahi le li" contains
# "le li" but means NOT taken. Patient safety: never mark Taken on a negation.
NEGATION_PHRASES=[
    "nahi le li","nahin le li","nahi li","nahin li","nahi kha li","nahin kha li",
    "nahi khayi","nahin khayi","nahi liya","nahin liya","nahi hua","nahin hua",
    "dawa nahi","not taken","did not take","didn't take","havent taken","haven't taken",
    "نہیں لی","نہیں لے لی","نہیں کھا لی","نہیں کھائی","دوا نہیں","نہیں ہوا","نہیں ہوئی",
]
SKIP_WORDS=["skip","miss","reh gayi","چھوڑ دی","رہ گئی"]
SNOOZE_WORDS=["baad mein","baad me","thodi der","بعد میں","تھوڑی دیر"]

def _has_negation(low):
    if any(p in low for p in NEGATION_PHRASES):
        return True
    # Generic Roman-Urdu negation near a taking verb: "nahi ... le/kha/li"
    if re.search(r"\bnahi+n?\b[^.]{0,20}\b(le|li|liya|kha|khayi|hua|hui)\b", low):
        return True
    # Generic Urdu-script negation with a taken word present
    if "نہیں" in low and any(w in low for w in TAKEN_WORDS):
        return True
    return False

def interpret_confirmation(text):
    low=(text or "").lower()
    if any(w in low for w in SNOOZE_WORDS): return "Snoozed"
    if _has_negation(low): return "Skipped"
    if any(w in low for w in SKIP_WORDS): return "Skipped"
    if any(w in low for w in TAKEN_WORDS): return "Taken"
    return None
