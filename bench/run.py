#!/usr/bin/env python3
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, math, os, platform, statistics, subprocess, sys, tempfile, time
from pathlib import Path

# allow running as `python3 bench/run.py` from repo root
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bench.env_detect import detect_environment
from bench.toolchains import detect_toolchains
from bench.measure import run_command, sha256_bytes
from bench.validate import load_manifest, find_case, compare_output

SCHEMA = "zyq-bench-result-v1"
PLAN_SCHEMA = "zyq-bench-plan-v1"

def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

def git_commit(root: Path) -> str | None:
    try:
        r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, timeout=5)
        if r.returncode == 0:
            return r.stdout.strip()
    except Exception:
        return None
    return None

def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()

def _stats(values: list[float]) -> dict:
    if not values:
        return {"n": 0}
    vals = sorted(values)
    n = len(vals)
    mean = statistics.fmean(vals)
    median = statistics.median(vals)
    stdev = statistics.stdev(vals) if n > 1 else 0.0
    cv = (stdev / mean) if mean != 0 else None
    return {
        "n": n,
        "min": min(vals),
        "max": max(vals),
        "mean": mean,
        "median": median,
        "stdev": stdev,
        "cv": cv,
    }

def _fmt_argv(argv: list[str], ctx: dict) -> list[str]:
    out = []
    for a in argv:
        for k, v in ctx.items():
            a = a.replace("{" + k + "}", str(v))
        out.append(a)
    return out

def load_plan(path: Path) -> dict:
    plan = json.loads(path.read_text(encoding="utf-8"))
    if plan.get("schema") != PLAN_SCHEMA:
        raise ValueError(f"unsupported plan schema: {plan.get('schema')!r} (expected {PLAN_SCHEMA})")
    if not isinstance(plan.get("cases"), list):
        raise ValueError("plan.cases must be a list")
    return plan

