from database import db
def summary(con): return db.adherence(con)
def refill_warnings(con):
    out=[]
    rows=con.execute("""SELECT p.name patient_name,m.name,m.quantity,COUNT(s.id) per_day FROM medicines m
      JOIN patients p ON p.id=m.patient_id JOIN schedules s ON s.medicine_id=m.id AND s.active=1
      WHERE m.quantity IS NOT NULL GROUP BY m.id""").fetchall()
    for r in rows:
        days=r["quantity"]//max(r["per_day"],1)
        if days<=5: out.append(f"Refill warning: {r['patient_name']} — {r['name']} approx {days} day(s) left.")
    return out
