from __future__ import annotations
import math
from typing import Optional
from .agent_model import AgentModel


class SocialModel:

    def __init__(self):
        self.agents: dict[str, AgentModel] = {}

    def register_agent(self, identity: str) -> AgentModel:
        agent = AgentModel(identity=identity)
        self.agents[agent.agent_id] = agent
        return agent

    def infer_intention(self, agent_id: str, action: str, context: dict) -> str:
        agent = self.agents.get(agent_id)
        if not agent:
            return "unknown"
        for intent in agent.intentions:
            if intent in action.lower():
                return intent
        if context.get("urgency"):
            return "urgent_response"
        return "unknown"

    def estimate_reliability(self, agent_id: str) -> float:
        agent = self.agents.get(agent_id)
        if not agent:
            return 0.5
        if len(agent.behavior_history) < 3:
            return agent.reliability
        recent = agent.behavior_history[-10:]
        consistent = sum(1 for b in recent if b.get("consistent", False))
        return consistent / max(len(recent), 1)

    def model_other_beliefs(self, agent_id: str) -> dict:
        agent = self.agents.get(agent_id)
        if not agent:
            return {}
        return dict(agent.beliefs)

    def predict_behavior(self, agent_id: str, situation: str) -> str:
        agent = self.agents.get(agent_id)
        if not agent:
            return "unknown"
        if agent.behavior_history:
            for b in reversed(agent.behavior_history[-5:]):
                if b.get("situation") == situation:
                    return b.get("action", "unknown")
        if agent.goals:
            return f"pursue_{agent.goals[0]}"
        return "idle"

    def record_interaction(self, agent_id: str, situation: str, action: str, consistent: bool):
        agent = self.agents.get(agent_id)
        if not agent:
            return
        agent.behavior_history.append({
            "situation": situation,
            "action": action,
            "consistent": consistent,
        })
        agent.reliability = self.estimate_reliability(agent_id)

    def stats(self) -> dict:
        return {
            "total_agents": len(self.agents),
            "agents": {aid: {"identity": a.identity, "reliability": a.reliability}
                       for aid, a in self.agents.items()},
        }