def run_case(case_def: dict, *, manifest: dict, root: Path, env: dict, repetitions: int, warmups: int,
             timeout_run_s: float | None, timeout_build_s: float | None, cooldown_s: float) -> dict:
    workload = case_def["workload"]
    size = case_def["size"]
    language = case_def.get("language")
    implementation = case_def.get("implementation")
    runtime = case_def.get("runtime", "native-binary")
    case_id = f"{workload}/{size}/{language}/{implementation}"

    scase = find_case(manifest, workload, size)
    if not scase:
        return {
            "workload": workload, "size": size, "language": language,
            "implementation": implementation, "runtime": runtime,
            "env_id": env["env_id"], "status": "error",
            "error": f"unknown workload/size in manifest: {workload}/{size}",
            "metrics": {}, "stats": {}, "repetitions": [], "validation": None,
        }

    n = scase["n"]
    input_file = scase.get("input_file")
    input_path = (root / input_file) if input_file else None
    ctx = {
        "n": n,
        "workload": workload,
        "size": size,
        "root": str(root),
        "input_file": str(input_path) if input_path else "",
        "expected_file": str(root / scase["expected_file"]),
    }
    expected_path = root / scase["expected_file"]
    expected_sha256 = scase.get("expected_sha256")
    input_sha256 = scase.get("input_sha256")

    # resolve input file existence for file workloads
    if input_file and (not input_path.exists()):
        return {
            "workload": workload, "size": size, "language": language,
            "implementation": implementation, "runtime": runtime,
            "env_id": env["env_id"], "status": "error",
            "error": f"missing input file: {input_path} (run scripts/generate_inputs.py)",
            "command": None, "build": None,
            "input_sha256": input_sha256, "expected_sha256": expected_sha256,
            "metrics": {"wall_ms": [], "cpu_user_ms": [], "cpu_sys_ms": [], "max_rss_kb": []},
            "stats": {}, "repetitions": [], "validation": None,
        }

    record = {
        "workload": workload,
        "size": size,
        "language": language,
        "implementation": implementation,
        "runtime": runtime,
        "env_id": env["env_id"],
        "command": None,
        "build": None,
        "input_sha256": input_sha256,
        "expected_sha256": expected_sha256,
        "output_sha256": None,
        "validation": None,
        "status": "pending",
        "warmups": warmups,
        "repetitions_requested": repetitions,
        "metrics": {"wall_ms": [], "cpu_user_ms": [], "cpu_sys_ms": [], "max_rss_kb": []},
        "stats": {},
        "repetitions": [],
        "errors": [],
        "limitations": [],
    }

    # build
    build_spec = case_def.get("build")
    if build_spec:
        build_argv = _fmt_argv(build_spec["argv"], ctx)
        build_timeout = build_spec.get("timeout_s", timeout_build_s)
        build_cwd = build_spec.get("cwd")
        if build_cwd:
            build_cwd = _fmt_argv([build_cwd], ctx)[0]
        bres = run_command(build_argv, timeout_s=build_timeout, cwd=build_cwd)
        record["build"] = {
            "argv": build_argv,
            "timeout_s": build_timeout,
            "status": "ok" if bres["status"] == "ok" else ("build-failed" if bres["status"] in ("error", "timeout") else bres["status"]),
            "exit_code": bres.get("exit_code"),
            "wall_ms": bres.get("wall_ms"),
            "stdout": bres.get("stdout"),
            "stderr": bres.get("stderr"),
            "error": bres.get("error"),
            "timed_out": bres.get("timed_out", False),
        }
        if bres["status"] == "missing-tool":
            record["status"] = "missing-tool"
            record["errors"].append(bres.get("error"))
            return record
        if bres["status"] != "ok":
            record["status"] = "build-failed"
            record["errors"].append(bres.get("error"))
            return record
    else:
        record["build"] = {"status": "skipped", "argv": None, "reason": "no build step"}

    run_spec = case_def.get("run")
    if not run_spec or not run_spec.get("argv"):
        record["status"] = "error"
        record["errors"].append("missing run argv")
        return record
    run_argv = _fmt_argv(run_spec["argv"], ctx)
    run_timeout = run_spec.get("timeout_s", timeout_run_s)
    run_cwd = run_spec.get("cwd")
    if run_cwd:
        run_cwd = _fmt_argv([run_cwd], ctx)[0]
    run_env = os.environ.copy()
    for k, v in (run_spec.get("env") or {}).items():
        run_env[k] = _fmt_argv([str(v)], ctx)[0]
    record["command"] = run_argv

    # correctness check (single run)
    with tempfile.TemporaryDirectory(prefix="zyqbench-") as td:
        out_path = os.path.join(td, "stdout.txt")
        cres = run_command(run_argv, timeout_s=run_timeout, cwd=run_cwd, env=run_env, stdout_save_path=out_path)
        stdout_bytes = Path(out_path).read_bytes() if os.path.exists(out_path) else b""
        if cres["status"] == "missing-tool":
            record["status"] = "missing-tool"
            record["errors"].append(cres.get("error"))
            record["validation"] = {"status": "missing-tool", "detail": cres.get("error")}
            return record
        if cres["status"] == "timeout":
            record["status"] = "timeout"
            record["errors"].append(cres.get("error"))
            record["validation"] = {"status": "timeout", "detail": cres.get("error")}
            record["repetitions"].append(_rep_record(0, "validation", cres))
            return record
        if cres["status"] == "error":
            record["status"] = "error"
            record["errors"].append(cres.get("error"))
            record["validation"] = {"status": "error", "detail": cres.get("error"), "exit_code": cres.get("exit_code")}
            record["repetitions"].append(_rep_record(0, "validation", cres))
            return record
        v = compare_output(stdout_bytes, expected_path)
        record["validation"] = v
        record["output_sha256"] = v.get("stdout_sha256")
        record["repetitions"].append(_rep_record(0, "validation", cres, validation=v["status"]))
        if v["status"] != "ok":
            record["status"] = "mismatch" if v["status"] == "mismatch" else "error"
            if v["status"] == "mismatch":
                record["errors"].append(f"output mismatch: {v.get('detail')}")
            else:
                record["errors"].append(v.get("detail"))
            return record

        # warmups (not measured as benchmark repetitions)
        for i in range(warmups):
            wres = run_command(run_argv, timeout_s=run_timeout, cwd=run_cwd, env=run_env, stdout_save_path=out_path)
            wstdout = Path(out_path).read_bytes() if os.path.exists(out_path) else b""
            wv = compare_output(wstdout, expected_path)
            record["repetitions"].append(_rep_record(i, "warmup", wres, validation=wv["status"]))
            if wres["status"] != "ok" or wv["status"] != "ok":
                record["status"] = "error" if wres["status"] != "ok" else "mismatch"
                record["errors"].append(f"warmup {i} failed: {wres.get('error') or wv.get('detail')}")
                return record
            if cooldown_s > 0:
                time.sleep(cooldown_s)

        # measured repetitions
        for i in range(repetitions):
            rres = run_command(run_argv, timeout_s=run_timeout, cwd=run_cwd, env=run_env, stdout_save_path=out_path)
            rstdout = Path(out_path).read_bytes() if os.path.exists(out_path) else b""
            rv = compare_output(rstdout, expected_path)
            rep = _rep_record(i, "measure", rres, validation=rv["status"])
            record["repetitions"].append(rep)
            if rres["status"] != "ok":
                record["status"] = rres["status"] if rres["status"] in ("timeout", "missing-tool") else "error"
                record["errors"].append(f"repetition {i} failed: {rres.get('error')}")
                # keep raw repetitions recorded so far; do not present as complete
                record["limitations"].append("campaign incomplete due to failed repetition")
                _finalize_metrics(record)
                return record
            if rv["status"] != "ok":
                record["status"] = "mismatch"
                record["errors"].append(f"repetition {i} output mismatch")
                record["limitations"].append("campaign incomplete due to output mismatch")
                _finalize_metrics(record)
                return record
            record["metrics"]["wall_ms"].append(rres["wall_ms"])
            record["metrics"]["cpu_user_ms"].append(rres["cpu_user_ms"])
            record["metrics"]["cpu_sys_ms"].append(rres["cpu_sys_ms"])
            record["metrics"]["max_rss_kb"].append(rres["max_rss_kb"])
            if cooldown_s > 0:
                time.sleep(cooldown_s)

    _finalize_metrics(record)
    # determine status
    if record["status"] == "pending":
        record["status"] = "ok"
    # variance warning
    cv = (record["stats"].get("wall_ms") or {}).get("cv")
    if cv is not None and cv > 0.25:
        record["status"] = "unstable"
        record["limitations"].append(f"high variance: cv_wall={cv:.4f} > 0.25")
    elif cv is not None and cv > 0.10:
        record["limitations"].append(f"warning high variance: cv_wall={cv:.4f} > 0.10")
    # missing metrics
    for mname in ("wall_ms", "cpu_user_ms", "cpu_sys_ms", "max_rss_kb"):
        vals = record["metrics"].get(mname, [])
        if any(v is None for v in vals):
            record["limitations"].append(f"metric {mname} unavailable for some repetitions")
    return record


