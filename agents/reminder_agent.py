from database import db
def due_doses(con): return [d for d in db.list_doses(con) if d["status"] in ("Unconfirmed","Snoozed")]
