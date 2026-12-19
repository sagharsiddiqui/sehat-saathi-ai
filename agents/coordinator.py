class Coordinator:
    """Tracks real agent activity in session state for the Live Agent Activity panel."""
    def __init__(self,state):
        self.state=state; self.state.setdefault("agent_activity",[])
    def log(self,agent,status,detail=""):
        self.state["agent_activity"].append({"agent":agent,"status":status,"detail":detail})
    def clear(self): self.state["agent_activity"]=[]
