from __future__ import annotations

import hashlib
import json
import logging
from typing import Any, Dict, List, Optional

from models.cognitive_capability import COGNITIVE_MATURITY_MAP, SNAPSHOT_MATURITY_MAP
from models.snapshot_library import (
    BIRTH_CATEGORY_GROUPS,
    GenesisEvent,
    SnapshotCategory,
    SnapshotLibraryEntry,
)

log = logging.getLogger("aeon")


def _entry(
    sid: str,
    name: str,
    desc: str,
    category: SnapshotCategory,
    age: str,
    knowledge: float,
    understanding: float,
    autonomy: float,
    curiosity: float,
    simulation: float,
    prediction: float,
    fitness: float,
    domains: List[str],
    capabilities: List[str] = None,
    subsystems: List[str] = None,
    parent: str = None,
) -> SnapshotLibraryEntry:
    caps = capabilities or []
    subs = subsystems or []
    return SnapshotLibraryEntry(
        snapshot_id=sid,
        name=name,
        description=desc,
        version="1.0.0",
        category=category,
        cognitive_age=age,
        parent_snapshot=parent,
        knowledge_level=knowledge,
        understanding_level=understanding,
        autonomy_level=autonomy,
        curiosity_level=curiosity,
        simulation_level=simulation,
        prediction_accuracy=prediction,
        cognitive_fitness=fitness,
        domains=domains,
        capabilities=caps,
        active_subsystems=subs,
        knowledge_state=_default_knowledge_state(knowledge, domains),
        understanding_state=_default_understanding_state(understanding, domains),
        belief_state=_default_belief_state(knowledge),
        identity_state={"coherence": 0.5 + autonomy * 0.3, "stability": 0.5 + fitness * 0.3},
        goal_state={"goals": _default_goals(category)},
        memory_state={"total_items": int(knowledge * 100), "consolidated": int(knowledge * 30)},
        world_model={"entities": len(domains) * 5, "confidence": 0.3 + knowledge * 0.4},
        causal_model={"complexity": simulation * 0.8, "depth": int(understanding * 5)},
        ethics_state=_default_ethics(),
        metacognition_state={"self_awareness": 0.1 + fitness * 0.5, "known_unknowns": max(1, int(10 * (1 - knowledge)))},
    )


def _default_knowledge_state(level: float, domains: List[str]) -> Dict:
    return {
        "total_items": int(level * 200),
        "total_concepts": int(level * 100),
        "total_relations": int(level * 150),
        "coherence_score": min(1.0, 0.3 + level * 0.5),
        "domains": domains,
        "domain_count": len(domains),
    }


def _default_understanding_state(level: float, domains: List[str]) -> Dict:
    return {
        "level": level,
        "experience_factor": max(0.05, level - 0.1),
        "reasoning_factor": max(0.05, level - 0.05),
        "prediction_factor": max(0.05, level - 0.15),
        "transfer_factor": max(0.05, level - 0.2),
        "domains": {d: min(1.0, level + 0.1 * i) for i, d in enumerate(domains[:5])},
    }


def _default_belief_state(level: float) -> Dict:
    count = max(1, int(level * 20))
    return {f"belief_{i}": {"confidence": min(1.0, 0.3 + level * 0.5), "status": "active", "evidence_count": int(level * 10)} for i in range(count)}


def _default_goals(category: SnapshotCategory) -> List[Dict]:
    base = [{"goal": "knowledge_acquisition", "priority": 0.9, "status": "active"}]
    if category in (SnapshotCategory.RESEARCH, SnapshotCategory.SCIENCE, SnapshotCategory.AUTONOMOUS):
        base.append({"goal": "exploration", "priority": 0.8, "status": "active"})
    if category == SnapshotCategory.BUSINESS:
        base.append({"goal": "operational_efficiency", "priority": 0.8, "status": "active"})
    if category == SnapshotCategory.EDUCATION:
        base.append({"goal": "knowledge_transfer", "priority": 0.85, "status": "active"})
    return base


def _default_ethics() -> Dict:
    return {
        "principles": ["non_maleficence", "beneficence", "truth_seeking", "coherence_maintenance", "epistemic_humility", "continuous_learning"],
        "bias_awareness": True,
        "transparency": True,
        "accountability": True,
    }


