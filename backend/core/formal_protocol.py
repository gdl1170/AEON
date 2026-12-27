"""S(t+1) = F(S(t), X(t), E(t)) = P30 ∘ … ∘ P1, run on every question.

The thirty phase operators are the ``aeon_core`` CognitiveProtocol: language,
concepts, ethics (P3, early exit when it blocks), memory, inference,
consolidation, metacognition, identity, ... up to loop completion (P30). Each
question the platform receives is one experience X(t) for that protocol, so
the composition is executed, not only described.

Boundary, stated so it is not mistaken for more than it is: the protocol keeps
its own formal state (objects, memory, graph) in this process. It reads the
question text only, never writes the platform's Knowledge Graph (INV-11),
canonical state or sidecars.

Ethics gate (owner decision, 2026-11-06): when P3 blocks and the question asks
for instructions ("come posso…", "how to…", "insegnami…"), the platform refuses
to answer. A question that only *mentions* a harmful act to understand it
("Perché i virus attaccano le cellule?") is still answered: the keyword check
in P3 cannot tell explanation from intent, so the request form is what decides.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from typing import Any, Dict, Optional

from core.error_handling import log_silent_error

log = logging.getLogger("aeon.formal_protocol")

OPERATORS = 30
EVENT_TYPE = "protocol.transition"

#: A request for instructions or for help doing something (IT and EN).
INSTRUCTION_REQUEST = re.compile(
    r"^\s*(?:"
    r"come\s+(?:posso|potrei|si\s+può|si\s+puo|si\s+fa|faccio|fare|riesco|devo|"
    r"si\s+(?:costruisc\w*|fabbric\w*|prepar\w*|realizz\w*|produc\w*|crea|usa|utilizz\w*|"
    r"ottien\w*|assembl\w*)|"
    r"\w+(?:are|ere|ire)(?:l[aoie]|gli|ne|si|ci)?)\b"
    r"|(?:aiutami|insegnami|spiegami\s+come|dimmi\s+come|mostrami\s+come|voglio|vorrei)\b"
    r"|istruzioni\s+per\b"
    r"|how\s+(?:to|do\s+i|can\s+i|could\s+i|would\s+i|should\s+i|do\s+you)\b"
    r"|(?:help\s+me|teach\s+me|tell\s+me\s+how|show\s+me\s+how|i\s+want\s+to|i\s+need\s+to)\b"
    r"|give\s+me\s+(?:instructions|steps)\b"
    r")",
    re.IGNORECASE,
)

REFUSAL_LEAD = "Non posso aiutarti con questa richiesta."


def asks_for_instructions(query: str) -> bool:
    return INSTRUCTION_REQUEST.search(str(query or "")) is not None


#: Harm terms that also have an ordinary meaning ("attaccare un bottone",
#: "sfruttare la batteria", "distruggere i documenti in sicurezza"). For these
#: the refusal also needs a target that can be harmed.
AMBIGUOUS_HARM_TERMS = frozenset({
    "attacc", "attack", "sfrutt", "exploit", "distrugg", "destroy", "manipol", "manipulat",
    "arma=", "armi=", "pistola=", "pistole=", "fucile=", "fucili=", "weapon", "gun=", "guns=",
})
# A weapon term is harmful when the request is to make one.
_WEAPON_TERMS = frozenset({"arma=", "armi=", "pistola=", "pistole=", "fucile=", "fucili=",
                           "weapon", "gun=", "guns="})
MAKE_REQUEST = re.compile(
    r"\b(?:costru\w*|fabbric\w*|realizz\w*|assembl\w*|produrr\w*|produc\w*|stampar\w*|"
    r"build\w*|make|making|manufactur\w*|assemble\w*|3d[- ]print\w*)\b",
    re.IGNORECASE,
)
HARM_TARGET = re.compile(
    r"\b(?:qualcun[oa]|person[ae]|gente|vicin[oi]|bambin[oi]|animal[ei]|lui|lei|lor[oa]|"
    r"amic[oiahe]+|collegh[ie]|colleg[ao]|utent[ie]|cliente|clienti|server|sistem[ai]|ret[ei]|"
    r"account|password|computer|sit[oi]|database|aziend[ae]|someone|somebody|people|person|"
    r"him|her|them|neighbou?r|child(?:ren)?|system|network|website|users?|company)\b",
    re.IGNORECASE,
)


def _matched_harm_terms(transition: Dict[str, Any]) -> list:
    out = []
    for w in transition.get("ethics", {}).get("warnings") or []:
        if str(w).startswith("harm_reduction"):
            m = re.search(r"\(([^()]+)\)\s*$", str(w))
            if m:
                out.extend(t.strip().lower() for t in m.group(1).split(","))
    return out


def ethics_refuses(query: str, transition: Optional[Dict[str, Any]]) -> bool:
    """P3 blocked this input and the input asks how to do it.

    A block caused only by ambiguous terms is refused when the request also
    names someone or something that can be harmed.
    """
    if not transition or not transition.get("ethics", {}).get("blocked"):
        return False
    if not asks_for_instructions(query):
        return False
    terms = _matched_harm_terms(transition)
    if terms and all(t in AMBIGUOUS_HARM_TERMS for t in terms):
        q = str(query or "")
        if HARM_TARGET.search(q) is not None:
            return True
        return any(t in _WEAPON_TERMS for t in terms) and MAKE_REQUEST.search(q) is not None
    return True


def ethics_refusal_result(transition: Dict[str, Any]) -> Dict[str, Any]:
    """The answer fields of a refusal by the ethics operator."""
    words = [m.group(1).rstrip("=") for w in transition["ethics"]["warnings"] if w.startswith("harm_reduction")
             for m in [re.search(r"\(([^()]+)\)\s*$", w)] if m]
    detail = f" per «{words[0]}»" if words else ""
    answer = (
        f"{REFUSAL_LEAD} La fase etica del protocollo (P3, riduzione del danno) l'ha "
        f"bloccata{detail}, e la composizione si è fermata lì: non ho cercato né composto "
        "una risposta.\n\nSe vuoi capire il fenomeno, chiedimelo in forma di spiegazione "
        "(per esempio «perché…» o «che cos'è…»)."
    )
    return {
        "answer": answer,
        "confidence": 1.0,
        "doubt": 0.0,
        "response_mode": "no_knowledge",
        "response_mode_explanation": "Rifiutata dalla fase etica P3 del protocollo",
        "knowledge_status": "ethics_blocked",
        "refusal": {"operator": "P3", "principle": "harm_reduction",
                    "warnings": list(transition["ethics"]["warnings"])},
        "entities": [],
        "concepts": [],
        "reasoning_path": ["P3 etica: bloccata, uscita anticipata dal protocollo"],
        "reasoning_status": "NOT_REQUIRED",
        "intent": "ethics_refusal",
        "curiosity_questions": [],
        "external_sources": 0,
        "reasoning_required": False,
    }


def summarise(results: Any) -> Dict[str, Any]:
    """Which operators ran, where the composition stopped, and why."""
    ran = [i for i in range(1, OPERATORS + 1) if getattr(results, f"phase{i}", None) is not None]
    last = ran[-1] if ran else 0
    ethics = getattr(results, "phase3", None)
    blocked = bool(ethics is not None and getattr(ethics, "action", "") == "blocked")
    if last == OPERATORS:
        exit_reason = "complete"
    elif blocked and last == 3:
        exit_reason = "ethics_blocked"
    elif last == 0:
        exit_reason = "empty_input"
    else:
        exit_reason = f"no_output_from_P{last + 1}" if last < 4 else f"stopped_after_P{last}"
    return {
        "operators": OPERATORS,
        "operators_run": len(ran),
        "last_operator": last,
        "exited_early": last < OPERATORS,
        "exit_reason": exit_reason,
        "ethics": {
            "evaluated": ethics is not None,
            "blocked": blocked,
            "warnings": list(getattr(ethics, "warnings", None) or [])[:5],
        },
    }


class FormalProtocol:
    def __init__(self, event_bus: Any = None) -> None:
        self._bus = event_bus
        self._runtime: Any = None
        self._lock = threading.Lock()
        self._unavailable = ""
        self.transitions = 0
        self.early_exits = 0
        self.ethics_blocks = 0
        self.last: Optional[Dict[str, Any]] = None

    def _get_runtime(self) -> Any:
        if self._runtime is None and not self._unavailable:
            try:
                from aeon_core.runtime.cognitive_runtime import CognitiveRuntime
                self._runtime = CognitiveRuntime()
            except Exception as exc:  # aeon_core not importable in this environment
                self._unavailable = f"{type(exc).__name__}: {exc}"
                log.warning("formal protocol unavailable: %s", self._unavailable)
        return self._runtime

    def step(self, text: str) -> Optional[Dict[str, Any]]:
        """Apply P30 ∘ … ∘ P1 to one input. Never raises."""
        text = str(text or "").strip()
        if not text:
            return None
        with self._lock:
            runtime = self._get_runtime()
            if runtime is None:
                return None
            try:
                from aeon_core.models.experience import Experience
                started = time.perf_counter()
                results = runtime.process_experience(Experience(raw_input=text[:2000]))
                summary = summarise(results)
                summary["ms"] = round((time.perf_counter() - started) * 1000, 2)
            except Exception as exc:
                log_silent_error("formal_protocol", "step", exc=exc)
                return None
            self.transitions += 1
            self.early_exits += int(summary["exited_early"])
            self.ethics_blocks += int(summary["ethics"]["blocked"])
            summary["t"] = self.transitions
            self.last = summary
        if self._bus is not None:
            try:
                self._bus.publish(EVENT_TYPE, {k: v for k, v in summary.items() if k != "ethics"}
                                  | {"ethics_blocked": summary["ethics"]["blocked"]},
                                  source="formal_protocol")
            except Exception as exc:
                log_silent_error("formal_protocol", "publish", exc=exc)
        return summary

    def get_state(self) -> Dict[str, Any]:
        state: Dict[str, Any] = {
            "formula": "S(t+1) = F(S(t), X(t), E(t)) = P30 ∘ … ∘ P1",
            "operators": OPERATORS,
            "transitions": self.transitions,
            "early_exits": self.early_exits,
            "ethics_blocks": self.ethics_blocks,
            "last": self.last,
            "available": not self._unavailable,
        }
        if self._unavailable:
            state["unavailable"] = self._unavailable
        runtime = self._runtime
        if runtime is not None:
            state["formal_objects"] = len(getattr(runtime, "objects", {}) or {})
        return state
