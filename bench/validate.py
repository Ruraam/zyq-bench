from __future__ import annotations
import hashlib
from pathlib import Path

def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()

def sha256_file(p: Path) -> str:
    return sha256_bytes(p.read_bytes())

def load_manifest(root: Path) -> dict:
    import json
    p = root / "workloads" / "manifest.json"
    return json.loads(p.read_text(encoding="utf-8"))

def find_case(manifest: dict, workload: str, size: str) -> dict | None:
    for w in manifest.get("workloads", []):
        if w.get("id") == workload:
            return w.get("sizes", {}).get(size)
    return None

def compare_output(stdout_bytes: bytes, expected_path: Path) -> dict:
    """Compare candidate stdout to canonical expected file. Byte-exact."""
    if not expected_path.exists():
        return {
            "status": "error",
            "detail": f"expected file missing: {expected_path}",
            "expected_sha256": None,
            "stdout_sha256": sha256_bytes(stdout_bytes),
        }
    expected = expected_path.read_bytes()
    got_hash = sha256_bytes(stdout_bytes)
    exp_hash = sha256_bytes(expected)
    if stdout_bytes == expected:
        return {
            "status": "ok",
            "detail": "output matches expected",
            "expected_sha256": exp_hash,
            "stdout_sha256": got_hash,
            "expected_bytes": len(expected),
            "stdout_bytes": len(stdout_bytes),
        }
    # mismatch detail
    first_diff = None
    for i, (a, b) in enumerate(zip(expected, stdout_bytes)):
        if a != b:
            first_diff = i
            break
    if first_diff is None and len(expected) != len(stdout_bytes):
        first_diff = min(len(expected), len(stdout_bytes))
    return {
        "status": "mismatch",
        "detail": "output differs from expected",
        "expected_sha256": exp_hash,
        "stdout_sha256": got_hash,
        "expected_bytes": len(expected),
        "stdout_bytes": len(stdout_bytes),
        "first_diff_at": first_diff,
    }
