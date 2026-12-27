"""One-shot surface runner: one pytest process per test module.

Not collected by pytest (filename outside ``python_files``). The full suite in
a single process OOMs (``exit=137`` at 12% with every module, 52% with 50),
because the ``_sm`` singleton accumulates the knowledge graph and the
evolutionary state across modules. One process per module is the cleanest
measure available: no module can pollute the next.

Usage: ``python3 tests/surface_runner.py <out.json> [first] [last]``
"""
import io
import json
import os
import subprocess
import sys
import time

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def collect_modules() -> list:
    """Test modules only: conftest.py and probe harnesses are not modules."""
    tests = os.path.join(BACKEND, "tests")
    out = []
    for name in sorted(os.listdir(tests)):
        if not name.startswith("test_") or not name.endswith(".py"):
            continue
        out.append("tests/" + name)
    return out


def run_module(mod: str) -> dict:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", mod, "-p", "no:randomly",
         "-q", "-p", "no:warnings"],
        cwd=BACKEND, capture_output=True, text=True, timeout=1500,
    )
    failed, passed = [], 0
    for line in proc.stdout.splitlines():
        if line.startswith("FAILED ") or line.startswith("ERROR "):
            node = line.split(" ", 1)[1].split(" ")[0]
            if "::" in node:
                failed.append(node)
            else:
                failed.append(f"{mod}::{node}")
        if " passed" in line or line.endswith(" passed"):
            for tok in line.split():
                if tok.isdigit():
                    passed = int(tok)
                    break
    return {"module": mod, "rc": proc.returncode, "passed": passed,
            "failed": failed}


def main() -> int:
    out_path = sys.argv[1]
    first = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    last = int(sys.argv[3]) if len(sys.argv) > 3 else 10**9
    mods = collect_modules()[first:last]
    results = []
    for i, mod in enumerate(mods, start=first + 1):
        t0 = time.time()
        try:
            r = run_module(mod)
        except subprocess.TimeoutExpired:
            r = {"module": mod, "rc": -9, "passed": 0,
                 "failed": [f"{mod}::TIMEOUT"]}
        r["secs"] = round(time.time() - t0, 1)
        results.append(r)
        flag = "!" if r["failed"] else " "
        print(f"  [{i:3d}] {flag} {r['passed']:4d} passed  {r['secs']:6.1f}s  {mod}",
              flush=True)
    prev = []
    if os.path.exists(out_path):
        try:
            prev = json.load(io.open(out_path, encoding="utf-8"))
        except (ValueError, OSError):
            prev = []
    json.dump(prev + results, io.open(out_path, "w", encoding="utf-8"), indent=1)
    tot_p = sum(r["passed"] for r in results)
    tot_f = sum(len(r["failed"]) for r in results)
    print(f"  == chunk: {tot_p} passed / {tot_f} failed / {len(results)} moduli")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