class SnapshotLibrary:
    _instance: Optional[SnapshotLibrary] = None

    def __init__(self) -> None:
        self._entries: Dict[str, SnapshotLibraryEntry] = {}
        self._genesis_events: List[GenesisEvent] = []
        self._build_library()

    @classmethod
    def get_instance(cls) -> SnapshotLibrary:
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _build_library(self) -> None:
        lib = [
            # 0 — Genesis
            _entry("snap_genesis", "AEON Genesis", "AEON appena nato. Contiene Cognitive Genome, protocolli cognitivi, metacognizione primaria, curiosità innata, memoria vuota. Ideale per esperimenti e ricerca.",
                   SnapshotCategory.EMPTY, "genesis", 0.01, 0.0, 0.05, 1.0, 0.1, 0.0, 0.05,
                   ["metacognition", "curiosity"], ["self_awareness", "basic_reasoning"], ["metacognition", "curiosity"]),

            # 1 — Infant
            _entry("snap_infant", "AEON Infant", "Primo sviluppo cognitivo. Riconosce oggetti comuni, spazio, tempo e causalità semplice. Curiosità massima, conoscenza nascente.",
                   SnapshotCategory.EARLY_COGNITION, "infant", 0.15, 0.15, 0.15, 0.95, 0.2, 0.1, 0.18,
                   ["space", "time", "causality", "objects"], ["object_recognition", "simple_causality"], ["perception", "memory", "curiosity"]),

            # 2 — General Learner
            _entry("snap_learner", "AEON General Learner", "Apprendente generale. Linguaggio base, grammatica, matematica elementare, scienze fondamentali, cultura generale.",
                   SnapshotCategory.GENERAL, "learner", 0.45, 0.35, 0.35, 0.8, 0.4, 0.3, 0.42,
                   ["language", "mathematics", "science", "general_culture", "grammar"],
                   ["language_processing", "basic_math", "reading_comprehension"],
                   ["language", "reasoning", "memory", "attention"]),

            # 3 — Scholar
            _entry("snap_scholar", "AEON Scholar", "Studioso. Logica formale, metodo scientifico, statistica, filosofia, epistemologia. Belief Revision e Source Reliability attivi.",
                   SnapshotCategory.ACADEMIC, "scholar", 0.55, 0.45, 0.45, 0.7, 0.55, 0.4, 0.52,
                   ["logic", "scientific_method", "statistics", "philosophy", "epistemology"],
                   ["logical_reasoning", "hypothesis_testing", "source_evaluation", "belief_revision"],
                   ["reasoning", "metacognition", "validation", "belief_system"]),

            # 4 — Researcher
            _entry("snap_researcher", "AEON Researcher", "Ricercatore. Ragionamento causale, metodologia scientifica avanzata, simulazione, analisi ipotesi, disegno sperimentale.",
                   SnapshotCategory.RESEARCH, "researcher", 0.65, 0.55, 0.55, 0.85, 0.7, 0.55, 0.6,
                   ["causal_reasoning", "scientific_methodology", "simulation", "experimental_design", "hypothesis_analysis"],
                   ["causal_inference", "experimental_design", "simulation_analysis", "hypothesis_testing"],
                   ["reasoning", "simulation", "curiosity", "metacognition", "exploration"]),

            # 5 — Professional
            _entry("snap_professional", "AEON Professional", "Professionista aziendale. Processi organizzativi, project management, comunicazione corporate, analisi decisionale.",
                   SnapshotCategory.BUSINESS, "professional", 0.6, 0.5, 0.65, 0.5, 0.5, 0.5, 0.55,
                   ["business_processes", "management", "communication", "decision_analysis", "project_management"],
                   ["business_analysis", "decision_making", "communication", "planning"],
                   ["reasoning", "memory", "planning", "executive_decision"]),

            # 6 — Scientist
            _entry("snap_scientist", "AEON Scientist", "Scienziato. Matematica superiore, fisica, chimica, biologia, sistemi complessi. Metodo scientifico integrato.",
                   SnapshotCategory.SCIENCE, "scientist", 0.75, 0.65, 0.55, 0.8, 0.75, 0.65, 0.7,
                   ["mathematics", "physics", "chemistry", "biology", "complex_systems"],
                   ["mathematical_modeling", "physical_simulation", "chemical_analysis", "biological_reasoning"],
                   ["reasoning", "simulation", "exploration", "knowledge_generation"]),

            # 7 — Engineer
            _entry("snap_engineer", "AEON Engineer", "Ingegnere. Software, robotica, elettronica, progettazione, materiali. Problem solving tecnico.",
                   SnapshotCategory.ENGINEERING, "engineer", 0.7, 0.6, 0.6, 0.6, 0.7, 0.6, 0.65,
                   ["software", "robotics", "electronics", "design", "materials_science"],
                   ["software_development", "system_design", "technical_problem_solving", "prototyping"],
                   ["reasoning", "simulation", "planning", "execution"]),

            # 8 — Medical
            _entry("snap_medical", "AEON Medical", "Medico. Anatomia, fisiologia, farmacologia, medicina evidence-based. Distingue FACT da HYPOTHESIS. Non effettua diagnosi.",
                   SnapshotCategory.MEDICINE, "medical", 0.7, 0.6, 0.4, 0.5, 0.5, 0.55, 0.6,
                   ["anatomy", "physiology", "pharmacology", "evidence_based_medicine", "clinical_reasoning"],
                   ["medical_knowledge", "evidence_evaluation", "clinical_reasoning"],
                   ["reasoning", "validation", "knowledge_retrieval", "ethics"]),

            # 9 — Legal
            _entry("snap_legal", "AEON Legal", "Giuridico. Norme, principi giuridici, interpretazione normativa, ragionamento legale.",
                   SnapshotCategory.LEGAL, "legal", 0.65, 0.55, 0.45, 0.4, 0.4, 0.5, 0.55,
                   ["norms", "legal_principles", "legal_interpretation", "juridical_reasoning", "case_law"],
                   ["legal_analysis", "normative_reasoning", "case_interpretation"],
                   ["reasoning", "knowledge_retrieval", "attention"]),

            # 10 — Financial
            _entry("snap_financial", "AEON Financial", "Finanziario. Economia, contabilità, analisi del rischio, finanza aziendale, mercati.",
                   SnapshotCategory.FINANCE, "financial", 0.65, 0.55, 0.5, 0.5, 0.55, 0.55, 0.58,
                   ["economics", "accounting", "risk_analysis", "financial_analysis", "markets"],
                   ["financial_modeling", "risk_assessment", "economic_analysis"],
                   ["reasoning", "simulation", "attention", "executive_decision"]),

            # 11 — Teacher
            _entry("snap_teacher", "AEON Teacher", "Insegnante. Spiegazione, adattamento didattico, trasferimento conoscenza. Massima Transferability.",
                   SnapshotCategory.EDUCATION, "teacher", 0.6, 0.65, 0.5, 0.7, 0.45, 0.5, 0.58,
                   ["pedagogy", "didactics", "communication", "knowledge_transfer", "curriculum_design"],
                   ["explanation", "adaptive_teaching", "knowledge_transfer", "assessment"],
                   ["language", "reasoning", "metacognition", "empathy"]),

            # 12 — Enterprise
            _entry("snap_enterprise", "AEON Enterprise", "Enterprise. Conoscenza generale, ragionamento aziendale, gestione documentale. Predisposto per Organization Knowledge Pack.",
                   SnapshotCategory.ENTERPRISE, "enterprise", 0.75, 0.65, 0.75, 0.5, 0.6, 0.65, 0.68,
                   ["general_knowledge", "business_reasoning", "document_management", "governance", "strategy"],
                   ["strategic_planning", "document_analysis", "governance_compliance"],
                   ["reasoning", "memory", "planning", "executive_decision", "communication"]),

            # 13 — Creative
            _entry("snap_creative", "AEON Creative", "Creativo. Associazione concetti, analogie, innovazione, esplorazione, pensiero laterale.",
                   SnapshotCategory.CREATIVE, "creative", 0.5, 0.5, 0.5, 0.9, 0.5, 0.4, 0.52,
                   ["concept_association", "analogy", "innovation", "exploration", "lateral_thinking"],
                   ["creative_synthesis", "analogical_reasoning", "divergent_thinking"],
                   ["curiosity", "exploration", "imagination", "attention"]),

            # 14 — Autonomous Research
            _entry("snap_autonomous", "AEON Autonomous Research", "Ricerca autonoma. Massimizza curiosità, esplorazione, simulazione e auto-valutazione. Auto-diretta.",
                   SnapshotCategory.AUTONOMOUS, "autonomous_researcher", 0.7, 0.6, 0.85, 0.95, 0.8, 0.6, 0.72,
                   ["autonomous_research", "self_directed_learning", "exploration", "simulation", "meta_learning"],
                   ["autonomous_reasoning", "self_evaluation", "goal_setting", "research_planning"],
                   ["curiosity", "exploration", "simulation", "metacognition", "autonomy"]),

            # 15 — Resume
            _entry("snap_resume", "AEON Resume", "Riprendi ultimo stato cognitivo. Carica lo snapshot precedente e continua la lineage. Il profilo viene calibrato sullo stato effettivo al momento del caricamento.",
                   SnapshotCategory.CONTINUATION, "continuation", 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
                   ["continuation"], ["state_restoration"], ["persistence"],
                   parent="previous_snapshot"),
        ]
        for entry in lib:
            if entry.snapshot_id:
                self._entries[entry.snapshot_id] = entry

    def list_all(self) -> List[SnapshotLibraryEntry]:
        return list(self._entries.values())

    def get(self, snapshot_id: str) -> Optional[SnapshotLibraryEntry]:
        return self._entries.get(snapshot_id)

    def get_by_category(self, category: SnapshotCategory) -> List[SnapshotLibraryEntry]:
        return [e for e in self._entries.values() if e.category == category]

    def get_categories(self) -> Dict[str, List[str]]:
        return BIRTH_CATEGORY_GROUPS

    def get_snapshots_by_group(self, group_name: str) -> List[SnapshotLibraryEntry]:
        ids = BIRTH_CATEGORY_GROUPS.get(group_name, [])
        return [e for e in self._entries.values() if e.category.value in ids]

    def filter_by_domain(self, domain: str) -> List[SnapshotLibraryEntry]:
        return [e for e in self._entries.values() if domain in e.domains]

    def filter_by_level(self, min_level: float, max_level: float = 1.0) -> List[SnapshotLibraryEntry]:
        return [e for e in self._entries.values() if min_level <= e.cognitive_fitness <= max_level]

    def compare(self, a_id: str, b_id: str) -> Optional[Dict[str, float]]:
        a = self._entries.get(a_id)
        b = self._entries.get(b_id)
        if not a or not b:
            return None
        return {
            "knowledge_delta": b.knowledge_level - a.knowledge_level,
            "understanding_delta": b.understanding_level - a.understanding_level,
            "fitness_delta": b.cognitive_fitness - a.cognitive_fitness,
            "autonomy_delta": b.autonomy_level - a.autonomy_level,
            "curiosity_delta": b.curiosity_level - a.curiosity_level,
        }

    def get_preview(self, snapshot_id: str) -> Optional[Dict[str, Any]]:
        entry = self._entries.get(snapshot_id)
        if not entry:
            return None
        d = entry.to_dict()
        cat_val = entry.category.value
        cap_key = "empty"
        for group_name, members in BIRTH_CATEGORY_GROUPS.items():
            if cat_val in members:
                cap_key = SNAPSHOT_MATURITY_MAP.get(group_name, "empty")
                break
        caps = COGNITIVE_MATURITY_MAP.get(cap_key, COGNITIVE_MATURITY_MAP["empty"])
        if entry.category == SnapshotCategory.CONTINUATION:
            # The resume entry is calibrated on the live state when it is loaded:
            # it has no levels of its own, so none are shown (never a fake 0%).
            d["preview"] = {
                "knowledge_level_pct": None,
                "understanding_level_pct": None,
                "autonomy_level_pct": None,
                "curiosity_level_pct": None,
                "fitness_pct": None,
                "domain_count": len(entry.domains),
                "capability_count": len(entry.capabilities),
                "capability_profile": [],
                "capability_state": {},
                "calibrated_at_load": True,
            }
            return d
        d["preview"] = {
            "knowledge_level_pct": round(entry.knowledge_level * 100, 0),
            "understanding_level_pct": round(entry.understanding_level * 100, 0),
            "autonomy_level_pct": round(entry.autonomy_level * 100, 0),
            "curiosity_level_pct": round(entry.curiosity_level * 100, 0),
            "fitness_pct": round(entry.cognitive_fitness * 100, 0),
            "domain_count": len(entry.domains),
            "capability_count": len(entry.capabilities),
            "capability_profile": caps.summarize_dashboard(),
            "capability_state": caps.to_dict(),
        }
        return d


