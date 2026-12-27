from __future__ import annotations
import difflib
import hashlib
import numpy as np
from .base_network import BaseNetwork, NetworkOutput
from ..models.experience import Experience, IntentType


class LanguageNetwork(BaseNetwork):

    def __init__(self, n_dims: int = 64):
        super().__init__("language_network", n_dims)
        self.vocabulary: dict[str, list[float]] = {}
        self.max_vocab: int = 5000

    def forward(self, workspace, objects, graph, memory, experience: Experience) -> NetworkOutput:
        output = NetworkOutput()
        raw = experience.raw_input.strip()
        if not raw:
            return output

        tokens = raw.split()
        embedding = self._embed(tokens)

        intent = self._detect_intent(raw, tokens)
        output.metadata["intent"] = intent.value
        output.metadata["embedding"] = embedding
        output.metadata["tokens"] = tokens
        output.metadata["token_count"] = len(tokens)

        for token in tokens:
            clean = token.strip(".,!?;:()[]{}").lower()
            if clean and clean not in self.vocabulary and len(self.vocabulary) < self.max_vocab:
                vec = self._token_embedding(clean)
                self.vocabulary[clean] = vec
                output.add_proposal(
                    "new_token",
                    clean,
                    {"vector": vec, "token": clean},
                    confidence=0.5,
                    source=self.name,
                )

        for token in tokens:
            clean = token.strip(".,!?;:()[]{}").lower()
            if clean and len(clean) >= 3:
                existing = graph.find_by_label(clean, exact=True)
                if existing:
                    output.activations[existing[0].object_id] = min(
                        1.0, output.activations.get(existing[0].object_id, 0) + 0.3
                    )

        return output

    def _embed(self, tokens: list[str]) -> list[float]:
        if not tokens:
            return [0.0] * self.n_dims
        vec = np.zeros(self.n_dims)
        for i, token in enumerate(tokens):
            token_vec = self._token_embedding(token)
            weight = 1.0 + 0.5 * (i / max(len(tokens), 1))
            vec += np.array(token_vec) * weight
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec = vec / norm
        return vec.tolist()

    def _token_embedding(self, token: str) -> list[float]:
        h = hashlib.md5(token.encode()).digest()
        return [((h[i % 16] / 255.0) * 2 - 1) for i in range(self.n_dims)]

    def _detect_intent(self, text: str, tokens: list[str]) -> IntentType:
        text_lower = text.lower()
        if any(w in text_lower for w in ["why", "how", "what", "perché", "come", "cosa", "qual"]):
            return IntentType.INFORMATIONAL
        if any(w in text_lower for w in ["analyze", "analizza", "compare", "confronta", "difference", "differenza"]):
            return IntentType.ANALYTICAL
        if any(w in text_lower for w in ["create", "crea", "generate", "genera", "imagine", "immagina", "write", "scrivi"]):
            return IntentType.CREATIVE
        if any(w in text_lower for w in ["if", "se", "what if", "cosa succede", "simulate", "simula"]):
            return IntentType.SIMULATION
        if any(w in text_lower for w in ["teach", "insegna", "learn", "impara", "remember", "ricorda"]):
            return IntentType.LEARNING
        if any(w in text_lower for w in ["wrong", "sbagliato", "error", "errore", "correct", "correggi"]):
            return IntentType.CORRECTION
        if any(w in text_lower for w in ["/reflect", "/explain", "/teach"]):
            return IntentType.METACOGNITIVE
        return IntentType.INFORMATIONAL

    def analyze(self, text: str):
        if not text:
            return [], []
        tokens: list[str] = []
        for token in str(text).split():
            clean = token.strip(".,!?;:()[]'\"«»").lower()
            if clean:
                tokens.append(clean)
        entities = [
            {"token": t, "type": "word", "embedding": self._token_embedding(t)}
            for t in tokens
        ]
        return tokens, entities

    def similarity(self, a: str, b: str) -> float:
        if not a or not b:
            return 0.0
        a_l = str(a).strip().lower()
        b_l = str(b).strip().lower()
        if a_l == b_l:
            return 1.0
        return difflib.SequenceMatcher(None, a_l, b_l).ratio()