def _rep_record(index: int, phase: str, res: dict, validation: str | None = None) -> dict:
    return {
        "index": index,
        "phase": phase,
        "status": res.get("status"),
        "exit_code": res.get("exit_code"),
        "timed_out": res.get("timed_out", False),
        "wall_ms": res.get("wall_ms"),
        "cpu_user_ms": res.get("cpu_user_ms"),
        "cpu_sys_ms": res.get("cpu_sys_ms"),
        "max_rss_kb": res.get("max_rss_kb"),
        "stdout_sha256": res.get("stdout_sha256"),
        "stdout_bytes": res.get("stdout_bytes"),
        "stderr_bytes": res.get("stderr_bytes"),
        "stderr_truncated": (res.get("stderr") or {}).get("truncated") if res.get("stderr") else None,
        "error": res.get("error"),
        "validation": validation,
        "metrics_unavailable": res.get("metrics_unavailable", []),
    }


def _finalize_metrics(record: dict):
    for m in ("wall_ms", "cpu_user_ms", "cpu_sys_ms", "max_rss_kb"):
        vals = [v for v in record["metrics"].get(m, []) if v is not None]
        record["stats"][m] = _stats(vals)
    # convenience top-level fields matching protocol example
    w = record["stats"].get("wall_ms", {})
    record["stats"]["median_wall_ms"] = w.get("median")
    record["stats"]["mean_wall_ms"] = w.get("mean")
    record["stats"]["stdev_wall_ms"] = w.get("stdev")
    record["stats"]["cv_wall"] = w.get("cv")


def build_result_document(*, root: Path, env: dict, toolchains: dict, cases: list[dict], plan_path: str | None,
                          run_id: str, args_dict: dict, complete: bool) -> dict:
    return {
        "schema": SCHEMA,
        "run_id": run_id,
        "timestamp_utc": utc_now(),
        "git_commit": git_commit(root),
        "complete": complete,
        "plan": plan_path,
        "params": args_dict,
        "env": env,
        "toolchains": toolchains,
        "cases": cases,
    }


def cmd_env(args):
    env = detect_environment(env_id=args.env_id, env_class=args.env_class)
    print(json.dumps(env, indent=2, ensure_ascii=False))

def cmd_toolchains(args):
    names = args.only.split(",") if args.only else None
    tcs = detect_toolchains(names)
    print(json.dumps(tcs, indent=2, ensure_ascii=False))

