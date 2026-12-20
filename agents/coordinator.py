class Coordinator:
    """Tracks real agent activity in session state for the Live Agent Activity panel."""
    def __init__(self,state):
        self.state=state; self.state.setdefault("agent_activity",[])
    def log(self,agent,status,detail=""):
        from datetime import datetime,timezone,timedelta
        _t=(datetime.now(timezone.utc)+timedelta(hours=5)).strftime("%I:%M:%S %p PKT")
        item={"agent":agent,"status":status,"detail":detail,"time":_t}
        if self.state["agent_activity"] and self.state["agent_activity"][-1]==item:
            return
        self.state["agent_activity"].append(item)
    def clear(self): self.state["agent_activity"]=[]
