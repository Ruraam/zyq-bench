from __future__ import annotations
import shutil, subprocess, time

# Toolchain definitions. Detection only; no benchmark commands invented here.
KNOWN_TOOLCHAINS = [
    {"name": "gcc",     "language": "c",   "probe": ["gcc", "--version"],    "version_line": 0},
    {"name": "clang",   "language": "c",   "probe": ["clang", "--version"],  "version_line": 0},
    {"name": "g++",     "language": "cpp", "probe": ["g++", "--version"],    "version_line": 0},
    {"name": "clang++", "language": "cpp", "probe": ["clang++", "--version"],"version_line": 0},
    {"name": "rustc",   "language": "rust","probe": ["rustc", "--version"],  "version_line": 0},
    {"name": "go",      "language": "go",  "probe": ["go", "version"],       "version_line": 0},
    {"name": "zig",     "language": "zig", "probe": ["zig", "version"],      "version_line": 0},
    {"name": "nim",     "language": "nim", "probe": ["nim", "--version"],    "version_line": 0},
    {"name": "odin",    "language": "odin","probe": ["odin", "version"],     "version_line": 0},
    {"name": "python3", "language": "python", "probe": ["python3", "--version"], "version_line": 0},
]

def _run_probe(argv: list[str], timeout: float = 5.0) -> dict:
    exe = argv[0]
    path = shutil.which(exe)
    if not path:
        return {"status": "missing-tool", "path": None, "version": None, "error": f"{exe} not found in PATH"}
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        return {"status": "error", "path": path, "version": None, "error": f"timeout probing {' '.join(argv)}"}
    except Exception as e:
        return {"status": "error", "path": path, "version": None, "error": f"{type(e).__name__}: {e}"}
    # some tools print version to stderr (python2 style) but these print to stdout/stderr mixed
    out = (r.stdout or "") + (("\n" + r.stderr) if r.stderr else "")
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    version = lines[0] if lines else None
    if r.returncode != 0:
        return {"status": "error", "path": path, "version": version, "error": f"probe exit code {r.returncode}", "exit_code": r.returncode}
    return {"status": "available", "path": path, "version": version, "error": None}

def detect_toolchains(names: list[str] | None = None, timeout: float = 5.0) -> dict:
    result = {}
    for tc in KNOWN_TOOLCHAINS:
        name = tc["name"]
        if names and name not in names:
            continue
        info = _run_probe(tc["probe"], timeout=timeout)
        result[name] = {
            "name": name,
            "language": tc["language"],
            "probe": tc["probe"],
            **info,
        }
    # include any explicitly requested unknown name as unsupported
    if names:
        for name in names:
            if name not in result:
                result[name] = {
                    "name": name,
                    "language": None,
                    "probe": None,
                    "status": "unsupported",
                    "path": None,
                    "version": None,
                    "error": f"unknown toolchain {name!r}",
                }
    return result

def toolchain_status(toolchains: dict, name: str) -> str:
    tc = toolchains.get(name)
    if not tc:
        return "missing-tool"
    return tc.get("status", "error")