def cmd_run(args):
    root = Path(args.root).resolve()
    manifest = load_manifest(root)
    env = detect_environment(env_id=args.env_id, env_class=args.env_class)
    toolchain_names = args.toolchains.split(",") if args.toolchains else None
    toolchains = detect_toolchains(toolchain_names)

    plan_path = Path(args.plan).resolve()
    plan = load_plan(plan_path)

    only_workloads = set(args.workloads.split(",")) if args.workloads else None
    only_sizes = set(args.sizes.split(",")) if args.sizes else None
    only_languages = set(args.languages.split(",")) if args.languages else None

    selected = []
    for c in plan.get("cases", []):
        if only_workloads and c.get("workload") not in only_workloads:
            continue
        if only_sizes and c.get("size") not in only_sizes:
            continue
        if only_languages and c.get("language") not in only_languages:
            continue
        selected.append(c)

    run_id = args.run_id or dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    args_dict = {
        "repetitions": args.repetitions,
        "warmups": args.warmups,
        "timeout_run_s": args.timeout_run,
        "timeout_build_s": args.timeout_build,
        "cooldown_s": args.cooldown,
        "env_id": env["env_id"],
        "env_class": env["env_class"],
        "sizes": args.sizes,
        "workloads": args.workloads,
        "languages": args.languages,
    }

    out_path = Path(args.out) if args.out else (root / "results" / f"run-{run_id}.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists():
        print(f"ERROR: refusing to overwrite existing result file: {out_path}", file=sys.stderr)
        return 2

    cases_out = []
    complete = False
    interrupted = None
    try:
        for c in selected:
            print(f"[run] {c.get('workload')}/{c.get('size')} {c.get('language')}:{c.get('implementation')}", file=sys.stderr)
            rec = run_case(
                c, manifest=manifest, root=root, env=env,
                repetitions=args.repetitions, warmups=args.warmups,
                timeout_run_s=args.timeout_run, timeout_build_s=args.timeout_build,
                cooldown_s=args.cooldown,
            )
            cases_out.append(rec)
            print(f"  -> {rec.get('status')}", file=sys.stderr)
        complete = True
    except KeyboardInterrupt:
        interrupted = "interrupted by user (KeyboardInterrupt)"
        print("INTERRUPTED: writing partial result with complete=false", file=sys.stderr)
    except Exception as e:
        interrupted = f"error: {type(e).__name__}: {e}"
        print(f"ERROR: {interrupted}", file=sys.stderr)

    doc = build_result_document(
        root=root, env=env, toolchains=toolchains, cases=cases_out,
        plan_path=str(plan_path), run_id=run_id, args_dict=args_dict,
        complete=complete,
    )
    if interrupted:
        doc["interrupted"] = interrupted
        doc["limitations"] = doc.get("limitations", []) + ["partial campaign: interrupted before completion"]
    doc["summary"] = _summary(cases_out, complete=complete)

    out_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(str(out_path))
    # human summary to stderr (not polluting JSON file)
    print(json.dumps(doc["summary"], indent=2, ensure_ascii=False), file=sys.stderr)
    return 0 if complete else 3


def _summary(cases: list[dict], complete: bool) -> dict:
    counts = {}
    for c in cases:
        s = c.get("status", "unknown")
        counts[s] = counts.get(s, 0) + 1
    return {
        "complete": complete,
        "total_cases": len(cases),
        "status_counts": counts,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(prog="zyq-bench-run", description="zyq-bench runner (LOT 1)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_env = sub.add_parser("env", help="detect and print environment")
    p_env.add_argument("--env-id")
    p_env.add_argument("--env-class")
    p_env.set_defaults(func=cmd_env)

    p_tc = sub.add_parser("toolchains", help="detect and print toolchains")
    p_tc.add_argument("--only", help="comma-separated toolchain names")
    p_tc.set_defaults(func=cmd_toolchains)

    p_run = sub.add_parser("run", help="run a benchmark plan")
    p_run.add_argument("--plan", required=True, help="plan JSON file")
    p_run.add_argument("--root", default=str(ROOT), help="repo root")
    p_run.add_argument("--out", help="output JSON file (default: results/run-<id>.json)")
    p_run.add_argument("--run-id")
    p_run.add_argument("--env-id")
    p_run.add_argument("--env-class")
    p_run.add_argument("--toolchains", help="comma-separated toolchains to probe (default: all known)")
    p_run.add_argument("--workloads", help="comma-separated workload IDs filter")
    p_run.add_argument("--sizes", help="comma-separated sizes filter")
    p_run.add_argument("--languages", help="comma-separated languages filter")
    p_run.add_argument("--repetitions", type=int, default=7)
    p_run.add_argument("--warmups", type=int, default=0)
    p_run.add_argument("--timeout-run", type=float, default=120.0)
    p_run.add_argument("--timeout-build", type=float, default=300.0)
    p_run.add_argument("--cooldown", type=float, default=0.0)
    p_run.set_defaults(func=cmd_run)

    args = ap.parse_args(argv)
    return args.func(args)

if __name__ == "__main__":
    raise SystemExit(main())
