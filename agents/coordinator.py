class Coordinator:
    """Tracks real agent activity in session state for the Live Agent Activity panel."""
    def __init__(self,state):
        self.state=state; self.state.setdefault("agent_activity",[])
    def log(self,agent,status,detail=""):
        item={"agent":agent,"status":status,"detail":detail}
        if self.state["agent_activity"] and self.state["agent_activity"][-1]==item:
            return
        self.state["agent_activity"].append(item)
    def clear(self): self.state["agent_activity"]=[]
