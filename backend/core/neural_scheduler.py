from __future__ import annotations

import asyncio
import random
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

from core.error_handling import log_silent_error
from core.local_memory import LocalMemory
from core.neural_message_bus import NeuralMessageBus
from models.neuron import Neuron


@dataclass
class ConsensusVote:
    neuron_id: str
    proposal: str
    confidence: float
    evidence_hash: str


@dataclass
class ConsensusResult:
    accepted: bool
    proposal: str
    agreement: float
    votes: List[ConsensusVote]
    confidence: float


@dataclass
class BroadcastMessage:
    sender_id: str
    content: str
    confidence: float
    timestamp: float
    ttl: int = 3


@dataclass
class ActivationCycle:
    cycle_id: int
    start_time: float
    duration_ms: float
    activated_ids: List[str]
    consensus_reached: bool
    broadcasts_sent: int
    global_error: float
    workers_used: int = 0


class WorkerPool:
    def __init__(self, num_workers: int = 4) -> None:
        self.num_workers = max(2, num_workers)
        self._executor = ThreadPoolExecutor(max_workers=self.num_workers)

    def distribute_neurons(self, neuron_ids: List[str]) -> List[List[str]]:
        if not neuron_ids:
            return []
        chunk_size = max(1, len(neuron_ids) // self.num_workers)
        chunks = []
        for i in range(0, len(neuron_ids), chunk_size):
            chunks.append(neuron_ids[i:i + chunk_size])
        return chunks

    def parallel_update(self, neurons: Dict[str, Neuron],
                        chunks: List[List[str]],
                        update_fn) -> int:
        if not chunks:
            return 0
        futures = []
        for chunk in chunks:
            future = self._executor.submit(self._process_chunk, neurons, chunk, update_fn)
            futures.append(future)
        total = 0
        for f in futures:
            try:
                total += f.result(timeout=5)
            except Exception as exc:
                log_silent_error("neural_scheduler", "internal", exc=exc)
        return total

    def _process_chunk(self, neurons: Dict[str, Neuron],
                        chunk_ids: List[str], update_fn) -> int:
        count = 0
        for nid in chunk_ids:
            neuron = neurons.get(nid)
            if neuron is not None:
                try:
                    update_fn(neuron)
                    count += 1
                except Exception as exc:
                    log_silent_error("neural_scheduler", "internal", exc=exc)
        return count

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False)


