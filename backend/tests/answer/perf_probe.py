"""R12 §47 — Performance probe (answer intelligence engine).

Script STANDALONE (non raccolto da pytest, perche le latenze sono
wall-clock e non deterministiche). Misura la pipeline deterministica su KG
in memoria, separando:
- cold      : prima esecuzione dopo il modulo (cache funzioni/code JIT aside);
- warm      : esecuzioni successive (media);
- per-stage : tempi medi singoli (understand/plan/retrieve/.../compose);
- cached    : limite inferiore = warm minimo (il router /ask con cache hit
              NON esegue la pipeline; questo e il lower bound realistico).

Non tocca stato canonico, non fa IO, non fa rete. Eseguire:
    python3 tests/answer/perf_probe.py
"""

import statistics
import time

import numpy as np

from core.answer.orchestrator import answer_sync
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph


def build_kg():
    kg = EnhancedKnowledgeGraph()
    kg.set_write_guard(lambda: True)

    def node(label, ntype, conf, **kw):
        return kg.add_node(label, ntype, np.zeros(384), confidence=conf, **kw)

    ur = node("Ultimate Raspberry", "dispositivo", 0.85, aliases=["raspberry ultimate"])
    pyn = node("Python", "tecnologia", 0.95, aliases=["linguaggio python"])
    lp = node("Linguaggio di programmazione", "concetto", 0.9)
    mem = node("Microcomputer", "concetto", 0.9)
    emb = node("Sistema embedded", "concetto", 0.85)
    eco = node("Eco-scudo", "prodotto", 0.85)
    _en = node("Energia", "risorsa", 0.75)
    gu = node("Guasto", "condizione", 0.7)
    sy = node("Sistema", "concetto", 0.8)
    st = node("Studi", "ricerca", 0.9)
    dA = node("Dato A", "dato", 0.8)
    dB = node("Dato B", "dato", 0.8)

    kg.add_edge(ur, eco, "supports", weight=0.9, confidence=0.9)
    kg.add_edge(ur, pyn, "written_in", weight=0.85, confidence=0.85)
    kg.add_edge(pyn, lp, "is_a", weight=0.95, confidence=0.95)
    kg.add_edge(ur, mem, "is_a", weight=0.9, confidence=0.9)
    kg.add_edge(mem, emb, "part_of", weight=0.7, confidence=0.7)
    kg.add_edge(sy, gu, "caused_by", weight=0.6, confidence=0.6)
    kg.add_edge(st, dA, "supports", weight=0.9, confidence=0.9)
    kg.add_edge(st, dB, "supports", weight=0.9, confidence=0.9)
    return kg


QUERIES = [
    "cos'è la Ultimate Raspberry?",
    "in che linguaggio è scritta la Ultimate Raspberry?",
    "come sono collegati la Ultimate Raspberry e il Sistema embedded?",
    "qual è il problema del sistema?",
    "c'è una contraddizione negli studi?",
    "che cos'è il quasiconcetto inesistente?",
]


def main(reps: int = 30):
    kg = build_kg()
    stages = [k for k in (
        "understand", "plan", "retrieve", "assemble", "infer",
        "claims", "verify", "confidence", "abstention", "compose",
    )]

    print(f"queries={len(QUERIES)}  reps={reps}  (sample KG in memoria, no IO)")
    print(f"{'query':<5} {'status':<12} {'cold_ms':>9} {'warm_ms(avg)':>12} "
          f"{'warm_min(=cached)':>17} {'stages_avg_ms':>14}")
    per_stage: dict = {s: [] for s in stages}
    all_warm = []
    for i, q in enumerate(QUERIES):
        t0 = time.perf_counter()
        r0 = answer_sync(q, kg=kg)   # cold
        cold_ms = (time.perf_counter() - t0) * 1000

        lat = []
        for _ in range(reps):
            t0 = time.perf_counter()
            r = answer_sync(q, kg=kg)  # warm
            lat.append((time.perf_counter() - t0) * 1000)
            for s in stages:
                per_stage[s].append(r.timings.get(s, 0.0) * 1000)
        warm_avg = statistics.mean(lat)
        all_warm.extend(lat)
        print(f"{i:<5} {r0.status:<12} {cold_ms:>9.2f} {warm_avg:>12.2f} "
              f"{min(lat):>17.2f} {statistics.mean([r0.timings.get(s,0)*1000 for s in stages]):>14.2f}")

    print("\nper-stage (media, ms), warm reps:")
    for s in stages:
        vals = per_stage[s]
        print(f"  {s:<12} avg={statistics.mean(vals):9.4f}  max={max(vals):9.4f}")

    p95 = sorted(all_warm)[int(len(all_warm) * 0.95) - 1]
    print(f"\nwarm latency overall: p50={statistics.median(all_warm):.2f}ms  "
          f"p95={p95:.2f}ms  min(cached lower bound)={min(all_warm):.2f}ms")


if __name__ == "__main__":
    import sys
    reps = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    main(reps)
