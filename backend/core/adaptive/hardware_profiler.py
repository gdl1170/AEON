"""Hardware detection and classification for the Adaptive Performance Engine.

Relies on psutil when available and falls back to stdlib (platform, os,
shutil, subprocess) so detection never crashes on restricted environments.
"""

from __future__ import annotations

import importlib.util
import os
import platform
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from core.error_handling import log_silent_error

try:
    import psutil  # type: ignore
except Exception:  # pragma: no cover - optional dependency
    psutil = None


@dataclass
class HardwareProfile:
    cpu: str = ""
    cpu_cores: int = 0
    cpu_freq_mhz: Optional[float] = None
    ram_bytes: int = 0
    ram_available_bytes: int = 0
    disk_total_bytes: int = 0
    disk_free_bytes: int = 0
    gpu_available: bool = False
    gpu_name: str = ""
    gpu_vram_bytes: int = 0
    os_name: str = ""
    os_release: str = ""
    python_version: str = ""
    simd: List[str] = field(default_factory=list)
    multiprocessing: bool = False
    libraries: Dict[str, bool] = field(default_factory=dict)

    @property
    def ram_gb(self) -> float:
        return round(self.ram_bytes / (1024 ** 3), 2) if self.ram_bytes else 0.0

    @property
    def gpu_vram_gb(self) -> float:
        return round(self.gpu_vram_bytes / (1024 ** 3), 2) if self.gpu_vram_bytes else 0.0

    def to_dict(self) -> dict:
        return {
            "cpu": self.cpu,
            "cpu_cores": self.cpu_cores,
            "cpu_freq_mhz": self.cpu_freq_mhz,
            "ram_gb": self.ram_gb,
            "ram_available_gb": round(
                self.ram_available_bytes / (1024 ** 3), 2
            ) if self.ram_available_bytes else 0.0,
            "disk_total_gb": round(self.disk_total_bytes / (1024 ** 3), 2)
            if self.disk_total_bytes else 0.0,
            "disk_free_gb": round(self.disk_free_bytes / (1024 ** 3), 2)
            if self.disk_free_bytes else 0.0,
            "gpu": self.gpu_available,
            "gpu_name": self.gpu_name,
            "gpu_vram_gb": self.gpu_vram_gb,
            "os": self.os_name,
            "os_release": self.os_release,
            "python_version": self.python_version,
            "simd": self.simd,
            "multiprocessing": self.multiprocessing,
            "libraries": self.libraries,
        }


def _mega_to_bytes(mb: Optional[float]) -> int:
    return int(mb * 1024 * 1024) if mb else 0