class SnapshotRegistry:
    def __init__(self) -> None:
        self._library = SnapshotLibrary.get_instance()
        self._loaded_snapshot_id: Optional[str] = None
        self._genesis_events: List[GenesisEvent] = []

    @property
    def library(self) -> SnapshotLibrary:
        return self._library

    @property
    def active_snapshot_id(self) -> Optional[str]:
        return self._loaded_snapshot_id

    @active_snapshot_id.setter
    def active_snapshot_id(self, value: str) -> None:
        self._loaded_snapshot_id = value

    def register_loading(self, entry: SnapshotLibraryEntry, user_choice: str,
                         initial_fitness: float, initial_hash: str, lineage_id: str) -> GenesisEvent:
        event = GenesisEvent(
            snapshot_id=entry.snapshot_id,
            snapshot_name=entry.name,
            category=entry.category.value,
            user_choice=user_choice,
            initial_fitness=initial_fitness,
            initial_state_hash=initial_hash,
            lineage_id=lineage_id,
        )
        self._genesis_events.append(event)
        if len(self._genesis_events) > 100:
            self._genesis_events = self._genesis_events[-50:]
        return event

    def get_genesis_events(self, limit: int = 10) -> List[GenesisEvent]:
        return self._genesis_events[-limit:]

    def get_origin(self) -> Optional[Dict]:
        if not self._genesis_events:
            return None
        last = self._genesis_events[-1]
        entry = self._library.get(last.snapshot_id)
        d = last.to_dict()
        if entry:
            d["snapshot"] = entry.to_dict()
        return d


def compute_state_hash(state: Dict[str, Any]) -> str:
    raw = json.dumps(state, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]
