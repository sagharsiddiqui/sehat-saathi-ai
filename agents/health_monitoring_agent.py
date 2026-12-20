from database import db

def summary(con):
    return db.adherence(con)

def refill_warnings(con):
    """Urdu+English refill warnings when <=3 days of stock remain."""
    return [db.refill_message(item) for item in db.low_stock_medicines(con, days_threshold=3)]

def follow_up_warnings(con):
    out = []
    for item in db.follow_up_reminders(con, within_days=3):
        when = ("آج" if item["days_until"] == 0 else
                f"{abs(item['days_until'])} دن پہلے" if item["days_until"] < 0 else
                f"{item['days_until']} دن میں")
        label = "ڈاکٹر سے دوبارہ ملاقات" if item["kind"] == "follow_up" else "دوا کا کورس ختم"
        out.append(
            f"🩺 {label}: {item['patient_name']} — {item['medicine_name']} "
            f"({item['due_date']}, {when})۔ براہ کرم ڈاکٹر سے رابطہ کریں۔\n\n"
            f"Doctor follow-up/course end: {item['patient_name']} — {item['medicine_name']} "
            f"due {item['due_date']} ({item['days_until']} day(s) from today).")
    return out
