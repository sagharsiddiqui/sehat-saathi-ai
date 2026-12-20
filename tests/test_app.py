import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

def test_app_open_demo_simulate_taken(tmp_path, monkeypatch):
    monkeypatch.setenv("SEHAT_DB_PATH", str(tmp_path/"app.db"))
    from streamlit.testing.v1 import AppTest
    app_path=os.path.join(os.path.dirname(__file__),"..","app.py")
    at=AppTest.from_file(app_path, default_timeout=60).run()
    assert not at.exception, at.exception
    # open demo: no login/password gate, tabs visible immediately
    assert len(at.tabs)==7
    assert not [t for t in at.text_input if t.key=="login_password"]
    assert not [b for b in at.button if b.key in ("login_btn","logout_btn")]
    # demo-data warning banner (Urdu + English) is shown
    banner=" ".join(w.value for w in at.warning)
    assert "Demo version" in banner and "do not enter real patient data" in banner
    assert "اصل مریض کا ڈیٹا نہ ڈالیں" in banner
    [b for b in at.button if b.key=="demo_mode_btn"][0].click().run()
    assert not at.exception, at.exception
    # Make demo doses due regardless of test clock (future doses are locked).
    from database import db as _db
    _con=_db.init_db(str(tmp_path/"app.db"))
    _con.execute("UPDATE schedules SET reminder_time='00:01'"); _con.execute("UPDATE doses SET scheduled_at=date('now')||'T00:01:00'"); _con.commit(); _con.close()
    at.run()
    # simulate missed dose creates family alert
    [b for b in at.button if b.key=="simulate_dashboard"][0].click().run()
    assert not at.exception, at.exception
    from database import db
    con=db.init_db(str(tmp_path/"app.db"))
    alerts=db.list_alerts(con)
    assert any(a["level"]>=2 for a in alerts), "family alert not created"
    # mark a remaining dose taken updates adherence
    doses=[d for d in db.list_doses(con) if d["status"] in ("Unconfirmed","Snoozed")]
    assert doses
    key=f"taken_{doses[0]['id']}"
    [b for b in at.button if b.key==key][0].click().run()
    assert not at.exception, at.exception
    assert db.adherence(con)["taken"]>=1
