from __future__ import annotations

import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class InteractionRecord:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: float = field(default_factory=time.time)
    input: str = ""
    intent: str = ""
    context: Dict[str, Any] = field(default_factory=dict)
    reasoning_used: List[str] = field(default_factory=list)
    result: str = ""
    feedback: Optional[float] = None
    confidence: float = 0.0


@dataclass
class UserInterest:
    topic: str = ""
    weight: float = 0.5
    first_seen: float = field(default_factory=time.time)
    last_seen: float = field(default_factory=time.time)
    interaction_count: int = 1
    category: str = "general"


@dataclass
class UserGoal:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    description: str = ""
    priority: float = 0.5
    progress: float = 0.0
    created: float = field(default_factory=time.time)
    updated: float = field(default_factory=time.time)
    completed: bool = False
    context: Dict[str, Any] = field(default_factory=dict)


@dataclass
class FeedbackRecord:
    timestamp: float = field(default_factory=time.time)
    interaction_id: str = ""
    rating: float = 0.0
    comment: str = ""
    aspect: str = "general"


@dataclass
class UserState:
    user_id: str = "default"
    preferences: Dict[str, Any] = field(default_factory=lambda: {
        "verbosity": "normal",
        "explanation_depth": "medium",
        "response_style": "balanced",
        "language": "it",
    })
    communication_style: str = "balanced"
    interests: Dict[str, UserInterest] = field(default_factory=dict)
    active_projects: List[Dict[str, Any]] = field(default_factory=list)
    interaction_history: deque = field(default_factory=lambda: deque(maxlen=200))
    recent_feedback: deque = field(default_factory=lambda: deque(maxlen=50))
    user_goals: Dict[str, UserGoal] = field(default_factory=dict)
    knowledge_level: float = 0.5
    expertise_domains: Dict[str, float] = field(default_factory=dict)
    last_active: float = field(default_factory=time.time)
    total_interactions: int = 0
    session_start: float = field(default_factory=time.time)
    preferred_times: List[float] = field(default_factory=list)
    topics_explored: List[str] = field(default_factory=list)
    average_rating: float = 0.0
    rating_count: int = 0

    def get_state(self) -> Dict[str, Any]:
        return {
            "user_id": self.user_id,
            "preferences": self.preferences,
            "communication_style": self.communication_style,
            "interests": sorted(
                [{"topic": t.topic, "weight": round(t.weight, 2), "category": t.category}
                 for t in self.interests.values()],
                key=lambda x: x["weight"], reverse=True,
            )[:10],
            "active_projects": self.active_projects[-5:],
            "active_goals": len([g for g in self.user_goals.values() if not g.completed]),
            "knowledge_level": round(self.knowledge_level, 3),
            "expertise_domains": dict(sorted(self.expertise_domains.items(), key=lambda x: x[1], reverse=True)[:5]),
            "last_active": self.last_active,
            "total_interactions": self.total_interactions,
            "session_duration": time.time() - self.session_start,
            "average_rating": round(self.average_rating, 3),
            "rating_count": self.rating_count,
        }

    def record_interaction(self, record: InteractionRecord) -> None:
        self.interaction_history.append(record)
        self.total_interactions += 1
        self.last_active = time.time()
        self.preferred_times.append(time.time() % 86400)

    def update_preferences(self, updates: Dict[str, Any]) -> None:
        self.preferences.update(updates)
        style_map = {
            "technical": "technical",
            "simple": "simple",
            "detailed": "detailed",
            "concise": "concise",
        }
        if "response_style" in updates:
            self.communication_style = style_map.get(
                updates["response_style"], "balanced"
            )

    def track_interest(self, topic: str, category: str = "general") -> None:
        topic_lower = topic.lower().strip()
        now = time.time()
        if topic_lower in self.interests:
            interest = self.interests[topic_lower]
            interest.weight = min(1.0, interest.weight + 0.05)
            interest.last_seen = now
            interest.interaction_count += 1
        else:
            self.interests[topic_lower] = UserInterest(
                topic=topic, weight=0.3, category=category,
                first_seen=now, last_seen=now,
            )
        decay = 0.99
        for t in list(self.interests.keys()):
            if t != topic_lower:
                i = self.interests[t]
                i.weight *= decay
                if i.weight < 0.05:
                    del self.interests[t]

    def add_interest(self, topic: str, category: str = "general") -> None:
        """Register (or reinforce) a user interest."""
        self.track_interest(topic, category=category)

    def add_project(self, project: Dict[str, Any]) -> None:
        """Register an active project."""
        self.active_projects.append({**project, "added_at": time.time()})

    def record_feedback(self, interaction_id: str, rating: float, comment: str = "", aspect: str = "general") -> None:
        self.recent_feedback.append(FeedbackRecord(
            interaction_id=interaction_id, rating=rating,
            comment=comment, aspect=aspect,
        ))
        total = self.average_rating * self.rating_count + rating
        self.rating_count += 1
        self.average_rating = total / self.rating_count

    def set_goal(self, description: str, priority: float = 0.5, context: Optional[Dict[str, Any]] = None) -> str:
        gid = uuid.uuid4().hex[:8]
        self.user_goals[gid] = UserGoal(
            id=gid, description=description, priority=priority,
            context=context or {},
        )
        return gid

    def update_goal_progress(self, goal_id: str, delta: float) -> None:
        g = self.user_goals.get(goal_id)
        if g and not g.completed:
            g.progress = min(1.0, g.progress + delta)
            g.updated = time.time()
            if g.progress >= 1.0:
                g.completed = True

    def add_topic_explored(self, topic: str) -> None:
        if topic not in self.topics_explored:
            self.topics_explored.append(topic)

    def adjust_knowledge(self, delta: float) -> None:
        self.knowledge_level = max(0.0, min(1.0, self.knowledge_level + delta))

    def update_expertise(self, domain: str, delta: float = 0.02) -> None:
        current = self.expertise_domains.get(domain, 0.0)
        self.expertise_domains[domain] = min(1.0, current + delta)
        decay = 0.998
        for d in self.expertise_domains:
            if d != domain:
                self.expertise_domains[d] *= decay
