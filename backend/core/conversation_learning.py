from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np

from core.conversation_knowledge_router import ConversationKnowledgeRouter


@dataclass
class ConversationTurn:
    id: str
    role: str
    content: str
    timestamp: float
    embedding: Optional[np.ndarray] = None
    entities: List[str] = field(default_factory=list)
    topics: List[str] = field(default_factory=list)
    sentiment: float = 0.0
    knowledge_extracted: List[str] = field(default_factory=list)


@dataclass
class ConversationSession:
    id: str
    user_id: str
    turns: List[ConversationTurn]
    start_time: float
    end_time: Optional[float] = None
    summary: str = ""
    knowledge_gained: int = 0
    topics_discussed: List[str] = field(default_factory=list)


@dataclass
class ExtractedKnowledge:
    id: str
    content: str
    source_turn_id: str
    session_id: str
    confidence: float
    embedding: Optional[np.ndarray] = None
    timestamp: float = 0.0
    consolidated: bool = False


class ConversationLearningEngine:
    def __init__(self, embed_fn: Any, memory: Any,
                 conversation_router: Optional[ConversationKnowledgeRouter] = None) -> None:
        self.embed_fn = embed_fn
        self.memory = memory
        # ── FASE 5.13: flag-protected routing. OFF → identical legacy
        # behaviour; ON → consolidation only via the validated chain.
        self._conversation_router = conversation_router or ConversationKnowledgeRouter()
        self._consolidation_evidence: Dict[str, Any] = {}
        self.sessions: Dict[str, ConversationSession] = {}
        self.current_session_id: Optional[str] = None
        self.knowledge_items: List[ExtractedKnowledge] = []
        self.conversation_history: List[Dict] = []
        self._max_history = 1000
        self._max_sessions = 100
        self._max_knowledge_items = 2000
        self._knowledge_threshold = 0.6

    # ── FASE 5.13: additive evidence hooks for the consolidation gate ────────
    def set_consolidation_evidence(self, **evidence: Any) -> None:
        """Provide the validated-chain evidence used by the router when ON."""
        self._consolidation_evidence = dict(evidence)

    def clear_consolidation_evidence(self) -> None:
        self._consolidation_evidence = {}

    def start_session(self, user_id: str = "default") -> str:
        session_id = str(uuid.uuid4())[:8]
        session = ConversationSession(
            id=session_id,
            user_id=user_id,
            turns=[],
            start_time=time.time(),
        )
        self.sessions[session_id] = session
        self.current_session_id = session_id

        if len(self.sessions) > self._max_sessions:
            oldest = min(self.sessions.keys(), key=lambda k: self.sessions[k].start_time)
            del self.sessions[oldest]

        return session_id

    def end_session(self, session_id: Optional[str] = None) -> Optional[ConversationSession]:
        sid = session_id or self.current_session_id
        if not sid or sid not in self.sessions:
            return None

        session = self.sessions[sid]
        session.end_time = time.time()
        session.summary = self._generate_session_summary(session)
        session.topics_discussed = self._extract_session_topics(session)

        if self.current_session_id == sid:
            self.current_session_id = None

        return session

    def add_turn(
        self,
        role: str,
        content: str,
        session_id: Optional[str] = None,
        entities: Optional[List[str]] = None,
        topics: Optional[List[str]] = None,
    ) -> ConversationTurn:
        sid = session_id or self.current_session_id
        if not sid:
            sid = self.start_session()

        turn = ConversationTurn(
            id=str(uuid.uuid4())[:8],
            role=role,
            content=content,
            timestamp=time.time(),
            embedding=self.embed_fn(content),
            entities=entities or [],
            topics=topics or [],
        )

        self.sessions[sid].turns.append(turn)

        self.conversation_history.append({
            "session_id": sid,
            "turn_id": turn.id,
            "role": role,
            "content": content[:500],
            "timestamp": turn.timestamp,
        })

        if len(self.conversation_history) > self._max_history:
            self.conversation_history = self.conversation_history[-self._max_history // 2:]

        if role == "assistant":
            knowledge = self._extract_knowledge_from_response(content, turn.id, sid)
            self.knowledge_items.extend(knowledge)
            self._trim_knowledge_items()
            self.sessions[sid].knowledge_gained += len(knowledge)

        return turn

    def _trim_knowledge_items(self) -> None:
        """Bound the knowledge items list. Without this the store grows
        without limit (one extracted item per factual sentence per turn)
        and dominates the persisted snapshot (state.json), making every
        save/load extremely slow."""
        if len(self.knowledge_items) <= self._max_knowledge_items:
            return
        seen = set()
        unique = []
        for k in reversed(self.knowledge_items):
            key = k.content[:200]
            if key in seen:
                continue
            seen.add(key)
            unique.append(k)
            if len(unique) >= self._max_knowledge_items:
                break
        self.knowledge_items = list(reversed(unique))

    def _extract_knowledge_from_response(
        self,
        content: str,
        turn_id: str,
        session_id: str,
    ) -> List[ExtractedKnowledge]:
        extracted = []

        sentences = [s.strip() for s in content.split('.') if len(s.strip()) > 30]

        for sentence in sentences[:5]:
            if self._is_factual_statement(sentence):
                embedding = self.embed_fn(sentence)
                confidence = self._estimate_knowledge_confidence(sentence)

                if confidence >= self._knowledge_threshold:
                    knowledge = ExtractedKnowledge(
                        id=str(uuid.uuid4())[:8],
                        content=sentence,
                        source_turn_id=turn_id,
                        session_id=session_id,
                        confidence=confidence,
                        embedding=embedding,
                        timestamp=time.time(),
                    )
                    extracted.append(knowledge)

        return extracted

    def _is_factual_statement(self, text: str) -> bool:
        indicators = [
            "is", "are", "was", "were", "has", "have", "had",
            "can", "could", "will", "would", "should",
            "è", "sono", "era", "ha", "hanno", "può", "deve",
        ]
        text_lower = text.lower()
        return any(ind in text_lower for ind in indicators)

    def _estimate_knowledge_confidence(self, text: str) -> float:
        confidence = 0.5

        if any(w in text.lower() for w in ["research shows", "studies indicate", "according to"]):
            confidence += 0.2
        if any(w in text.lower() for w in ["might", "could", "possibly", "forse", "potrebbe"]):
            confidence -= 0.2
        if len(text) > 100:
            confidence += 0.1
        if text.count(',') >= 2:
            confidence += 0.1

        return max(0.1, min(0.9, confidence))

    def _generate_session_summary(self, session: ConversationSession) -> str:
        if not session.turns:
            return "Empty conversation"

        turn_count = len(session.turns)
        duration = (session.end_time or time.time()) - session.start_time

        topics = set()
        for turn in session.turns:
            topics.update(turn.topics)

        summary = f"Conversation with {turn_count} turns, {duration:.0f}s duration."
        if topics:
            summary += f" Topics: {', '.join(list(topics)[:5])}."

        return summary

    def _extract_session_topics(self, session: ConversationSession) -> List[str]:
        topics = {}
        for turn in session.turns:
            for topic in turn.topics:
                topics[topic] = topics.get(topic, 0) + 1

        return sorted(topics.keys(), key=lambda t: topics[t], reverse=True)[:10]

    def get_session_context(
        self,
        session_id: Optional[str] = None,
        max_turns: int = 10,
    ) -> List[Dict[str, str]]:
        sid = session_id or self.current_session_id
        if not sid or sid not in self.sessions:
            return []

        session = self.sessions[sid]
        turns = session.turns[-max_turns:]

        return [
            {"role": turn.role, "content": turn.content}
            for turn in turns
        ]

    def get_all_sessions(self, user_id: Optional[str] = None) -> List[Dict]:
        sessions = list(self.sessions.values())

        if user_id:
            sessions = [s for s in sessions if s.user_id == user_id]

        return [
            {
                "id": s.id,
                "user_id": s.user_id,
                "turn_count": len(s.turns),
                "start_time": s.start_time,
                "end_time": s.end_time,
                "summary": s.summary,
                "knowledge_gained": s.knowledge_gained,
                "topics": s.topics_discussed,
            }
            for s in sorted(sessions, key=lambda s: s.start_time, reverse=True)
        ]

    def get_knowledge_from_conversations(
        self,
        min_confidence: float = 0.5,
        limit: int = 50,
    ) -> List[Dict]:
        knowledge = [
            k for k in self.knowledge_items
            if k.confidence >= min_confidence
        ]

        knowledge.sort(key=lambda k: k.timestamp, reverse=True)

        return [
            {
                "id": k.id,
                "content": k.content,
                "confidence": k.confidence,
                "session_id": k.session_id,
                "timestamp": k.timestamp,
                "consolidated": k.consolidated,
            }
            for k in knowledge[:limit]
        ]

    def search_conversations(
        self,
        query: str,
        max_results: int = 10,
    ) -> List[Dict]:
        query_embedding = self.embed_fn(query)
        results = []

        for session in self.sessions.values():
            for turn in session.turns:
                if turn.embedding is not None:
                    similarity = float(np.dot(query_embedding, turn.embedding) / (
                        np.linalg.norm(query_embedding) * np.linalg.norm(turn.embedding) + 1e-8
                    ))

                    if similarity > 0.3:
                        results.append({
                            "session_id": session.id,
                            "turn_id": turn.id,
                            "role": turn.role,
                            "content": turn.content[:200],
                            "timestamp": turn.timestamp,
                            "similarity": round(similarity, 3),
                        })

        results.sort(key=lambda r: r["similarity"], reverse=True)
        return results[:max_results]

    def consolidate_knowledge(self) -> int:
        consolidated = 0

        for knowledge in self.knowledge_items:
            if knowledge.consolidated:
                continue

            if knowledge.embedding is not None and hasattr(self.memory, 'consolidated'):
                from core.evolutionary_memory import KnowledgeItem

                item = KnowledgeItem(
                    id=f"conv_{knowledge.id}",
                    content=knowledge.content,
                    embedding=knowledge.embedding,
                    confidence=knowledge.confidence,
                    creation_time=knowledge.timestamp,
                    last_access=time.time(),
                    access_count=1,
                    source=f"conversation:{knowledge.session_id}",
                    verified=knowledge.confidence > 0.7,
                )
                # ── FASE 5.13: flag-protected routing. OFF → identical legacy
                # (router reproduces the direct consolidated write); ON →
                # consolidated only when the validated chain is complete,
                # otherwise blocked. Legacy write logic lives in the router so
                # this file never performs a bypass write itself.
                decision = self._conversation_router.store_item(
                    memory=self.memory,
                    item=item,
                    **self._consolidation_evidence,
                )
                if decision["target"] == "consolidated":
                    knowledge.consolidated = True
                    consolidated += 1

        return consolidated

    def get_stats(self) -> Dict:
        total_turns = sum(len(s.turns) for s in self.sessions.values())
        total_knowledge = len(self.knowledge_items)
        consolidated = sum(1 for k in self.knowledge_items if k.consolidated)

        return {
            "total_sessions": len(self.sessions),
            "total_turns": total_turns,
            "total_knowledge_extracted": total_knowledge,
            "knowledge_consolidated": consolidated,
            "current_session": self.current_session_id,
            "avg_turns_per_session": total_turns / max(len(self.sessions), 1),
            "avg_knowledge_per_session": total_knowledge / max(len(self.sessions), 1),
        }

    def get_state(self) -> Dict:
        return {
            "sessions_count": len(self.sessions),
            "current_session": self.current_session_id,
            "knowledge_items": len(self.knowledge_items),
            "history_size": len(self.conversation_history),
            "stats": self.get_stats(),
        }

    def persist(self) -> Dict:
        return {
            "sessions": {
                sid: {
                    "id": s.id,
                    "user_id": s.user_id,
                    "turns": [
                        {
                            "id": t.id,
                            "role": t.role,
                            "content": t.content,
                            "timestamp": t.timestamp,
                            "entities": t.entities,
                            "topics": t.topics,
                            "sentiment": t.sentiment,
                            "knowledge_extracted": t.knowledge_extracted,
                        }
                        for t in s.turns
                    ],
                    "start_time": s.start_time,
                    "end_time": s.end_time,
                    "summary": s.summary,
                    "knowledge_gained": s.knowledge_gained,
                    "topics_discussed": s.topics_discussed,
                }
                for sid, s in self.sessions.items()
            },
            "knowledge_items": [
                {
                    "id": k.id,
                    "content": k.content,
                    "source_turn_id": k.source_turn_id,
                    "session_id": k.session_id,
                    "confidence": k.confidence,
                    "timestamp": k.timestamp,
                    "consolidated": k.consolidated,
                }
                for k in self.knowledge_items
            ],
            "current_session_id": self.current_session_id,
        }

    def restore(self, data: Dict) -> None:
        if not data:
            return

        for sid, s_data in data.get("sessions", {}).items():
            turns = [
                ConversationTurn(
                    id=t["id"],
                    role=t["role"],
                    content=t["content"],
                    timestamp=t["timestamp"],
                    entities=t.get("entities", []),
                    topics=t.get("topics", []),
                    sentiment=t.get("sentiment", 0.0),
                    knowledge_extracted=t.get("knowledge_extracted", []),
                )
                for t in s_data.get("turns", [])
            ]

            session = ConversationSession(
                id=s_data["id"],
                user_id=s_data["user_id"],
                turns=turns,
                start_time=s_data["start_time"],
                end_time=s_data.get("end_time"),
                summary=s_data.get("summary", ""),
                knowledge_gained=s_data.get("knowledge_gained", 0),
                topics_discussed=s_data.get("topics_discussed", []),
            )
            self.sessions[sid] = session

        for k_data in data.get("knowledge_items", []):
            knowledge = ExtractedKnowledge(
                id=k_data["id"],
                content=k_data["content"],
                source_turn_id=k_data["source_turn_id"],
                session_id=k_data["session_id"],
                confidence=k_data["confidence"],
                timestamp=k_data.get("timestamp", 0.0),
                consolidated=k_data.get("consolidated", False),
            )
            self.knowledge_items.append(knowledge)

        self._trim_knowledge_items()
        self.current_session_id = data.get("current_session_id")
