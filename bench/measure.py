from __future__ import annotations
import hashlib, os, subprocess, time, resource, shutil
from pathlib import Path

def _truncate_bytes(b: bytes | None, limit: int = 65536) -> dict | None:
    if b is None:
        return None
    truncated = len(b) > limit
    b2 = b[:limit]
    return {
        "text": b2.decode("utf-8", errors="replace"),
        "bytes": len(b),
        "truncated": truncated,
    }

def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()

def _rusage_children():
    return resource.getrusage(resource.RUSAGE_CHILDREN)

def run_command(
    argv: list[str],
    *,
    timeout_s: float | None = None,
    cwd: str | None = None,
    env: dict | None = None,
    stdin_bytes: bytes | None = None,
    stdout_limit: int = 10 * 1024 * 1024,
    stderr_limit: int = 65536,
    stdout_save_path: str | None = None,
) -> dict:
    """Run one command and return raw measurements.

    - Full stdout is hashed; optionally saved to stdout_save_path.
    - Stdout/stderr previews are truncated for JSON embedding.
    - Metrics are best-effort. Missing metrics are reported as None with
      names in `metrics_unavailable`.
    """
    if not argv:
        return {
            "status": "error", "argv": argv, "error": "empty argv",
            "exit_code": None, "wall_ms": None, "cpu_user_ms": None,
            "cpu_sys_ms": None, "max_rss_kb": None, "metrics_unavailable": ["wall_ms","cpu_user_ms","cpu_sys_ms","max_rss_kb"],
            "metrics_method": {},
        }
    exe = argv[0]
    if os.path.isabs(exe) or os.sep in exe:
        exe_exists = os.path.exists(exe)
    else:
        exe_exists = shutil.which(exe) is not None
    if not exe_exists:
        return {
            "status": "missing-tool",
            "argv": argv,
            "error": f"command not found: {exe}",
            "exit_code": None,
            "timed_out": False,
            "wall_ms": None,
            "cpu_user_ms": None,
            "cpu_sys_ms": None,
            "max_rss_kb": None,
            "metrics_unavailable": ["wall_ms", "cpu_user_ms", "cpu_sys_ms", "max_rss_kb"],
            "metrics_method": {},
            "stdout_sha256": None,
            "stdout_bytes": None,
            "stdout": None,
            "stderr_sha256": None,
            "stderr_bytes": None,
            "stderr": None,
        }

    ru_before = _rusage_children()
    t0 = time.perf_counter()
    status = "ok"
    error = None
    exit_code = None
    timed_out = False
    stdout_b = b""
    stderr_b = b""
    try:
        r = subprocess.run(argv, cwd=cwd, env=env, input=stdin_bytes, capture_output=True, timeout=timeout_s)
        t1 = time.perf_counter()
        exit_code = r.returncode
        stdout_b = r.stdout or b""
        stderr_b = r.stderr or b""
        if r.returncode != 0:
            status = "error"
            error = f"exit code {r.returncode}"
    except subprocess.TimeoutExpired as e:
        t1 = time.perf_counter()
        timed_out = True
        status = "timeout"
        error = f"timeout after {timeout_s}s"
        stdout_b = (e.stdout or b"") if isinstance(e.stdout, (bytes, type(None))) else bytes(e.stdout)
        stderr_b = (e.stderr or b"") if isinstance(e.stderr, (bytes, type(None))) else bytes(e.stderr)
        exit_code = None
    except FileNotFoundError:
        t1 = time.perf_counter()
        return {
            "status": "missing-tool", "argv": argv, "error": f"command not found: {exe}",
            "exit_code": None, "timed_out": False,
            "wall_ms": round((t1 - t0) * 1000.0, 6),
            "cpu_user_ms": None, "cpu_sys_ms": None, "max_rss_kb": None,
            "metrics_unavailable": ["cpu_user_ms", "cpu_sys_ms", "max_rss_kb"],
            "metrics_method": {"wall_ms": "time.perf_counter"},
            "stdout_sha256": None, "stdout_bytes": None, "stdout": None,
            "stderr_sha256": None, "stderr_bytes": None, "stderr": None,
        }
    except Exception as e:
        t1 = time.perf_counter()
        return {
            "status": "error", "argv": argv, "error": f"{type(e).__name__}: {e}",
            "exit_code": None, "timed_out": False,
            "wall_ms": round((t1 - t0) * 1000.0, 6),
            "cpu_user_ms": None, "cpu_sys_ms": None, "max_rss_kb": None,
            "metrics_unavailable": ["cpu_user_ms", "cpu_sys_ms", "max_rss_kb"],
            "metrics_method": {"wall_ms": "time.perf_counter"},
            "stdout_sha256": None, "stdout_bytes": None, "stdout": None,
            "stderr_sha256": None, "stderr_bytes": None, "stderr": None,
        }

    ru_after = _rusage_children()
    wall_ms = (t1 - t0) * 1000.0
    cpu_user_ms = (ru_after.ru_utime - ru_before.ru_utime) * 1000.0
    cpu_sys_ms = (ru_after.ru_stime - ru_before.ru_stime) * 1000.0
    max_rss_kb = int(ru_after.ru_maxrss) if ru_after.ru_maxrss else 0
    metrics_unavailable = []
    metrics_method = {
        "wall_ms": "time.perf_counter",
        "cpu_user_ms": "resource.getrusage(RUSAGE_CHILDREN).delta",
        "cpu_sys_ms": "resource.getrusage(RUSAGE_CHILDREN).delta",
        "max_rss_kb": "resource.getrusage(RUSAGE_CHILDREN).ru_maxrss_kb",
    }
    if max_rss_kb == 0:
        metrics_unavailable.append("max_rss_kb")
        max_rss_kb_out = None
        metrics_method["max_rss_kb"] = "resource.getrusage(RUSAGE_CHILDREN).ru_maxrss_kb (returned 0; treated as unavailable)"
    else:
        max_rss_kb_out = max_rss_kb

    if stdout_save_path:
        Path(stdout_save_path).parent.mkdir(parents=True, exist_ok=True)
        Path(stdout_save_path).write_bytes(stdout_b)

    return {
        "status": status,
        "argv": argv,
        "exit_code": exit_code,
        "timed_out": timed_out,
        "error": error,
        "wall_ms": round(wall_ms, 6),
        "cpu_user_ms": round(cpu_user_ms, 6),
        "cpu_sys_ms": round(cpu_sys_ms, 6),
        "max_rss_kb": max_rss_kb_out,
        "metrics_unavailable": metrics_unavailable,
        "metrics_method": metrics_method,
        "stdout_sha256": sha256_bytes(stdout_b),
        "stdout_bytes": len(stdout_b),
        "stdout": _truncate_bytes(stdout_b, stdout_limit),
        "stderr_sha256": sha256_bytes(stderr_b),
        "stderr_bytes": len(stderr_b),
        "stderr": _truncate_bytes(stderr_b, stderr_limit),
    }
