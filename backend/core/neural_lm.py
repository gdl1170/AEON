from __future__ import annotations

import re
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

import numpy as np

from core.cognitive_engine import CognitiveEngine
from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem
from models.state import QuestionAnalysis

if TYPE_CHECKING:
    from models.neuron import Neuron

_ITALIAN_WORDS = {
    "che", "cosa", "come", "quando", "dove", "perche", "perché", "chi",
    "un", "una", "uno", "il", "la", "le", "gli", "lo", "i",
    "degli", "delle", "dei", "del", "della", "dello",
    "sono", "è", "sei", "siamo", "siete",
    "ho", "hai", "ha", "abbiamo", "avete", "hanno",
    "non", "mi", "ti", "si", "ci", "vi",
    "questo", "questa", "questi", "queste",
    "tuo", "tua", "tuoi", "tue", "mio", "mia", "miei", "mie",
    "piu", "più", "molto", "tanto", "poco",
    "fare", "fai", "fanno", "faccio", "facciamo",
    "dire", "dice", "dicono", "detto",
    "stare", "sta", "stanno", "stiamo",
    "essere", "avere", "potere", "volere", "dovere",
    "sapere", "capire", "chiedere", "rispondere",
    "grazie", "ciao", "salve", "buongiorno", "buonasera",
    "oggi", "domani", "ieri", "ora", "adesso",
    "sempre", "mai", "anche", "ancora", "gia", "già",
    "bene", "male", "molto", "tanto", "troppo",
    "certo", "forse", "magari", "probabilmente",
    "intelligenza", "artificiale", "macchina", "apprendimento",
    "rete", "neurale", "computer", "dati", "informazione",
    "linguaggio", "programmazione", "software", "hardware",
    "matematica", "scienza", "tecnologia", "fisica", "biologia",
    "mondo", "vita", "tempo", "persona", "uomo", "donna",
    "libro", "storia", "lavoro", "studio", "scuola",
    "italia", "italiano", "italiana", "italiani",
}

_FALLBACK_PHRASES = [
    "don't have information", "Upload files or scan web",
    "Carica file o esegui una scansione web",
    "Non ho informazioni", "non ho informazioni",
    "I'm learning from every interaction",
    "generic knowledge base",
    "Ho ancora molto da imparare",
    "I still have much to learn",
]

_TEMPLATE_PHRASES = [
    "mostrano risultati promettenti secondo",
    "show promising results according to",
    "Recenti sviluppi in",
    "Recent developments in",
]

_RESPONSE_PREFIXES = [
    "I found relevant information:",
    "Ecco cosa ho trovato in merito:",
    "In base alle mie conoscenze:",
    "Ho trovato queste informazioni:",
    "Sulla base dei miei dati:",
    "Rispondo alla tua domanda:",
    "Based on my sources:",
    "I'm analyzing this through my neural network:",
]

_NOISE_PATTERNS = [
    re.compile(r'^\d{1,3}\s+(§\s*)?\d+(\.\d+)*\s'),  # "1 § 2.3.4"
    re.compile(r'^\d{1,2}:\d{2}\s'),  # "12:30"
    re.compile(r'^[A-Z][a-z]+\s+\d{1,2},\s+\d{4}'),  # "July 11, 2026"
    re.compile(r'^(pag\.|p\.|page|vol\.|vol|ISBN|issn|doi)\s', re.I),
    re.compile(r'^©\s|^Copyright\s', re.I),
    re.compile(r'^www\.|^http', re.I),
    re.compile(r'^\d{4}\s+il\s+|^\d{4}\s+Edizione|^\d{4}\s+—'),
    re.compile(r'^Tutti i diritti|^All rights reserved|^Printed in', re.I),
    re.compile(r'^[•\-]\s*(il|la|le|gli|lo|un|una|the|a|an)\s', re.I),
]

def _is_noise(text: str) -> bool:
    for p in _NOISE_PATTERNS:
        if p.match(text.strip()):
            return True
    words = text.strip().split()
    if len(words) <= 2:
        return True
    upper = sum(1 for w in words if w and w[0].isupper())
    if len(words) >= 4 and upper / len(words) > 0.8:
        return True
    colon_count = text.count(':') + text.count(';')
    if colon_count >= 3 and len(words) < 10:
        return True
    return False