class NeuralScheduler:
    def __init__(self, embed_fn: Optional[Callable] = None,
                 consensus_threshold: float = 0.6,
                 num_workers: int = 4,
                 message_bus: Optional[NeuralMessageBus] = None) -> None:
        self.consensus_threshold = consensus_threshold
        self.cycle_count: int = 0
        self.activation_queue: List[str] = []
        self.broadcast_history: List[BroadcastMessage] = []
        self.cycle_history: List[ActivationCycle] = []
        self._embed_fn = embed_fn
        self._local_memories: Dict[str, LocalMemory] = {}
        self._auto_participation: bool = True
        self._worker_pool = WorkerPool(num_workers=num_workers)
        self._message_bus = message_bus

    def register_neuron(self, neuron_id: str) -> None:
        if neuron_id not in self._local_memories:
            self._local_memories[neuron_id] = LocalMemory(neuron_id=neuron_id)

    def get_local_memory(self, neuron_id: str) -> Optional[LocalMemory]:
        return self._local_memories.get(neuron_id)

    def get_all_local_memories(self) -> Dict[str, LocalMemory]:
        return self._local_memories

    def schedule_cycle(self, neurons: Dict[str, Neuron],
                       input_signal: np.ndarray,
                       top_k: int = 15) -> ActivationCycle:
        self.cycle_count += 1
        start = time.time()

        for nid in neurons:
            self.register_neuron(nid)

        candidates: List[Tuple[float, str]] = []
        for nid, neuron in neurons.items():
            sim = float(np.dot(input_signal, neuron.internal_state) / (
                np.linalg.norm(input_signal) * np.linalg.norm(neuron.internal_state) + 1e-8
            ))
            activation_prob = abs(sim) * neuron.confidence * (0.5 + 0.5 * neuron.activity_level)
            if activation_prob > 0.1 or neuron.decide_activation(input_signal):
                utility = neuron.compute_utility()
                curiosity_boost = 1.0 + neuron.curiosity_score * 0.3
                score = activation_prob * utility * curiosity_boost
                candidates.append((score, nid))

        candidates.sort(reverse=True, key=lambda x: x[0])
        selected = [nid for _, nid in candidates[:top_k]]

        self.activation_queue = selected

        chunks = self._worker_pool.distribute_neurons(selected)
        workers_used = len(chunks)

        def _update_neuron(n: Neuron) -> None:
            n.update_cycle()
            n.adjust_connections_autonomously()

        _updated = self._worker_pool.parallel_update(neurons, chunks, _update_neuron)

        broadcasts_sent = 0
        for nid in selected[:8]:
            neuron = neurons.get(nid)
            if neuron is None:
                continue
            signal_text = f"cycle_{self.cycle_count}_activation_{nid[:4]}"
            reached = neuron.broadcast(signal_text, neurons)
            broadcasts_sent += len(reached)

            if self._message_bus:
                conns = [(c.target_id, c.weight) for c in neuron.connections]
                self._message_bus.broadcast_to_connections(
                    nid, conns, "activation",
                    neuron.confidence, concept=signal_text,
                )

            msg = BroadcastMessage(
                sender_id=nid,
                content=signal_text,
                confidence=neuron.confidence,
                timestamp=time.time(),
                ttl=3,
            )
            self.broadcast_history.append(msg)
            if len(self.broadcast_history) > 200:
                self.broadcast_history = self.broadcast_history[-100:]

            local_mem = self._local_memories.get(nid)
            if local_mem is not None:
                local_mem.record_activation(input_signal, neuron.confidence, 0.0)

        consensus = self._run_consensus(selected, neurons, input_signal)

        duration_ms = (time.time() - start) * 1000
        cycle = ActivationCycle(
            cycle_id=self.cycle_count,
            start_time=start,
            duration_ms=duration_ms,
            activated_ids=selected,
            consensus_reached=consensus.accepted,
            broadcasts_sent=broadcasts_sent,
            global_error=1.0 - consensus.confidence,
            workers_used=workers_used,
        )
        self.cycle_history.append(cycle)
        if len(self.cycle_history) > 100:
            self.cycle_history = self.cycle_history[-50:]
        return cycle

    def pulse(self, neurons: Dict[str, Neuron], input_signal: np.ndarray,
              top_k: int = 8) -> ActivationCycle:
        """One cognitive tick: selection, messages on the bus, inbox delivery.

        Reads neurons and never writes to them. Unlike ``schedule_cycle`` it does
        not touch activation, energy, specialisation or connections, because
        those are what a concurrent answer reads.
        """
        self.cycle_count += 1
        start = time.time()
        items = list(neurons.items())
        norm = float(np.linalg.norm(input_signal))
        scored: List[Tuple[float, int, str]] = []
        for ordinal, (nid, neuron) in enumerate(items):
            self.register_neuron(nid)
            if self._message_bus:
                self._message_bus.register_neuron(nid)
            state = neuron.internal_state
            sim = float(np.dot(input_signal, state) / (norm * np.linalg.norm(state) + 1e-8))
            score = abs(sim) * neuron.confidence * (0.5 + 0.5 * neuron.activity_level)
            scored.append((round(score, 6), ordinal, nid))
        scored.sort(key=lambda entry: (-entry[0], entry[1]))
        selected = [nid for _, _, nid in scored[:top_k]]
        self.activation_queue = selected

        snapshot = dict(items)
        sent = 0
        for nid in selected:
            neuron = snapshot[nid]
            concept = f"tick_{self.cycle_count}_{neuron.specialization}"
            if self._message_bus:
                sent += self._message_bus.broadcast_to_connections(
                    nid,
                    [(c.target_id, c.weight) for c in list(neuron.connections)],
                    "activation", neuron.confidence, concept=concept,
                )
            self.broadcast_history.append(BroadcastMessage(
                sender_id=nid, content=concept,
                confidence=neuron.confidence, timestamp=time.time(), ttl=3,
            ))
        if len(self.broadcast_history) > 200:
            self.broadcast_history = self.broadcast_history[-100:]

        if self._message_bus:
            for nid, _neuron in items:
                self._message_bus.process_pending(nid)

        consensus = self._run_consensus(selected, snapshot, input_signal)
        cycle = ActivationCycle(
            cycle_id=self.cycle_count,
            start_time=start,
            duration_ms=(time.time() - start) * 1000,
            activated_ids=selected,
            consensus_reached=consensus.accepted,
            broadcasts_sent=sent,
            global_error=1.0 - consensus.confidence,
            workers_used=0,
        )
        self.cycle_history.append(cycle)
        if len(self.cycle_history) > 100:
            self.cycle_history = self.cycle_history[-50:]
        return cycle

    async def schedule_cycle_async(self, neurons: Dict[str, Neuron],
                                    input_signal: np.ndarray,
                                    top_k: int = 15) -> ActivationCycle:
        return await asyncio.get_event_loop().run_in_executor(
            None, self.schedule_cycle, neurons, input_signal, top_k,
        )

    def _run_consensus(self, activated_ids: List[str],
                       neurons: Dict[str, Neuron],
                       input_signal: np.ndarray) -> ConsensusResult:
        if not activated_ids:
            return ConsensusResult(
                accepted=False, proposal="",
                agreement=0.0, votes=[], confidence=0.0,
            )

        votes: List[ConsensusVote] = []
        total_active = max(len(activated_ids), 1)
        for nid in activated_ids[:10]:
            neuron = neurons.get(nid)
            if neuron is None:
                continue
            sim = float(np.dot(input_signal, neuron.internal_state) / (
                np.linalg.norm(input_signal) * np.linalg.norm(neuron.internal_state) + 1e-8
            ))
            proposal = f"activate_{nid[:4]}_sim_{sim:.3f}"
            confidence = neuron.confidence * (0.5 + 0.5 * abs(sim))
            vote = ConsensusVote(
                neuron_id=nid,
                proposal=proposal,
                confidence=confidence,
                evidence_hash=str(hash(neuron.internal_state.tobytes()))[:12],
            )
            votes.append(vote)

        if not votes:
            return ConsensusResult(
                accepted=False, proposal="",
                agreement=0.0, votes=[], confidence=0.0,
            )

        agreement = len(votes) / total_active
        avg_confidence = float(np.mean([v.confidence for v in votes]))
        accepted = agreement > self.consensus_threshold and avg_confidence > 0.3

        top_vote = max(votes, key=lambda v: v.confidence)

        return ConsensusResult(
            accepted=accepted,
            proposal=top_vote.proposal,
            agreement=agreement,
            votes=votes,
            confidence=avg_confidence,
        )

    def achieve_consensus(self, neurons: Dict[str, Neuron],
                          proposals: List[Tuple[str, float, str]]) -> ConsensusResult:
        votes: List[ConsensusVote] = []
        sample = list(neurons.items())
        if len(sample) > 20:
            sample = random.sample(sample, 20)

        for nid, neuron in sample:
            chosen = max(proposals, key=lambda p: p[1] * neuron.confidence)
            vote = ConsensusVote(
                neuron_id=nid,
                proposal=chosen[0],
                confidence=neuron.confidence * chosen[1],
                evidence_hash=chosen[2][:12],
            )
            votes.append(vote)

        if not votes:
            return ConsensusResult(
                accepted=False, proposal="",
                agreement=0.0, votes=[], confidence=0.0,
            )

        proposal_groups: Dict[str, List[ConsensusVote]] = {}
        for v in votes:
            proposal_groups.setdefault(v.proposal, []).append(v)

        best_proposal = max(proposal_groups.items(), key=lambda x: len(x[1]))
        agreement = len(best_proposal[1]) / max(len(votes), 1)
        avg_confidence = float(np.mean([v.confidence for v in best_proposal[1]]))
        accepted = agreement > self.consensus_threshold

        return ConsensusResult(
            accepted=accepted,
            proposal=best_proposal[0],
            agreement=agreement,
            votes=best_proposal[1],
            confidence=avg_confidence,
        )

    def integrate_local_memories(self) -> Dict:
        if not self._local_memories:
            return {}

        total_activations = sum(m.total_activations for m in self._local_memories.values())
        total_errors = sum(m.total_errors for m in self._local_memories.values())
        total_successes = sum(m.total_successes for m in self._local_memories.values())

        global_concepts: Dict[str, int] = {}
        for mem in self._local_memories.values():
            for concept, count in mem.concept_counts.items():
                global_concepts[concept] = global_concepts.get(concept, 0) + count

        top_global = sorted(global_concepts.items(), key=lambda x: -x[1])[:10]

        return {
            "total_neurons_with_memory": len(self._local_memories),
            "total_activations": total_activations,
            "total_errors": total_errors,
            "total_successes": total_successes,
            "global_error_rate": total_errors / max(total_activations, 1),
            "global_success_rate": total_successes / max(total_activations, 1),
            "global_top_concepts": top_global,
            "cycle_count": self.cycle_count,
        }

    def get_neuron_dynamics(self, neurons: Dict[str, Neuron]) -> Dict:
        if not neurons:
            return {}
        active = sum(1 for n in neurons.values() if n.sleep_mode == "ACTIVE")
        sleeping = sum(1 for n in neurons.values() if n.sleep_mode == "SLEEP")
        learning = sum(1 for n in neurons.values() if n.sleep_mode == "LEARNING")
        avg_energy = float(np.mean([n.energy_state for n in neurons.values()]))
        avg_attention = float(np.mean([n.local_attention for n in neurons.values()]))
        return {
            "total": len(neurons),
            "active": active,
            "sleeping": sleeping,
            "learning": learning,
            "avg_energy": round(avg_energy, 3),
            "avg_attention": round(avg_attention, 3),
            "connections_total": sum(len(n.connections) for n in neurons.values()),
            "with_internal_goal": sum(1 for n in neurons.values() if n.internal_goal is not None),
        }

    def get_state(self) -> Dict:
        recent_cycles = self.cycle_history[-10:] if self.cycle_history else []
        return {
            "cycle_count": self.cycle_count,
            "consensus_threshold": self.consensus_threshold,
            "registered_neurons": len(self._local_memories),
            "num_workers": self._worker_pool.num_workers,
            "recent_cycles": [
                {
                    "cycle_id": c.cycle_id,
                    "duration_ms": round(c.duration_ms, 2),
                    "activated_count": len(c.activated_ids),
                    "consensus": c.consensus_reached,
                    "broadcasts": c.broadcasts_sent,
                    "workers": c.workers_used,
                }
                for c in recent_cycles
            ],
            "memory_integration": self.integrate_local_memories(),
            "queue_size": len(self.activation_queue),
        }