class HardwareProfiler:
    """Detects available hardware and classifies the machine into a CPU class."""

    ACCELERATED_LIBS = [
        "numpy",
        "scipy",
        "torch",
        "sentence_transformers",
        "sklearn",
        "faiss",
        "zstandard",
        "psutil",
        "ujson",
    ]

    def _detect_ram(self) -> tuple:
        total, avail = 0, 0
        if psutil is not None:
            try:
                vm = psutil.virtual_memory()
                total, avail = vm.total, vm.available
            except Exception as exc:
                log_silent_error("hardware_profiler", "internal", exc=exc)
        if not total:
            try:
                if sys.platform == "darwin":
                    out = subprocess.run(
                        ["sysctl", "-n", "hw.memsize"],
                        capture_output=True, text=True, timeout=3,
                    )
                    total = int(out.stdout.strip() or 0)
                else:
                    import ctypes
                    import resource
                    total = int(resource.getpagesize() * resource.RLIMIT_AS if False else 0)
                    if hasattr(ctypes, "CDLL") and sys.platform.startswith("linux"):
                        with open("/proc/meminfo") as fh:
                            for line in fh:
                                if line.startswith("MemTotal:"):
                                    kb = int(line.split()[1])
                                    total = kb * 1024
                                    break
            except Exception:
                total = 0
        return total, avail

    def _detect_gpu(self) -> tuple:
        gpu, name, vram = False, "", 0
        try:
            if importlib.util.find_spec("torch") is not None:
                import torch
                if torch.cuda.is_available():
                    gpu = True
                    name = torch.cuda.get_device_name(0) or "cuda"
                    props = torch.cuda.get_device_properties(0)
                    vram = int(props.total_memory)
                elif getattr(torch, "backends", None) and getattr(
                    torch.backends, "mps", None
                ) and getattr(torch.backends.mps, "is_available", lambda: False)():
                    gpu = True
                    name = "apple-mps"
        except Exception as exc:
            log_silent_error("hardware_profiler", "internal", exc=exc)
        if not gpu:
            try:
                nvidia_smi = shutil.which("nvidia-smi")
                if nvidia_smi:
                    out = subprocess.run(
                        [nvidia_smi, "--query-gpu=name,memory.total",
                         "--format=csv,noheader,nounits"],
                        capture_output=True, text=True, timeout=5,
                    )
                    if out.stdout.strip():
                        line = out.stdout.strip().splitlines()[0]
                        parts = [p.strip() for p in line.split(",")]
                        gpu, name = True, parts[0]
                        if len(parts) > 1:
                            try:
                                vram = int(float(parts[1])) * 1024 * 1024
                            except Exception:
                                vram = 0
            except Exception as exc:
                log_silent_error("hardware_profiler", "internal", exc=exc)
        return gpu, name, vram

    def _detect_simd(self) -> List[str]:
        simd: List[str] = []
        try:
            if sys.platform == "darwin":
                out = subprocess.run(
                    ["sysctl", "-n", "machdep.cpu.features"],
                    capture_output=True, text=True, timeout=3,
                )
                feats = out.stdout.upper()
                for flag in ("AVX2", "AVX", "SSE4_2", "SSSE3", "NEON"):
                    if flag in feats:
                        simd.append(flag)
            else:
                with open("/proc/cpuinfo") as fh:
                    for line in fh:
                        if line.lower().startswith("flags"):
                            for flag in ("avx2", "avx", "sse4_2", "ssse3", "neon"):
                                if flag in line.lower() and flag.upper() not in simd:
                                    simd.append(flag.upper())
                            break
        except Exception as exc:
            log_silent_error("hardware_profiler", "internal", exc=exc)
        return simd

    def _detect_libraries(self) -> Dict[str, bool]:
        found = {}
        for lib in self.ACCELERATED_LIBS:
            found[lib] = importlib.util.find_spec(lib) is not None
        return found

    def detect(self) -> HardwareProfile:
        try:
            cpu = platform.processor() or platform.machine()
        except Exception:
            cpu = ""
        try:
            cores = os.cpu_count() or 0
        except Exception:
            cores = 0
        freq: Optional[float] = None
        if psutil is not None:
            try:
                f = psutil.cpu_freq()
                if f:
                    freq = f.max or f.current
            except Exception:
                freq = None
        ram_total, ram_avail = self._detect_ram()
        gpu, gpu_name, gpu_vram = self._detect_gpu()
        simd = self._detect_simd()
        libs = self._detect_libraries()
        try:
            disk_usage = shutil.disk_usage("/")
            disk_total, disk_free = disk_usage.total, disk_usage.free
        except Exception:
            disk_total, disk_free = 0, 0

        profile = HardwareProfile(
            cpu=cpu,
            cpu_cores=cores,
            cpu_freq_mhz=freq,
            ram_bytes=ram_total,
            ram_available_bytes=ram_avail,
            disk_total_bytes=disk_total,
            disk_free_bytes=disk_free,
            gpu_available=gpu,
            gpu_name=gpu_name,
            gpu_vram_bytes=gpu_vram,
            os_name=platform.system(),
            os_release=platform.release(),
            python_version=platform.python_version(),
            simd=simd,
            multiprocessing=cores > 1,
            libraries=libs,
        )
        return profile

    def classify(self, profile: HardwareProfile) -> str:
        if "AVX2" in profile.simd or profile.cpu_freq_mhz and profile.cpu_freq_mhz >= 3000:
            cpu_class = "high_perf"
        elif profile.cpu_cores >= 4 and "SSE4_2" in profile.simd:
            cpu_class = "modern"
        else:
            cpu_class = "legacy"
        return cpu_class

    def snapshot(self) -> dict:
        profile = self.detect()
        return {
            **profile.to_dict(),
            "cpu_class": self.classify(profile),
        }
