from __future__ import annotations

import gzip
import json
import logging
from typing import Any, Dict, List, Optional, Tuple

from core.dcf.models import ArtifactType, CognitiveArtifact

log = logging.getLogger("aeon.dcf.serializer")


def serialize_artifact(artifact: CognitiveArtifact, compress: bool = False) -> bytes:
    data = artifact.to_dict()
    raw = json.dumps(data, default=str, ensure_ascii=False).encode("utf-8")
    if compress:
        return gzip.compress(raw)
    return raw


def deserialize_artifact(
    raw: bytes, compressed: bool = False
) -> Optional[CognitiveArtifact]:
    try:
        if compressed:
            raw = gzip.decompress(raw)
        data = json.loads(raw.decode("utf-8"))
        return CognitiveArtifact.from_dict(data)
    except Exception as exc:
        log.warning("Failed to deserialize artifact: %s", exc)
        return None


def serialize_artifact_batch(
    artifacts: List[CognitiveArtifact], compress: bool = True
) -> bytes:
    data = [a.to_dict() for a in artifacts]
    raw = json.dumps(data, default=str, ensure_ascii=False).encode("utf-8")
    if compress:
        return gzip.compress(raw)
    return raw


def deserialize_artifact_batch(
    raw: bytes, compressed: bool = True
) -> List[CognitiveArtifact]:
    try:
        if compressed:
            raw = gzip.decompress(raw)
        data = json.loads(raw.decode("utf-8"))
        return [CognitiveArtifact.from_dict(d) for d in data]
    except Exception as exc:
        log.warning("Failed to deserialize artifact batch: %s", exc)
        return []


def compute_delta(
    current: Dict[str, CognitiveArtifact],
    previous: Dict[str, CognitiveArtifact],
) -> Tuple[List[CognitiveArtifact], List[str]]:
    added_or_updated = []
    removed_ids = []
    prev_keys = set(previous.keys())
    curr_keys = set(current.keys())
    for key in curr_keys - prev_keys:
        added_or_updated.append(current[key])
    for key in prev_keys - curr_keys:
        removed_ids.append(key)
    for key in curr_keys & prev_keys:
        if current[key].version > previous[key].version:
            added_or_updated.append(current[key])
    return added_or_updated, removed_ids


def artifact_size(artifact: CognitiveArtifact) -> int:
    return len(json.dumps(artifact.to_dict(), default=str, ensure_ascii=False))
