ICONS={"morning":"🌅 صبح  |  Morning","afternoon":"☀️ دوپہر  |  Afternoon","evening":"🌇 شام  |  Evening","night":"🌙 رات  |  Night"}
def timing_label(reminder_time,instructions=""):
    try: h=int(str(reminder_time).split(":")[0])
    except Exception: h=8
    part="morning" if h<12 else "afternoon" if h<17 else "evening" if h<21 else "night"
    food=""
    low=(instructions or "").lower()
    if "after meal" in low or "khane ke baad" in low: food="🍽️ کھانے کے بعد  |  After food"
    elif "before meal" in low or "khane se pehle" in low: food="🍽️ کھانے سے پہلے  |  Before food"
    return ICONS[part]+((" · "+food) if food else "")
def urdu_instruction(med):
    return f"{med.get('dosage','')} {med.get('name','')} {med.get('strength','')} — {med.get('instructions') or med.get('timing','')}".strip()