def _is_dictionary_entry(text: str) -> bool:
    text_lower = text.lower().strip()
    patterns = [
        re.compile(r'^\w+ n\.m\.|^\w+ n\.f\.|^\w+ v\.\s|^\w+ agg\.|^\w+ avv\.|^\w+ pron\.'),
        re.compile(r'^\w+\s+\w+\.\s+(pl\.|m\.|f\.)\s'),
        re.compile(r'^[a-zèéìòù]+\s+(n|v|agg|avv|pron|prep|cong)\s'),
        re.compile(r'SIN\.|CONTR\.|PROV\.'),
    ]
    return any(p.search(text_lower) for p in patterns)

def _score_answer_quality(text: str, question_words: set) -> float:
    words = text.split()
    if len(words) < 5 or len(words) > 200:
        return 0.3
    if not text[-1] in '.!?':
        return 0.2
    lower = text.lower()
    q_match = sum(1 for w in question_words if w in lower)
    q_score = min(1.0, q_match / max(len(question_words), 1) * 2)
    alpha_ratio = sum(1 for c in text if c.isalpha()) / max(len(text), 1)
    if alpha_ratio < 0.6:
        return 0.1
    return 0.3 + q_score * 0.5 + alpha_ratio * 0.2


def _is_italian(text: str) -> bool:
    words = set(re.sub(r"[^a-zA-Zàèéìòù']", " ", text.lower()).split())
    matches = len(words & _ITALIAN_WORDS)
    return matches >= 2 and matches / max(len(words), 1) > 0.15


def _word_overlap(a: str, b: str) -> float:
    wa = set(a.lower().split())
    wb = set(b.lower().split())
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / max(len(wa | wb), 1)


def _is_binary(text: str) -> bool:
    if not text:
        return True
    control_chars = 0
    for c in text:
        o = ord(c)
        if o < 9 or (13 < o < 32):
            control_chars += 1
    return control_chars / max(len(text), 1) > 0.10


def _clean_item(text: str) -> str:
    text = text.strip()
    if not text:
        return ""
    for prefix in _RESPONSE_PREFIXES:
        if text.startswith(prefix):
            text = text[len(prefix):].strip()
    text = re.sub(r"^[A-Z][a-zA-Z]*(-[A-Z][a-zA-Z]*)?:\s*", "", text)
    text = re.sub(r"^[A-Za-z][a-zA-Z\s]*[-–—]\s*[A-Z][a-zA-Z]+:\s*", "", text)
    for phrase in _FALLBACK_PHRASES:
        if phrase in text:
            return ""
    for phrase in _TEMPLATE_PHRASES:
        if phrase in text:
            return ""
    return text.strip()


def _extract_keywords(text: str, top_n: int = 3) -> List[str]:
    """Extract significant words from text for bolding in output."""
    stop = {"the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
            "have", "has", "had", "do", "does", "did", "will", "would", "could",
            "should", "may", "might", "shall", "can", "need", "must",
            "in", "on", "at", "to", "for", "of", "with", "by", "from", "as",
            "and", "or", "but", "not", "no", "if", "then", "than", "that",
            "this", "these", "those", "it", "its", "they", "them", "their",
            "he", "she", "we", "you", "i", "me", "my", "our", "your",
            "il", "la", "le", "lo", "gli", "un", "una", "di", "da", "in",
            "con", "su", "per", "tra", "fra", "che", "non", "si", "ci",
            "è", "sono", "ha", "ho", "del", "della", "dei", "degli", "delle",
            "al", "alla", "ai", "alle", "nel", "nella", "nei", "nelle",
            "e", "o", "ma", "se", "come", "anche", "più", "molto"}
    words = re.findall(r'[a-zA-ZàèéìòùÀÈÉÌÒÙ]{4,}', text.lower())
    freq: Dict[str, int] = {}
    for w in words:
        if w not in stop:
            freq[w] = freq.get(w, 0) + 1
    ranked = sorted(freq.items(), key=lambda x: (-x[1], -len(x[0])))
    return [w for w, _ in ranked[:top_n]]


