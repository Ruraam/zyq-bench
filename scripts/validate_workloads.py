#!/usr/bin/env python3
"""Validate zyq-bench workload definitions (LOT 0).

Checks:
- manifest.json exists and is well-formed
- every workload has S/M/L (or declared sizes) with required fields
- expected output files exist and SHA-256 matches manifest
- input files exist (when declared) and SHA-256 matches manifest
- expected outputs are non-empty and end with newline
- optional: compare a candidate output file against expected

Usage:
  python3 scripts/validate_workloads.py
  python3 scripts/validate_workloads.py --check-output P01 S path/to/output.txt
"""
from __future__ import annotations
import argparse, hashlib, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "workloads" / "manifest.json"

def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()

def load_manifest():
    if not MANIFEST.exists():
        print(f"FAIL: missing {MANIFEST}")
        sys.exit(2)
    return json.loads(MANIFEST.read_text(encoding="utf-8"))

def validate_manifest(m) -> list[str]:
    errors = []
    if m.get("schema") != "zyq-bench-workloads-v1":
        errors.append(f"bad schema: {m.get('schema')}")
    wids = set()
    for w in m.get("workloads", []):
        wid = w.get("id")
        if not wid:
            errors.append("workload missing id")
            continue
        if wid in wids:
            errors.append(f"duplicate workload id {wid}")
        wids.add(wid)
        for field in ("name", "family", "input_kind", "output_kind", "sizes"):
            if field not in w:
                errors.append(f"{wid}: missing field {field}")
        sizes = w.get("sizes", {})
        if not sizes:
            errors.append(f"{wid}: no sizes defined")
        for sname, scase in sizes.items():
            for field in ("n", "expected_file", "expected_sha256"):
                if field not in scase:
                    errors.append(f"{wid}/{sname}: missing {field}")
            exp = ROOT / scase.get("expected_file", "")
            if not exp.exists():
                errors.append(f"{wid}/{sname}: missing expected file {exp}")
            else:
                data = exp.read_bytes()
                if len(data) == 0:
                    errors.append(f"{wid}/{sname}: expected file is empty")
                if not data.endswith(b"\n"):
                    errors.append(f"{wid}/{sname}: expected file missing trailing newline")
                h = sha256_file(exp)
                if h != scase.get("expected_sha256"):
                    errors.append(f"{wid}/{sname}: expected sha256 mismatch manifest={scase.get('expected_sha256')} actual={h}")
            inp = scase.get("input_file")
            if inp:
                inp_path = ROOT / inp
                if not inp_path.exists():
                    errors.append(f"{wid}/{sname}: missing input file {inp_path} (run scripts/generate_inputs.py)")
                else:
                    h = sha256_file(inp_path)
                    if h != scase.get("input_sha256"):
                        errors.append(f"{wid}/{sname}: input sha256 mismatch manifest={scase.get('input_sha256')} actual={h}")
            elif w.get("input_kind", "").startswith("file:"):
                errors.append(f"{wid}/{sname}: file workload missing input_file")
    # check expected count
    expected_ids = {f"P{i:02d}" for i in range(1, 13)}
    if wids != expected_ids:
        errors.append(f"workload id set mismatch: got {sorted(wids)} expected {sorted(expected_ids)}")
    return errors

def check_output(m, wid: str, size: str, out_path: Path) -> int:
    w = next((x for x in m["workloads"] if x["id"] == wid), None)
    if not w:
        print(f"FAIL: unknown workload {wid}")
        return 2
    scase = w["sizes"].get(size)
    if not scase:
        print(f"FAIL: unknown size {size} for {wid}")
        return 2
    exp = ROOT / scase["expected_file"]
    if not out_path.exists():
        print(f"FAIL: output file missing: {out_path}")
        return 2
    got = out_path.read_bytes()
    want = exp.read_bytes()
    if got == want:
        print(f"OK: {wid}/{size} output matches expected ({scase['expected_sha256']})")
        return 0
    # report detail
    print(f"MISMATCH: {wid}/{size}")
    print(f"  expected_sha256: {sha256_file(exp)}")
    print(f"  got_sha256:      {sha256_file(out_path)}")
    print(f"  expected_bytes:  {len(want)}")
    print(f"  got_bytes:       {len(got)}")
    # show first difference
    for i, (a, b) in enumerate(zip(want, got)):
        if a != b:
            print(f"  first_diff_at:   {i}")
            break
    else:
        if len(want) != len(got):
            print(f"  first_diff_at:   {min(len(want), len(got))} (length differs)")
    return 1

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-output", nargs=3, metavar=("WORKLOAD", "SIZE", "FILE"))
    args = ap.parse_args()
    m = load_manifest()
    errors = validate_manifest(m)
    if errors:
        print(f"INVALID: {len(errors)} error(s)")
        for e in errors:
            print(f" - {e}")
        sys.exit(1)
    n_cases = sum(len(w["sizes"]) for w in m["workloads"])
    print(f"OK: manifest valid ({len(m['workloads'])} workloads, {n_cases} cases)")
    if args.check_output:
        wid, size, path = args.check_output
        sys.exit(check_output(m, wid, size, Path(path)))
    sys.exit(0)

if __name__ == "__main__":
    main()
