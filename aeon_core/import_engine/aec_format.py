from __future__ import annotations

import hashlib
import json
import os
import time
import zipfile
from dataclasses import dataclass, field
from io import BytesIO
from typing import Any, Dict, List, Optional

from .cognitive_event import CognitiveEvent
from .cognitive_event_types import (
    AttentionEventType,  DriveEventType,  ErrorEventType,
    EvolutionEventType,  IdentityEventType,  LearningEventType,
    MemoryEventType,  PerceptionEventType,  ReasoningEventType,
    SimulationEventType,  UnderstandingEventType,
)
from .evolution_report import EvolutionReport


@dataclass
class AECManifest:
    package_name: str = ""
    version: str = "1.0.0"
    author: str = ""
    language: str = ""
    event_count: int = 0
    concept_count: int = 0
    relation_count: int = 0
    checksum: str = ""
    aeon_compatibility: str = ">=1.2.0"
    created: str = ""

    def to_dict(self) -> dict:
        return {
            "package_name": self.package_name,
            "version": self.version,
            "author": self.author,
            "language": self.language,
            "event_count": self.event_count,
            "concept_count": self.concept_count,
            "relation_count": self.relation_count,
            "checksum": self.checksum,
            "aeon_compatibility": self.aeon_compatibility,
            "created": self.created,
        }

    @classmethod
    def from_dict(cls, data: dict) -> AECManifest:
        return cls(
            package_name=data.get("package_name", ""),
            version=data.get("version", "1.0.0"),
            author=data.get("author", ""),
            language=data.get("language", ""),
            event_count=data.get("event_count", 0),
            concept_count=data.get("concept_count", 0),
            relation_count=data.get("relation_count", 0),
            checksum=data.get("checksum", ""),
            aeon_compatibility=data.get("aeon_compatibility", ">=1.2.0"),
            created=data.get("created", ""),
        )


@dataclass
class AECContent:
    manifest: AECManifest = field(default_factory=AECManifest)
    events: List[CognitiveEvent] = field(default_factory=list)
    ontology: Dict[str, Any] = field(default_factory=dict)
    graph: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    attachments: Dict[str, bytes] = field(default_factory=dict)


class AECFormat:
    MANIFEST_FILE = "manifest.json"
    EVENTS_FILE = "events.json"
    ONTOLOGY_FILE = "ontology.json"
    GRAPH_FILE = "graph.json"
    METADATA_FILE = "metadata.json"
    ATTACHMENTS_DIR = "attachments/"

    @classmethod
    def create(cls, events: List[CognitiveEvent],
               ontology: Optional[Dict[str, Any]] = None,
               graph: Optional[Dict[str, Any]] = None,
               metadata: Optional[Dict[str, Any]] = None,
               package_name: str = "",
               author: str = "",
               language: str = "") -> AECContent:
        if ontology is None:
            ontology = {}
        if graph is None:
            graph = {}
        if metadata is None:
            metadata = {}

        all_concepts: set = set()
        all_relations: set = set()
        for event in events:
            for c in event.concepts:
                all_concepts.add(c)
            for r in event.relations:
                all_relations.add(f"{r.subject}:{r.predicate}:{r.object}")

        manifest = AECManifest(
            package_name=package_name,
            author=author,
            language=language,
            event_count=len(events),
            concept_count=len(all_concepts),
            relation_count=len(all_relations),
            created=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        )

        return AECContent(
            manifest=manifest,
            events=events,
            ontology=ontology,
            graph=graph,
            metadata=metadata,
        )

    @classmethod
    def compute_checksum(cls, content: AECContent) -> str:
        data = json.dumps({
            "events": [e.to_dict() for e in content.events],
            "ontology": content.ontology,
            "graph": content.graph,
            "metadata": content.metadata,
        }, sort_keys=True)
        return hashlib.sha256(data.encode()).hexdigest()[:16]

    @classmethod
    def pack(cls, content: AECContent, output_path: str) -> str:
        content.manifest.checksum = cls.compute_checksum(content)

        buffer = BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(cls.MANIFEST_FILE, json.dumps(content.manifest.to_dict(), indent=2))
            zf.writestr(cls.EVENTS_FILE, json.dumps(
                [e.to_dict() for e in content.events], indent=2,
            ))
            zf.writestr(cls.ONTOLOGY_FILE, json.dumps(content.ontology, indent=2))
            zf.writestr(cls.GRAPH_FILE, json.dumps(content.graph, indent=2))
            zf.writestr(cls.METADATA_FILE, json.dumps(content.metadata, indent=2))

            for name, data in content.attachments.items():
                zf.writestr(f"{cls.ATTACHMENTS_DIR}{name}", data)

        output_path = output_path if output_path.endswith(".aec") else f"{output_path}.aec"
        with open(output_path, "wb") as f:
            f.write(buffer.getvalue())

        return output_path

    @classmethod
    def unpack(cls, filepath: str) -> AECContent:
        content = AECContent()

        with zipfile.ZipFile(filepath, "r") as zf:
            if cls.MANIFEST_FILE in zf.namelist():
                manifest_data = json.loads(zf.read(cls.MANIFEST_FILE))
                content.manifest = AECManifest.from_dict(manifest_data)

            if cls.EVENTS_FILE in zf.namelist():
                events_data = json.loads(zf.read(cls.EVENTS_FILE))
                content.events = [CognitiveEvent.from_dict(e) for e in events_data]

            if cls.ONTOLOGY_FILE in zf.namelist():
                content.ontology = json.loads(zf.read(cls.ONTOLOGY_FILE))

            if cls.GRAPH_FILE in zf.namelist():
                content.graph = json.loads(zf.read(cls.GRAPH_FILE))

            if cls.METADATA_FILE in zf.namelist():
                content.metadata = json.loads(zf.read(cls.METADATA_FILE))

            for name in zf.namelist():
                if name.startswith(cls.ATTACHMENTS_DIR) and not name.endswith("/"):
                    rel_name = name[len(cls.ATTACHMENTS_DIR):]
                    content.attachments[rel_name] = zf.read(name)

        return content

    @classmethod
    def can_parse(cls, path: str) -> bool:
        return path.lower().endswith(".aec") and zipfile.is_zipfile(path)
