import re

def normalize_transcript(text):
    low=(text or "").lower().strip()
    replacements={
        "دوہ":"دوا", "لیلی":"لے لی", "کھالی":"کھا لی", "نہیلی":"نہیں لی",
        "بات میں":"بعد میں", "بعدمیں":"بعد میں", "نہیں‌لی":"نہیں لی",
        "لےلی":"لے لی", "کھا لی ہے":"کھا لی", "لے لی ہے":"لے لی",
    }
    for a,b in replacements.items(): low=low.replace(a,b)
    low=re.sub(r"\s+"," ",low)
    return low

def interpret_confirmation(text):
    low=normalize_transcript(text)
    if not low: return None
    # Out of stock is not taken.
    if any(p in low for p in ("dawa khatam","medicine finished","دوا ختم","ختم ہو گئی","ختم ہوگیا")):
        return "Skipped"
    # Explicit correction: nahi, le li hai = actually taken.
    if re.search(r"\bnahi+n?\b\s*[,،]\s*(le li|kha li|li hai|kha liya|le liya)\b",low) or re.search(r"^\s*nahi+n?\s+(le li|kha li)\s+hai\b",low):
        return "Taken"
    if "نہیں" in low and re.search(r"نہیں\s*[,،]\s*(لے لی|کھا لی)",low):
        return "Taken"
    # Negation after taken verb / any negation with taking verb.
    if re.search(r"\b(le li|kha li|ho gaya|ho gayi|le liya|kha liya)\b[^.]{0,12}\bnahi+n?\b",low):
        return "Skipped"
    if any(p in low for p in ("nahi le li","nahin le li","nahi li","nahi kha li","nahi khayi","nahi liya","not taken","did not take","didn't take","haven't taken","havent taken","نہیں لی","نہیں لے لی","نہیں کھا لی","نہیں کھائی","دوا نہیں","نہیں ہوا","نہیں ہوئی")):
        return "Skipped"
    if re.search(r"\bnahi+n?\b[^.]{0,20}\b(le|li|liya|kha|khayi|hua|hui)\b",low):
        return "Skipped"
    if "نہیں" in low and any(w in low for w in ("لے لی","کھا لی","ہو گیا","ہو گئی")):
        return "Skipped"
    # Taken before snooze so "le li lekin baad mein" is Taken.
    if any(w in low for w in ("le li","le liya","kha li","kha liya","ho gaya","ho gayi","taken","done","confirm","دوا لے لی","دوا لی لی","لی لی","لے لی","کھا لی","کھائی","ہو گیا","ہو گئی")):
        # baad mein le lunga / will take later is snooze, handled below by future check
        if not re.search(r"(baad mein|بعد میں).{0,20}(le lunga|le lungi|لوں گا|لوں گی)",low):
            return "Taken"
    if any(w in low for w in ("baad mein","baad me","thodi der","بعد میں","تھوڑی دیر")):
        return "Snoozed"
    if any(w in low for w in ("skip","miss","reh gayi","چھوڑ دی","رہ گئی")):
        return "Skipped"
    return None
