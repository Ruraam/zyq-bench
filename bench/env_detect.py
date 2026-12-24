from __future__ import annotations
import os, platform, re, subprocess, shutil
from pathlib import Path

def _read_text(path: str) -> str | None:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except Exception:
        return None

def _cmd(argv: list[str], timeout: float = 2.0) -> str | None:
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        if r.returncode == 0:
            return r.stdout.strip()
        return None
    except Exception:
        return None

def _cpu_governor() -> str | None:
    p = Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
    return _read_text(str(p)).strip() if p.exists() else None

def _cpu_model() -> str | None:
    cpuinfo = _read_text("/proc/cpuinfo") or ""
    for key in ("model name", "Hardware", "Processor", "Model"):
        m = re.search(rf"^{re.escape(key)}\s*:\s*(.+)$", cpuinfo, re.MULTILINE)
        if m:
            return m.group(1).strip()
    # arm64 sometimes in lscpu
    lscpu = _cmd(["lscpu"])
    if lscpu:
        for line in lscpu.splitlines():
            if line.lower().startswith("model name:") or line.lower().startswith("hardware:"):
                return line.split(":", 1)[1].strip()
    return None

def _mem_total_kb() -> int | None:
    meminfo = _read_text("/proc/meminfo") or ""
    m = re.search(r"^MemTotal:\s+(\d+)\s+kB", meminfo, re.MULTILINE)
    return int(m.group(1)) if m else None

def _is_android_kernel(uname_release: str, uname_version: str) -> bool:
    s = (uname_release + " " + uname_version).lower()
    return "android" in s

def _proot_markers() -> list[str]:
    markers = []
    # common proot indicators
    for p in ("/data/data/com.termux", "/system/build.prop"):
        if Path(p).exists():
            markers.append(f"path:{p}")
    # proot often shows up in env
    for k in ("PROOT_TMP_DIR", "PROOT_LOADER", "PROOT_LOADER_32", "TERMUX_VERSION"):
        if os.environ.get(k):
            markers.append(f"env:{k}")
    # /proc/1/environ sometimes contains proot hints in containerized setups; avoid reading if not permitted
    cmdline = _read_text("/proc/self/cmdline") or ""
    if "proot" in cmdline.lower():
        markers.append("cmdline:proot")
    # ld.so.preload tricks not reliable; skip
    return markers

def _qemu_markers(uname_m: str) -> list[str]:
    markers = []
    # binfmt_misc qemu
    binfmt = Path("/proc/sys/fs/binfmt_misc")
    if binfmt.exists():
        try:
            for entry in binfmt.iterdir():
                if entry.name.startswith("qemu-"):
                    t = _read_text(str(entry)) or ""
                    if "enabled" in t.lower():
                        markers.append(f"binfmt:{entry.name}")
        except Exception:
            pass
    # QEMU_CPU env
    if os.environ.get("QEMU_CPU"):
        markers.append("env:QEMU_CPU")
    # common qemu device tree/cpuinfo hints
    cpuinfo = (_read_text("/proc/cpuinfo") or "").lower()
    if "qemu" in cpuinfo:
        markers.append("cpuinfo:qemu")
    model = (_read_text("/sys/firmware/devicetree/base/model") or "").lower()
    if "qemu" in model:
        markers.append("devicetree:qemu")
    return markers

def classify_environment(facts: dict) -> dict:
    """Classify execution environment. Never returns 'native' from arch alone."""
    uname_release = facts.get("uname_release") or ""
    uname_version = facts.get("uname_version") or ""
    arch = facts.get("arch") or ""
    android = _is_android_kernel(uname_release, uname_version)
    proot = facts.get("proot_markers") or []
    qemu = facts.get("qemu_markers") or []

    if qemu:
        return {
            "class": "qemu",
            "label": f"qemu-{arch}",
            "native": False,
            "reason": "qemu markers detected",
            "evidence": qemu,
        }
    if android or proot:
        # android kernel or proot markers => PRoot/android context
        evidence = []
        if android:
            evidence.append("kernel:android")
        evidence.extend(proot)
        label = f"proot-android-{arch}" if ("aarch64" in arch or "arm" in arch) else f"proot-android-{arch}"
        return {
            "class": "proot-android",
            "label": label,
            "native": False,
            "reason": "android/proot markers detected",
            "evidence": evidence,
        }
    # plain linux but no proof of nativeness
    return {
        "class": "linux-unqualified",
        "label": f"linux-unqualified-{arch}",
        "native": False,
        "reason": "linux detected but nativeness not proven; explicit --env-class native required to label as native",
        "evidence": [],
    }

def detect_environment(env_id: str | None = None, env_class: str | None = None) -> dict:
    uname = platform.uname()
    facts = {
        "os": platform.system().lower(),
        "arch": uname.machine,
        "uname_system": uname.system,
        "uname_release": uname.release,
        "uname_version": uname.version,
        "uname_machine": uname.machine,
        "uname_full": " ".join(platform.uname()),
        "python": platform.python_version(),
        "cpu_model": _cpu_model(),
        "cpu_count": os.cpu_count(),
        "mem_total_kb": _mem_total_kb(),
        "cpu_governor": _cpu_governor(),
    }
    facts["proot_markers"] = _proot_markers()
    facts["qemu_markers"] = _qemu_markers(facts["arch"])
    detected = classify_environment(facts)

    # explicit override/confirmation
    if env_class:
        allowed = {"native", "android-termux", "proot", "proot-android", "qemu", "linux-unqualified"}
        if env_class not in allowed:
            raise ValueError(f"invalid env_class {env_class!r}; allowed: {sorted(allowed)}")
        detected["class"] = env_class
        detected["native"] = env_class == "native"
        detected["reason"] = f"explicitly set by operator (--env-class {env_class})"
        if not env_id:
            detected["label"] = f"{env_class}-{facts['arch']}"
    if env_id:
        detected["label"] = env_id

    return {
        "env_id": detected["label"],
        "env_class": detected["class"],
        "env_label": detected["label"],
        "native": detected["native"],
        "classification_reason": detected["reason"],
        "classification_evidence": detected["evidence"],
        "facts": facts,
    }
