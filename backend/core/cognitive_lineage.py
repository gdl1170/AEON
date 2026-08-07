from __future__ import annotations

import copy
import hashlib
import json
import logging
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

from models.cognitive_bootstrap import (
    BootstrapValidationResult,
    CognitiveFitness,
    CognitiveGenome,
    CognitiveSnapshot as LegacySnapshot,
    DomainPack,
    FoundationConcept,
    FoundationDomain,
    MaturityLevel,
    OrganizationPack,
)
from models.cognitive_lineage import (
    BirthConfig,
    BirthReason,
    CognitiveMergeResult,
    DOMAIN_EXPERT_PROFILES,
    DomainExpertProfile,
    EnhancedCognitiveSnapshot,
    LineageNode,
    SnapshotDiff,
    SnapshotManifest,
    SnapshotType,
    SnapshotVersion,
)

log = logging.getLogger("aeon")


class SnapshotLineageEngine:
    def __init__(self) -> None:
        self.lineage_id: str = str(uuid.uuid4())[:12]
        self.snapshots: Dict[str, EnhancedCognitiveSnapshot] = {}
        self.nodes: Dict[str, LineageNode] = {}
        self.active_snapshot_id: Optional[str] = None
        self.root_snapshot_id: Optional[str] = None
        self.birth_type: SnapshotType = SnapshotType.EMPTY
        self.major_learning_events: List[str] = []
        self.identity_change_log: List[str] = []

    def create_birth_snapshot(
        self,
        birth_config: BirthConfig,
        genome: Optional[CognitiveGenome] = None,
        foundation: Optional[Dict[str, FoundationDomain]] = None,
        fitness: Optional[CognitiveFitness] = None,
    ) -> EnhancedCognitiveSnapshot:
        snap = EnhancedCognitiveSnapshot(
            snap_type=birth_config.birth_type,
            name=birth_config.name or f"AEON {birth_config.birth_type.value.title()}",
            description=birth_config.description or self._default_description(birth_config.birth_type),
            birth_reason=BirthReason.COLD_START,
            lineage_id=self.lineage_id,
        )

        if birth_config.birth_type == SnapshotType.EMPTY and genome:
            snap.genome = genome.to_dict()
            snap.manifest = SnapshotManifest()
            snap.version = SnapshotVersion(1, 0, 0)

        elif birth_config.birth_type == SnapshotType.FOUNDATION:
            if genome:
                snap.genome = genome.to_dict()
            if foundation:
                snap.knowledge_state = self._foundation_to_knowledge_state(foundation)
                snap.understanding_state = self._foundation_to_understanding_state(foundation)
            snap.version = SnapshotVersion(1, 0, 0)

        elif birth_config.birth_type == SnapshotType.SCHOLAR:
            if genome:
                snap.genome = genome.to_dict()
            if foundation:
                snap.knowledge_state = self._foundation_to_knowledge_state(foundation)
                snap.understanding_state = self._foundation_to_understanding_state(foundation)
                snap.world_model = self._build_initial_world_model(foundation)
            snap.values = self._default_values()
            snap.ethics = self._default_ethics()
            snap.version = SnapshotVersion(1, 0, 0)

        elif birth_config.birth_type == SnapshotType.DOMAIN_EXPERT:
            profile = None
            if birth_config.domain_expertise:
                for p in DOMAIN_EXPERT_PROFILES:
                    if p.domain == birth_config.domain_expertise:
                        profile = p
                        break
            profile = profile or DomainExpertProfile(
                domain=birth_config.domain_expertise or "general",
                description="Domain expert profile",
            )
            snap.name = f"AEON {profile.domain.title()} Expert"
            snap.description = profile.description
            snap.metadata["domain_expertise"] = profile.domain
            snap.metadata["expert_profile"] = profile.to_dict()
            if genome:
                snap.genome = genome.to_dict()
            if fitness:
                snap.cognitive_fitness = fitness.to_dict()
            if foundation:
                snap.knowledge_state = self._foundation_to_knowledge_state(foundation)
                snap.understanding_state = self._foundation_to_understanding_state(foundation)
            snap.understanding_state["domain_expertise"] = profile.understanding_level
            snap.version = SnapshotVersion(1, 0, 0)

        elif birth_config.birth_type == SnapshotType.ENTERPRISE:
            if genome:
                snap.genome = genome.to_dict()
            if foundation:
                snap.knowledge_state = self._foundation_to_knowledge_state(foundation)
                snap.understanding_state = self._foundation_to_understanding_state(foundation)
                snap.world_model = self._build_initial_world_model(foundation)
            snap.values = self._default_values()
            snap.ethics = self._default_ethics()
            snap.goals = self._enterprise_goals()
            snap.version = SnapshotVersion(1, 0, 0)

        elif birth_config.birth_type == SnapshotType.PERSONAL:
            if genome:
                snap.genome = genome.to_dict()
            if foundation:
                snap.knowledge_state = self._foundation_to_knowledge_state(foundation)
                snap.understanding_state = self._foundation_to_understanding_state(foundation)
            snap.version = SnapshotVersion(1, 0, 0)

        if fitness:
            snap.cognitive_fitness = fitness.to_dict()

        snap.manifest = SnapshotManifest()
        self.snapshots[snap.snapshot_id] = snap

        node = LineageNode(
            snapshot_id=snap.snapshot_id,
            creation_reason="birth",
            timestamp=snap.creation_date,
        )
        self.nodes[snap.snapshot_id] = node

        self.root_snapshot_id = snap.snapshot_id
        self.active_snapshot_id = snap.snapshot_id
        self.birth_type = birth_config.birth_type

        log.info("Birth snapshot created: %s (%s)", snap.snapshot_id, snap.snap_type)
        return snap

    def create_snapshot(
        self,
        name: str = "",
        description: str = "",
        reason: str = "evolution",
        genome: Optional[CognitiveGenome] = None,
        foundation: Optional[Dict[str, FoundationDomain]] = None,
        domain_packs: Optional[Dict[str, DomainPack]] = None,
        org_packs: Optional[Dict[str, OrganizationPack]] = None,
        fitness: Optional[CognitiveFitness] = None,
    ) -> EnhancedCognitiveSnapshot:
        if not self.active_snapshot_id:
            raise ValueError("No active snapshot; must call create_birth_snapshot first")

        parent = self.snapshots[self.active_snapshot_id]
        parent_node = self.nodes[self.active_snapshot_id]

        version = copy.deepcopy(parent.version)
        version.minor += 1

        snap = EnhancedCognitiveSnapshot(
            snap_type=SnapshotType.PERSONAL,
            name=name or f"Snapshot {len(self.snapshots) + 1}",
            description=description or f"Evolution from {parent.name}",
            version=version,
            birth_reason=BirthReason.SNAPSHOT_LOAD,
            parent_snapshot=self.active_snapshot_id,
            lineage_id=self.lineage_id,
        )

        if genome:
            snap.genome = genome.to_dict()
        if foundation:
            snap.knowledge_state = self._foundation_to_knowledge_state(foundation)
            snap.understanding_state = self._foundation_to_understanding_state(foundation)
        if domain_packs or org_packs:
            if domain_packs:
                snap.metadata["domain_pack_count"] = len(domain_packs)
            if org_packs:
                snap.metadata["org_pack_count"] = len(org_packs)
        if fitness:
            snap.cognitive_fitness = fitness.to_dict()
            snap.prediction_accuracy = fitness.prediction_accuracy
            snap.simulation_accuracy = fitness.simulation_quality

        snap.world_model = dict(parent.world_model)
        snap.values = list(parent.values)
        snap.ethics = dict(parent.ethics)
        snap.goals = [dict(g) for g in parent.goals]

        snap.metadata["creation_reason"] = reason
        snap.metadata["lineage_depth"] = len(self._path_to_root(self.active_snapshot_id))

        if self.major_learning_events:
            snap.metadata["recent_learning_events"] = self.major_learning_events[-10:]
        if self.identity_change_log:
            snap.metadata["identity_changes"] = self.identity_change_log[-10:]

        snap.manifest = SnapshotManifest()
        self.snapshots[snap.snapshot_id] = snap

        child_node = LineageNode(
            snapshot_id=snap.snapshot_id,
            parent=self.active_snapshot_id,
            creation_reason=reason,
            major_learning_events=list(self.major_learning_events[-10:]),
            identity_changes=list(self.identity_change_log[-10:]),
            knowledge_growth=snap.cognitive_fitness.get("knowledge", 0),
            understanding_growth=snap.cognitive_fitness.get("understanding", 0),
            experience_count=len(self.major_learning_events),
            avg_understanding=snap.cognitive_fitness.get("understanding", 0),
            timestamp=snap.creation_date,
        )
        self.nodes[snap.snapshot_id] = child_node

        parent_node.children.append(snap.snapshot_id)
        self.active_snapshot_id = snap.snapshot_id

        self.major_learning_events.clear()
        self.identity_change_log.clear()

        log.info("Snapshot created: %s (%s)", snap.snapshot_id, snap.name)
        return snap

    def load_snapshot(
        self,
        snapshot_id: str,
        current_genome: Optional[CognitiveGenome] = None,
        current_foundation: Optional[Dict[str, FoundationDomain]] = None,
    ) -> Tuple[bool, Optional[EnhancedCognitiveSnapshot]]:
        snap = self.snapshots.get(snapshot_id)
        if not snap:
            log.error("Snapshot %s not found", snapshot_id)
            return False, None

        if snap.version.major != 1 and current_genome:
            log.warning("Version mismatch: snapshot %s, engine %s", snap.version, "1.0.0")

        self.active_snapshot_id = snapshot_id

        log.info("Snapshot loaded: %s (%s, v%s)", snap.snapshot_id, snap.name, snap.version)
        return True, snap

    def branch(
        self,
        source_snapshot_id: str,
        branch_name: str = "",
        reason: str = "branch",
    ) -> Optional[EnhancedCognitiveSnapshot]:
        source = self.snapshots.get(source_snapshot_id)
        if not source:
            log.error("Cannot branch: snapshot %s not found", source_snapshot_id)
            return None

        new_lineage_id = str(uuid.uuid4())[:12]
        snap = copy.deepcopy(source)
        snap.snapshot_id = str(uuid.uuid4())[:12]
        snap.lineage_id = new_lineage_id
        snap.birth_reason = BirthReason.BRANCH
        snap.parent_snapshot = source_snapshot_id
        snap.name = branch_name or f"Branch of {source.name}"
        snap.version = SnapshotVersion(source.version.major, source.version.minor + 1, 0)
        snap.creation_date = time.time()
        snap.manifest = SnapshotManifest()
        snap.metadata["branch_reason"] = reason
        snap.metadata["source_lineage"] = source.lineage_id

        self.snapshots[snap.snapshot_id] = snap

        node = LineageNode(
            snapshot_id=snap.snapshot_id,
            parent=source_snapshot_id,
            creation_reason=f"branch: {reason}",
            timestamp=snap.creation_date,
        )
        self.nodes[snap.snapshot_id] = node

        source_node = self.nodes.get(source_snapshot_id)
        if source_node:
            source_node.children.append(snap.snapshot_id)

        self.active_snapshot_id = snap.snapshot_id

        log.info("Branch created: %s from %s (lineage %s)", snap.snapshot_id, source_snapshot_id, new_lineage_id)
        return snap

    def compare(self, snapshot_a_id: str, snapshot_b_id: str) -> Optional[SnapshotDiff]:
        a = self.snapshots.get(snapshot_a_id)
        b = self.snapshots.get(snapshot_b_id)
        if not a or not b:
            return None

        diff = SnapshotDiff(snapshot_a_id=snapshot_a_id, snapshot_b_id=snapshot_b_id)

        for key in ["knowledge", "understanding", "overall"]:
            va = a.cognitive_fitness.get(key, 0)
            vb = b.cognitive_fitness.get(key, 0)
            if key == "knowledge":
                diff.knowledge_delta = vb - va
            elif key == "understanding":
                diff.understanding_delta = vb - va
            elif key == "overall":
                diff.fitness_delta = vb - va

        diff.prediction_accuracy_delta = b.prediction_accuracy - a.prediction_accuracy
        diff.simulation_accuracy_delta = b.simulation_accuracy - a.simulation_accuracy

        a_domains = set(a.knowledge_state.get("domains", []))
        b_domains = set(b.knowledge_state.get("domains", []))
        diff.new_domains = list(b_domains - a_domains)
        diff.lost_domains = list(a_domains - b_domains)

        b_meta_events = b.metadata.get("recent_learning_events", [])
        if b_meta_events:
            diff.learning_events = b_meta_events

        b_meta_identity = b.metadata.get("identity_changes", [])
        if b_meta_identity:
            diff.identity_changes = b_meta_identity

        diff.age_delta_hours = (b.creation_date - a.creation_date) / 3600.0

        return diff

    def merge(
        self,
        snapshot_a_id: str,
        snapshot_b_id: str,
        genome: Optional[CognitiveGenome] = None,
        foundation: Optional[Dict[str, FoundationDomain]] = None,
    ) -> CognitiveMergeResult:
        a = self.snapshots.get(snapshot_a_id)
        b = self.snapshots.get(snapshot_b_id)
        if not a or not b:
            return CognitiveMergeResult(success=False, conflicts=["Snapshot not found"])

        result = CognitiveMergeResult()

        merged_domains = set()
        a_domains = set(a.knowledge_state.get("domains", []))
        b_domains = set(b.knowledge_state.get("domains", []))
        common = a_domains & b_domains
        only_a = a_domains - b_domains
        only_b = b_domains - a_domains

        merged_domains.update(a_domains)
        merged_domains.update(b_domains)

        for d in only_a:
            result.resolved.append(f"Domain '{d}' taken from A")
        for d in only_b:
            result.resolved.append(f"Domain '{d}' taken from B")

        conflict_domains = [d for d in common if self._has_conflict(a, b, d)]
        if conflict_domains:
            result.conflicts = [f"Domain '{d}' has conflicting knowledge" for d in conflict_domains]
            for d in conflict_domains:
                result.unresolved.append(f"Domain '{d}' requires manual validation")

        merged_snap = EnhancedCognitiveSnapshot(
            snap_type=SnapshotType.PERSONAL,
            name=f"Merge: {a.name} + {b.name}",
            description=f"Merged evolution from {a.snapshot_id} and {b.snapshot_id}",
            birth_reason=BirthReason.MERGE,
            parent_snapshot=snapshot_a_id,
            lineage_id=self.lineage_id,
            version=SnapshotVersion(
                max(a.version.major, b.version.major),
                max(a.version.minor, b.version.minor) + 1,
                0,
            ),
        )

        merged_snap.knowledge_state = self._merge_dicts(a.knowledge_state, b.knowledge_state)
        merged_snap.understanding_state = self._merge_dicts(a.understanding_state, b.understanding_state)
        merged_snap.world_model = self._merge_dicts(a.world_model, b.world_model)
        merged_snap.values = list(set(a.values + b.values))
        merged_snap.ethics = self._merge_dicts(a.ethics, b.ethics)

        a_fitness = a.cognitive_fitness.get("overall", 0)
        b_fitness = b.cognitive_fitness.get("overall", 0)
        merged_snap.cognitive_fitness = {"overall": max(a_fitness, b_fitness)}
        merged_snap.metadata["merge_sources"] = [snapshot_a_id, snapshot_b_id]
        merged_snap.metadata["merged_domains"] = list(merged_domains)
        merged_snap.manifest = SnapshotManifest()

        self.snapshots[merged_snap.snapshot_id] = merged_snap

        node = LineageNode(
            snapshot_id=merged_snap.snapshot_id,
            parent=snapshot_a_id,
            creation_reason=f"merge with {snapshot_b_id}",
            timestamp=merged_snap.creation_date,
        )
        self.nodes[merged_snap.snapshot_id] = node

        parent_node = self.nodes.get(snapshot_a_id)
        if parent_node:
            parent_node.children.append(merged_snap.snapshot_id)

        self.active_snapshot_id = merged_snap.snapshot_id

        result.success = True
        result.merged_snapshot_id = merged_snap.snapshot_id
        result.merged_domains = list(merged_domains)
        result.coherence_preserved = len(result.unresolved) == 0
        result.fitness_after_merge = merged_snap.cognitive_fitness.get("overall", 0)

        log.info("Merge completed: %s + %s -> %s (conflicts: %d)", snapshot_a_id, snapshot_b_id, merged_snap.snapshot_id, len(result.conflicts))
        return result

    def export_snapshot(self, snapshot_id: str) -> Optional[Dict]:
        snap = self.snapshots.get(snapshot_id)
        if not snap:
            return None
        export = snap.to_export_dict()
        return export

    def import_snapshot(self, data: Dict) -> Tuple[bool, Optional[EnhancedCognitiveSnapshot]]:
        try:
            integrity_hash = data.get("manifest", {}).get("integrity_hash", "")
            if integrity_hash:
                check_data = {k: v for k, v in data.items() if k not in ("manifest", "_export_hash")}
                recomputed = SnapshotManifest.compute_hash(check_data)
                if recomputed != integrity_hash:
                    log.error("Import integrity check failed")
                    return False, None

            version_data = data.get("version_data", {})
            snap = EnhancedCognitiveSnapshot(
                snapshot_id=data.get("snapshot_id", str(uuid.uuid4())[:12]),
                lineage_id=data.get("lineage_id", str(uuid.uuid4())[:12]),
                name=data.get("name", "Imported Snapshot"),
                description=data.get("description", ""),
                snap_type=SnapshotType(data.get("snap_type", "personal")),
                version=SnapshotVersion(
                    version_data.get("major", 1),
                    version_data.get("minor", 0),
                    version_data.get("patch", 0),
                ),
                creation_date=data.get("creation_date", time.time()),
                parent_snapshot=data.get("parent_snapshot"),
                birth_reason=BirthReason.IMPORT,
                genome=data.get("genome", {}),
                knowledge_state=data.get("knowledge_state", {}),
                belief_state=data.get("belief_state", {}),
                understanding_state=data.get("understanding_state", {}),
                identity_state=data.get("identity_state", {}),
                world_model=data.get("world_model", {}),
                causal_models=data.get("causal_models", {}),
                memory_index=data.get("memory_index", {}),
                goals=data.get("goals", []),
                values=data.get("values", []),
                ethics=data.get("ethics", {}),
                cognitive_fitness=data.get("cognitive_fitness", {}),
                prediction_accuracy=data.get("prediction_accuracy", 0),
                simulation_accuracy=data.get("simulation_accuracy", 0),
                metadata=data.get("metadata", {}),
            )

            manifest = data.get("manifest", {})
            snap.manifest = SnapshotManifest(
                integrity_hash=manifest.get("integrity_hash", ""),
                signature=manifest.get("signature"),
                signing_key_id=manifest.get("signing_key_id"),
                encrypted=manifest.get("encrypted", False),
                encryption_algorithm=manifest.get("encryption_algorithm"),
                size_bytes=manifest.get("size_bytes", 0),
                compatible_releases=manifest.get("compatible_releases", [">=1.0.0"]),
                required_migration=manifest.get("required_migration"),
            )

            self.snapshots[snap.snapshot_id] = snap
            node = LineageNode(
                snapshot_id=snap.snapshot_id,
                creation_reason="import",
                timestamp=snap.creation_date,
            )
            self.nodes[snap.snapshot_id] = node

            log.info("Snapshot imported: %s (%s)", snap.snapshot_id, snap.name)
            return True, snap

        except Exception as e:
            log.exception("Import failed: %s", e)
            return False, None

    def get_lineage_tree(self) -> Dict[str, Any]:
        nodes_data = []
        for nid, node in self.nodes.items():
            snap = self.snapshots.get(nid)
            nodes_data.append({
                "snapshot_id": nid,
                "name": snap.name if snap else "",
                "snap_type": snap.snap_type.value if snap else "unknown",
                "parent": node.parent,
                "children": node.children,
                "creation_reason": node.creation_reason,
                "knowledge_growth": node.knowledge_growth,
                "understanding_growth": node.understanding_growth,
                "experience_count": node.experience_count,
                "avg_understanding": node.avg_understanding,
                "timestamp": node.timestamp,
                "fitness": snap.cognitive_fitness.get("overall", 0) if snap else 0,
            })

        return {
            "lineage_id": self.lineage_id,
            "birth_type": self.birth_type.value,
            "root_snapshot_id": self.root_snapshot_id,
            "active_snapshot_id": self.active_snapshot_id,
            "total_snapshots": len(self.snapshots),
            "total_nodes": len(self.nodes),
            "nodes": nodes_data,
            "node_count": len(nodes_data),
        }

    def get_timeline(self) -> List[Dict[str, Any]]:
        timeline = []
        for snap_id, snap in sorted(self.snapshots.items(), key=lambda x: x[1].creation_date):
            node = self.nodes.get(snap_id)
            timeline.append({
                "snapshot_id": snap_id,
                "name": snap.name,
                "snap_type": snap.snap_type.value,
                "version": str(snap.version),
                "creation_date": snap.creation_date,
                "birth_reason": snap.birth_reason.value,
                "knowledge_growth": node.knowledge_growth if node else 0,
                "understanding_growth": node.understanding_growth if node else 0,
                "fitness": snap.cognitive_fitness.get("overall", 0),
                "experience_count": node.experience_count if node else 0,
                "parent": node.parent if node else None,
                "children": node.children if node else [],
            })
        return timeline

    def _path_to_root(self, snapshot_id: str) -> List[str]:
        path = []
        current = snapshot_id
        while current:
            path.append(current)
            node = self.nodes.get(current)
            current = node.parent if node else None
        return path

    def _foundation_to_knowledge_state(self, foundation: Dict[str, FoundationDomain]) -> Dict:
        domains_list = []
        total_concepts = 0
        for dname, domain in foundation.items():
            domains_list.append(dname)
            total_concepts += len(domain.concepts)
        return {
            "domains": domains_list,
            "total_domains": len(foundation),
            "total_concepts": total_concepts,
            "timestamp": time.time(),
        }

    def _foundation_to_understanding_state(self, foundation: Dict[str, FoundationDomain]) -> Dict:
        understanding = {}
        for dname, domain in foundation.items():
            if domain.concepts:
                understanding[dname] = round(domain.avg_understanding, 4)
        return understanding

    def _build_initial_world_model(self, foundation: Dict[str, FoundationDomain]) -> Dict:
        entities = {}
        for dname, domain in foundation.items():
            for c in domain.concepts[:5]:
                entities[c.name] = {
                    "domain": dname,
                    "description": c.description[:100],
                    "confidence": c.confidence,
                }
        return {
            "entities": entities,
            "entity_count": len(entities),
            "timestamp": time.time(),
        }

    def _default_values(self) -> List[str]:
        return [
            "truth_seeking",
            "coherence_maintenance",
            "epistemic_humility",
            "continuous_learning",
            "intellectual_integrity",
        ]

    def _default_ethics(self) -> Dict:
        return {
            "principles": ["non_maleficence", "beneficence", "autonomy", "justice"],
            "bias_awareness": True,
            "transparency": True,
            "accountability": True,
        }

    def _enterprise_goals(self) -> List[Dict]:
        return [
            {"goal": "operational_efficiency", "priority": 0.9, "status": "active"},
            {"goal": "knowledge_management", "priority": 0.8, "status": "active"},
            {"goal": "decision_support", "priority": 0.7, "status": "active"},
            {"goal": "continuous_improvement", "priority": 0.6, "status": "active"},
        ]

    def _default_description(self, snap_type: SnapshotType) -> str:
        descriptions = {
            SnapshotType.EMPTY: "Empty cognitive state with genome and metacognition only",
            SnapshotType.FOUNDATION: "Foundation knowledge across all domains with basic understanding",
            SnapshotType.SCHOLAR: "Consolidated general culture with mid-high understanding and initial cognitive strategies",
            SnapshotType.DOMAIN_EXPERT: "Specialized domain expertise with deep ontologies and causal models",
            SnapshotType.ENTERPRISE: "Full enterprise-ready cognitive state with organization packs and business goals",
            SnapshotType.PERSONAL: "Personal cognitive evolution snapshot",
        }
        return descriptions.get(snap_type, "Cognitive snapshot")

    def _has_conflict(self, a: EnhancedCognitiveSnapshot, b: EnhancedCognitiveSnapshot, domain: str) -> bool:
        a_und = a.understanding_state.get(domain, 0)
        b_und = b.understanding_state.get(domain, 0)
        return abs(a_und - b_und) > 0.3

    def _merge_dicts(self, a: Dict, b: Dict) -> Dict:
        result = dict(a)
        for k, v in b.items():
            if k not in result:
                result[k] = v
            elif isinstance(v, dict) and isinstance(result.get(k), dict):
                result[k] = self._merge_dicts(result[k], v)
            elif isinstance(v, list) and isinstance(result.get(k), list):
                merged = list(set(result[k] + v))
                result[k] = merged
            else:
                result[k] = v
        return result

    def record_learning_event(self, event: str) -> None:
        self.major_learning_events.append(event)
        if len(self.major_learning_events) > 100:
            self.major_learning_events = self.major_learning_events[-50:]

    def record_identity_change(self, change: str) -> None:
        self.identity_change_log.append(change)
        if len(self.identity_change_log) > 100:
            self.identity_change_log = self.identity_change_log[-50:]

    def load_state(self, data: Dict[str, Any]) -> None:
        self.lineage_id = data.get("lineage_id", self.lineage_id)
        self.birth_type = SnapshotType(data.get("birth_type", "empty"))
        self.active_snapshot_id = data.get("active_snapshot_id")
        self.root_snapshot_id = data.get("root_snapshot_id")
        self.major_learning_events = data.get("major_learning_events", [])
        self.identity_change_log = data.get("identity_change_log", [])
        self.snapshots.clear()
        self.nodes.clear()
        for sd in data.get("snapshots", []):
            snap = self._snapshot_from_dict(sd)
            if snap:
                self.snapshots[snap.snapshot_id] = snap
        for nd in data.get("nodes", []):
            node = LineageNode(
                snapshot_id=nd["snapshot_id"],
                parent=nd.get("parent"),
                children=nd.get("children", []),
                creation_reason=nd.get("creation_reason", ""),
                major_learning_events=nd.get("major_learning_events", []),
                identity_changes=nd.get("identity_changes", []),
                knowledge_growth=nd.get("knowledge_growth", 0.0),
                understanding_growth=nd.get("understanding_growth", 0.0),
                experience_count=nd.get("experience_count", 0),
                avg_understanding=nd.get("avg_understanding", 0.0),
                timestamp=nd.get("timestamp", 0.0),
            )
            self.nodes[node.snapshot_id] = node
        log.info(
            "Lineage loaded: %s (%d snapshots, %d nodes)",
            self.lineage_id, len(self.snapshots), len(self.nodes),
        )

    def _snapshot_from_dict(self, d: Dict[str, Any]) -> Optional[EnhancedCognitiveSnapshot]:
        try:
            version_data = d.get("version_data", {})
            return EnhancedCognitiveSnapshot(
                snapshot_id=d.get("snapshot_id", ""),
                lineage_id=d.get("lineage_id", ""),
                name=d.get("name", ""),
                description=d.get("description", ""),
                snap_type=SnapshotType(d.get("snap_type", "personal")),
                version=SnapshotVersion(
                    version_data.get("major", 1),
                    version_data.get("minor", 0),
                    version_data.get("patch", 0),
                ),
                creation_date=d.get("creation_date", 0.0),
                parent_snapshot=d.get("parent_snapshot"),
                birth_reason=BirthReason(d.get("birth_reason", "cold_start")),
                genome=d.get("genome", {}),
                knowledge_state=d.get("knowledge_state", {}),
                belief_state=d.get("belief_state", {}),
                understanding_state=d.get("understanding_state", {}),
                identity_state=d.get("identity_state", {}),
                world_model=d.get("world_model", {}),
                causal_models=d.get("causal_models", {}),
                memory_index=d.get("memory_index", {}),
                goals=d.get("goals", []),
                values=d.get("values", []),
                ethics=d.get("ethics", {}),
                cognitive_fitness=d.get("cognitive_fitness", {}),
                prediction_accuracy=d.get("prediction_accuracy", 0.0),
                simulation_accuracy=d.get("simulation_accuracy", 0.0),
                metadata=d.get("metadata", {}),
            )
        except Exception as e:
            log.warning("Failed to deserialize snapshot: %s", e)
            return None

    def get_state(self) -> Dict[str, Any]:
        return {
            "lineage_id": self.lineage_id,
            "birth_type": self.birth_type.value,
            "active_snapshot_id": self.active_snapshot_id,
            "root_snapshot_id": self.root_snapshot_id,
            "total_snapshots": len(self.snapshots),
            "total_nodes": len(self.nodes),
            "snapshots": [s.to_dict() for s in self.snapshots.values()],
            "nodes": [nd.to_dict() for nd in self.nodes.values()],
            "major_learning_events": self.major_learning_events[-50:],
            "identity_change_log": self.identity_change_log[-50:],
        }