class NeuralLM:
    def __init__(self, engine: CognitiveEngine) -> None:
        self.engine = engine

    def generate(self, question: QuestionAnalysis,
                 activated_ids: List[str],
                 memory: EvolutionaryMemory | None = None,
                 max_tokens: int = 300,
                 conversation_context: Optional[List[Dict]] = None) -> str:
        if memory is None:
            return self._fallback(question, memory, activated_ids, conversation_context)

        neurons = self.engine.neurons
        if not neurons:
            return self._fallback(question, memory, activated_ids, conversation_context)

        is_it = _is_italian(question.content)
        q_words = set(re.sub(r'[^\w\s]', '', question.content.lower()).split())

        active_ids = activated_ids or list(neurons.keys())[:8]
        nids = [nid for nid in active_ids if nid in neurons]
        if not nids:
            return self._fallback(question, memory, activated_ids, conversation_context)

        q_norm = np.linalg.norm(question.embedding)
        states = np.array([neurons[nid].internal_state for nid in nids])
        state_norms = np.linalg.norm(states, axis=1)
        sims = np.dot(states, question.embedding) / (q_norm * state_norms + 1e-8)

        total_act = max(1, sum(n.activation_count for n in neurons.values()))
        active_scores: Dict[str, float] = {}
        active_confidence = 0.0

        for i, nid in enumerate(nids):
            neuron = neurons[nid]
            utility = neuron.compute_utility()
            boost = 1.0 + 0.3 * neuron.activation_count / total_act
            score = max(0, float(sims[i])) * neuron.confidence * neuron.weight * boost * utility
            active_scores[nid] = score
            active_confidence += score * neuron.confidence

        active_confidence = active_confidence / max(1, sum(active_scores.values()))

        raw_items = self._get_raw_knowledge(question, memory)
        if not raw_items:
            return self._fallback(question, memory, activated_ids, conversation_context)

        scored = self._score_items(raw_items, neurons, active_scores, q_words)
        if not scored:
            return self._fallback(question, memory, activated_ids, conversation_context)

        text = self._build_response(scored, is_it, active_confidence,
                                    max_tokens, question, conversation_context)
        if not text:
            return self._fallback(question, memory, activated_ids, conversation_context)

        return text

    def _get_raw_knowledge(self, question: QuestionAnalysis,
                           memory: EvolutionaryMemory) -> List[KnowledgeItem]:
        items = memory.retrieve(question.embedding, top_k=8)
        results: List[KnowledgeItem] = []
        _seen_keys: set = set()
        _seen_texts: set = set()

        for item in items:
            content = item.content.strip() if item.content else ""
            if not content or len(content) < 10:
                continue
            if _is_binary(content):
                continue
            if content.startswith("New pattern from:"):
                continue

            text = content
            if content.startswith("Q:") and "A:" in content:
                parts = content.split("A:", 1)
                if len(parts) > 1:
                    text = parts[1].strip()

            for prefix in _RESPONSE_PREFIXES:
                if text.startswith(prefix):
                    text = text[len(prefix):].strip()
                    break

            text = _clean_item(text)
            if not text or len(text) < 10:
                continue
            if any(p in text for p in _RESPONSE_PREFIXES):
                continue
            if any(p in text for p in _FALLBACK_PHRASES):
                continue
            if "I'm learning from every interaction" in text:
                continue
            if text.startswith("[neural:") or text.startswith("["):
                continue
            if any(_word_overlap(text, o) > 0.70 for o in _seen_texts):
                continue
            key = text[:80]
            if key in _seen_keys:
                continue
            _seen_keys.add(key)
            _seen_texts.add(text)

            fake_item = KnowledgeItem(
                id=item.id,
                content=text,
                embedding=item.embedding,
                confidence=item.confidence,
                creation_time=item.creation_time,
                last_access=item.last_access,
                access_count=item.access_count,
                source=item.source,
                verified=item.verified,
            )
            results.append(fake_item)

        return results

    def _score_items(self, items: List[KnowledgeItem],
                     neurons: Dict[str, 'Neuron'],
                     active_scores: Dict[str, float],
                     q_words: set = None) -> List:
        known = []
        total_active = sum(active_scores.values()) or 1
        q_words = q_words or set()

        conn_bonus = 0.0
        if active_scores:
            bonus = 0.0
            for nid in active_scores:
                neuron = neurons.get(nid)
                if neuron is None:
                    continue
                for conn in neuron.connections:
                    if conn.target_id in active_scores:
                        bonus += conn.weight * conn.strength
            conn_bonus = bonus * 0.05

        active_nids = [nid for nid in active_scores if nid in neurons]
        active_states = np.array([neurons[nid].internal_state for nid in active_nids])
        active_state_norms = np.linalg.norm(active_states, axis=1)
        active_weights = np.array([active_scores[nid] for nid in active_nids])

        for item in items:
            content = _clean_item(item.content)
            if not content or len(content) < 5 or len(content) > 500:
                continue
            if _is_binary(content) or _is_noise(content) or _is_dictionary_entry(content):
                continue

            item_emb = item.embedding
            item_norm = np.linalg.norm(item_emb)
            if item_norm < 1e-8:
                continue

            sims = np.dot(active_states, item_emb) / (item_norm * active_state_norms + 1e-8)
            neural_score = float(np.sum(np.maximum(sims, 0) * active_weights)) / max(total_active, 1)
            quality = _score_answer_quality(content, q_words)

            final_score = (item.confidence * 0.1 +
                          neural_score * 0.35 +
                          quality * 0.35 +
                          conn_bonus * 0.1 +
                          (0.1 if item.verified else 0.0))
            final_score *= (1.0 + 0.05 * min(item.access_count, 10))

            if final_score > 0.05:
                known.append((content, final_score, item.confidence))

        known.sort(key=lambda x: -x[1])
        return known[:8]

    # ------------------------------------------------------------------
    # Topic clustering: group scored items by semantic similarity
    # ------------------------------------------------------------------
    def _cluster_items(self, items: List[Tuple[str, float, float]]) -> List[List[Tuple[str, float, float]]]:
        if not items:
            return []
        clusters: List[List[Tuple[str, float, float]]] = [[items[0]]]
        for item in items[1:]:
            text = item[0].lower().split()
            placed = False
            for cluster in clusters:
                rep = cluster[0][0].lower().split()
                overlap = len(set(text) & set(rep)) / max(len(set(text) | set(rep)), 1)
                if overlap > 0.2:
                    cluster.append(item)
                    placed = True
                    break
            if not placed:
                clusters.append([item])
        return clusters

    # ------------------------------------------------------------------
    # Main response builder — structured markdown output
    # ------------------------------------------------------------------
    def _build_response(self, known: list, is_italian: bool,
                        active_confidence: float, max_tokens: int,
                        question: QuestionAnalysis,
                        conversation_context: Optional[List[Dict]] = None) -> str:
        if not known:
            return ""

        q_keywords = _extract_keywords(question.content, top_n=3)
        clusters = self._cluster_items(known)
        sections = []

        for ci, cluster in enumerate(clusters[:4]):
            best = max(cluster, key=lambda x: x[1])
            text = self._bold_keywords(best[0], q_keywords)

            if is_italian and active_confidence < 0.4:
                text = f"Dalle informazioni disponibili: {text[0].lower() + text[1:] if text else text}"
            elif not is_italian and active_confidence < 0.4:
                text = f"Based on available information: {text[0].lower() + text[1:] if text else text}"

            sections.append(f"{text}")

        response = "\n\n".join(sections)
        n_neurons = len(self.engine.neurons) or 732

        if is_italian:
            response += (
                f"\n\n---\n*Rete neurale: {n_neurons} neuroni, "
                f"{sum(len(c) for c in clusters)} fonti. "
                f"{'Confidenza alta.' if active_confidence > 0.6 else 'Confidenza media.' if active_confidence > 0.3 else 'Confidenza bassa — verifica con fonti esterne.'}*"
            )
        else:
            response += (
                f"\n\n---\n*Neural network: {n_neurons} neurons, "
                f"{sum(len(c) for c in clusters)} sources. "
                f"{'High confidence.' if active_confidence > 0.6 else 'Medium confidence.' if active_confidence > 0.3 else 'Low confidence — verify with external sources.'}*"
            )

        max_chars = max_tokens * 5
        if len(response) > max_chars:
            truncated = response[:max_chars]
            last_period = truncated.rfind('.')
            response = (truncated[:last_period + 1] if last_period > max_chars * 0.5
                        else truncated.rstrip() + '...')
        return response.strip()

    def _generate_section_label(self, text: str, is_italian: bool, index: int) -> str:
        stop = {"the", "a", "an", "is", "are", "was", "in", "on", "at", "to",
                "for", "of", "with", "and", "or", "il", "la", "le", "di", "da",
                "un", "una", "che", "è", "per", "con", "su", "del", "della"}
        words = text.split()
        significant = [w.strip('.,!?;:•*') for w in words if w.lower().strip('.,!?;:•*') not in stop and len(w) > 2]
        if significant:
            label = " ".join(significant[:4])
            return label[0].upper() + label[1:] if label else f"Sezione {index + 1}"
        if is_italian:
            return f"Punto {index + 1}"
        return f"Section {index + 1}"

    def _bold_keywords(self, text: str, keywords: List[str]) -> str:
        """Bold significant keywords in the text for emphasis."""
        if not keywords:
            return text
        for kw in keywords[:2]:
            # Only bold the first occurrence, case-insensitive
            pattern = re.compile(re.escape(kw), re.IGNORECASE)
            match = pattern.search(text)
            if match:
                original = match.group()
                # Don't double-bold
                start = match.start()
                if start >= 2 and text[start-2:start] == '**':
                    continue
                text = text[:start] + f"**{original}**" + text[start + len(original):]
        return text

    def _fallback(self, question: QuestionAnalysis,
                  memory: EvolutionaryMemory | None = None,
                  activated_ids: Optional[List[str]] = None,
                  conversation_context: Optional[List[Dict]] = None) -> str:
        is_it = _is_italian(question.content)

        # First: try memory retrieval (existing logic, improved)
        if memory:
            items = memory.retrieve(question.embedding, top_k=5)
            known = []
            for item in items:
                content = item.content.strip() if item.content else ""
                if len(content) < 5:
                    continue
                if _is_binary(content):
                    continue
                if content.startswith("New pattern from:"):
                    continue
                if any(p in content for p in _FALLBACK_PHRASES):
                    continue
                if "I'm learning from every interaction" in content:
                    continue
                if content.startswith("Q:") and "A:" in content:
                    parts = content.split("A:", 1)
                    if len(parts) > 1:
                        content = parts[1].strip()
                for prefix in _RESPONSE_PREFIXES:
                    if content.startswith(prefix):
                        content = content[len(prefix):].strip()
                        break
                known.append(content)
            if known:
                _seen_texts: set = set()
                _seen_keys: set = set()
                parts = []
                for k in known:
                    if any(_word_overlap(k, o) > 0.70 for o in _seen_texts):
                        continue
                    key = k[:80]
                    if key in _seen_keys:
                        continue
                    _seen_keys.add(key)
                    _seen_texts.add(k)
                    parts.append(k)
                if parts:
                    text = " ".join(parts[:5])
                    text = _clean_item(text)
                    if text:
                        # Capitalize and format properly
                        text = text[0].upper() + text[1:] if len(text) > 1 else text
                        if not text.endswith(('.', '!', '?')):
                            text += '.'
                        return text

        # Second: try to generate a reasoning response from active neurons
        neurons = self.engine.neurons
        if activated_ids and neurons:
            active_neurons = [neurons[nid] for nid in activated_ids[:5]
                              if nid in neurons]
            if active_neurons:
                avg_confidence = np.mean([n.confidence for n in active_neurons])
                n_active = len(active_neurons)
                total_connections = sum(len(n.connections) for n in active_neurons)

                q_keywords = _extract_keywords(question.content, top_n=3)
                topic = " ".join(q_keywords) if q_keywords else question.content[:40]

                if is_it:
                    return (
                        f"La mia rete neurale ha elaborato la domanda su **{topic}** "
                        f"attivando {n_active} neuroni (confidenza media: {avg_confidence:.0%}, "
                        f"{total_connections} connessioni attive), ma non ho ancora "
                        f"accumulato conoscenza sufficiente su questo argomento.\n\n"
                        f"**Come posso imparare:**\n"
                        f"• Carica documenti pertinenti (PDF, DOCX, TXT)\n"
                        f"• Esegui una scansione web sull'argomento\n"
                        f"• Continua a fare domande — ogni interazione rafforza la rete"
                    )
                else:
                    return (
                        f"My neural network processed your question about **{topic}** "
                        f"by activating {n_active} neurons (avg confidence: {avg_confidence:.0%}, "
                        f"{total_connections} active connections), but I haven't accumulated "
                        f"enough knowledge on this topic yet.\n\n"
                        f"**How to help me learn:**\n"
                        f"• Upload relevant documents (PDF, DOCX, TXT)\n"
                        f"• Run a web scan on this topic\n"
                        f"• Keep asking questions — each interaction strengthens the network"
                    )

        # Final fallback with context awareness
        if conversation_context and len(conversation_context) > 0:
            if is_it:
                return (
                    "Non ho ancora informazioni su questo argomento specifico. "
                    "Prova a caricare documenti o eseguire una scansione web per "
                    "arricchire la mia conoscenza."
                )
            return (
                "I don't have information on this specific topic yet. "
                "Try uploading documents or running a web scan to enrich my knowledge base."
            )

        if is_it:
            return (
                "Non ho informazioni su questo argomento. "
                "Carica file o esegui una scansione web per aggiungere conoscenza."
            )
        return (
            "I don't have information about this topic. "
            "Upload files or scan web sources to add knowledge."
        )
