import json, os, subprocess, sys, tempfile, textwrap, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bench.env_detect import classify_environment, detect_environment
from bench.toolchains import detect_toolchains
from bench.measure import run_command
from bench.run import run_case, load_manifest, build_result_document, _stats

def make_plan(cases, path):
    plan = {"schema": "zyq-bench-plan-v1", "cases": cases}
    Path(path).write_text(json.dumps(plan), encoding="utf-8")
    return path


class TestEnvDetect(unittest.TestCase):
    def test_proot_android_from_kernel(self):
        facts = {"arch": "aarch64", "uname_release": "6.1.157-android14-11", "uname_version": "#1 SMP PREEMPT", "proot_markers": [], "qemu_markers": []}
        c = classify_environment(facts)
        self.assertEqual(c["class"], "proot-android")
        self.assertFalse(c["native"])
        self.assertIn("android", c["label"])

    def test_qemu_markers(self):
        facts = {"arch": "x86_64", "uname_release": "6.1.0", "uname_version": "#1 Debian", "proot_markers": [], "qemu_markers": ["binfmt:qemu-aarch64"]}
        c = classify_environment(facts)
        self.assertEqual(c["class"], "qemu")
        self.assertFalse(c["native"])

    def test_plain_linux_not_native_by_default(self):
        facts = {"arch": "x86_64", "uname_release": "6.1.0", "uname_version": "#1 Debian", "proot_markers": [], "qemu_markers": []}
        c = classify_environment(facts)
        self.assertEqual(c["class"], "linux-unqualified")
        self.assertFalse(c["native"])
        self.assertNotEqual(c["class"], "native")

    def test_explicit_native_requires_operator(self):
        env = detect_environment(env_id="native-x86_64", env_class="native")
        self.assertEqual(env["env_class"], "native")
        self.assertTrue(env["native"])
        self.assertIn("explicitly", env["classification_reason"])

    def test_explicit_invalid_class_rejected(self):
        with self.assertRaises(ValueError):
            detect_environment(env_class="native-maybe")


class TestToolchains(unittest.TestCase):
    def test_present_toolchain(self):
        tcs = detect_toolchains(["python3"])
        self.assertEqual(tcs["python3"]["status"], "available")
        self.assertTrue(tcs["python3"]["version"])
        self.assertTrue(tcs["python3"]["path"])

    def test_missing_toolchain(self):
        tcs = detect_toolchains(["definitely-not-a-real-toolchain-xyz"])
        # unknown name => unsupported
        self.assertIn(tcs["definitely-not-a-real-toolchain-xyz"]["status"], ("unsupported", "missing-tool"))

    def test_known_missing_toolchain(self):
        # go is likely not installed; but test must not require it. We assert the status is missing-tool OR available, never crash.
        tcs = detect_toolchains(["go"])
        self.assertIn(tcs["go"]["status"], ("available", "missing-tool", "error"))

    def test_error_status_shape(self):
        tcs = detect_toolchains(["python3"])
        for k in ("name", "status", "path", "version", "error"):
            self.assertIn(k, tcs["python3"])


class TestMeasure(unittest.TestCase):
    def test_success(self):
        r = run_command(["sh", "-c", "printf 'hello\\n'"])
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["exit_code"], 0)
        self.assertIsNotNone(r["wall_ms"])
        self.assertIsNotNone(r["cpu_user_ms"])
        self.assertIsNotNone(r["stdout_sha256"])
        self.assertEqual(r["stdout_bytes"], 6)

    def test_nonzero_exit(self):
        r = run_command(["sh", "-c", "echo nope; exit 7"])
        self.assertEqual(r["status"], "error")
        self.assertEqual(r["exit_code"], 7)

    def test_timeout(self):
        r = run_command(["sh", "-c", "sleep 2"], timeout_s=0.1)
        self.assertEqual(r["status"], "timeout")
        self.assertTrue(r["timed_out"])

    def test_missing_command(self):
        r = run_command(["definitely-not-a-command-xyz"])
        self.assertEqual(r["status"], "missing-tool")

    def test_stdout_saved(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "out.txt")
            r = run_command(["sh", "-c", "printf 'abc'"], stdout_save_path=out)
            self.assertEqual(Path(out).read_bytes(), b"abc")
            self.assertEqual(r["stdout_sha256"], __import__('hashlib').sha256(b"abc").hexdigest())


class TestRunCase(unittest.TestCase):
    def setUp(self):
        self.root = ROOT
        self.manifest = load_manifest(self.root)
        self.env = detect_environment(env_id="test-env", env_class="linux-unqualified")

    def _case(self, **kw):
        base = {
            "workload": "P01", "size": "S", "language": "fake", "implementation": "fake",
            "runtime": "fake", "build": None,
            "run": {"argv": ["sh", "-c", "cat {expected_file}"], "timeout_s": 10},
        }
        base.update(kw)
        return base

    def test_success_with_repetitions(self):
        rec = run_case(self._case(), manifest=self.manifest, root=self.root, env=self.env,
                       repetitions=3, warmups=1, timeout_run_s=10, timeout_build_s=10, cooldown_s=0)
        self.assertEqual(rec["status"], "ok")
        self.assertEqual(rec["validation"]["status"], "ok")
        phases = [r["phase"] for r in rec["repetitions"]]
        self.assertEqual(phases, ["validation", "warmup", "measure", "measure", "measure"])
        self.assertEqual(len(rec["metrics"]["wall_ms"]), 3)
        self.assertIsNotNone(rec["stats"]["median_wall_ms"])
        self.assertEqual(rec["stats"]["wall_ms"]["n"], 3)

    def test_mismatch(self):
        rec = run_case(self._case(run={"argv": ["sh", "-c", "echo WRONG"], "timeout_s": 10}),
                       manifest=self.manifest, root=self.root, env=self.env,
                       repetitions=3, warmups=0, timeout_run_s=10, timeout_build_s=10, cooldown_s=0)
        self.assertEqual(rec["status"], "mismatch")
        self.assertEqual(rec["validation"]["status"], "mismatch")
        # no perf campaign after mismatch
        self.assertEqual(rec["metrics"]["wall_ms"], [])

    def test_runtime_error(self):
        rec = run_case(self._case(run={"argv": ["sh", "-c", "exit 2"], "timeout_s": 10}),
                       manifest=self.manifest, root=self.root, env=self.env,
                       repetitions=3, warmups=0, timeout_run_s=10, timeout_build_s=10, cooldown_s=0)
        self.assertEqual(rec["status"], "error")

    def test_timeout(self):
        rec = run_case(self._case(run={"argv": ["sh", "-c", "sleep 2"], "timeout_s": 0.1}),
                       manifest=self.manifest, root=self.root, env=self.env,
                       repetitions=3, warmups=0, timeout_run_s=0.1, timeout_build_s=10, cooldown_s=0)
        self.assertEqual(rec["status"], "timeout")

    def test_missing_tool_run(self):
        rec = run_case(self._case(run={"argv": ["no-such-cmd-xyz"], "timeout_s": 10}),
                       manifest=self.manifest, root=self.root, env=self.env,
                       repetitions=3, warmups=0, timeout_run_s=10, timeout_build_s=10, cooldown_s=0)
        self.assertEqual(rec["status"], "missing-tool")

    def test_build_success_then_run(self):
        with tempfile.TemporaryDirectory() as td:
            outbin = os.path.join(td, "prog.sh")
            rec = run_case(self._case(
                build={"argv": ["sh", "-c", "printf '#!/bin/sh\\ncat %s\\n' {expected_file} > " + outbin + " && chmod +x " + outbin], "timeout_s": 10},
                run={"argv": [outbin], "timeout_s": 10},
            ), manifest=self.manifest, root=self.root, env=self.env,
               repetitions=2, warmups=0, timeout_run_s=10, timeout_build_s=10, cooldown_s=0)
            self.assertEqual(rec["build"]["status"], "ok")
            self.assertEqual(rec["status"], "ok")

    def test_build_failure(self):
        rec = run_case(self._case(
            build={"argv": ["sh", "-c", "echo buildfail >&2; exit 1"], "timeout_s": 10},
            run={"argv": ["sh", "-c", "cat {expected_file}"], "timeout_s": 10},
        ), manifest=self.manifest, root=self.root, env=self.env,
           repetitions=2, warmups=0, timeout_run_s=10, timeout_build_s=10, cooldown_s=0)
        self.assertEqual(rec["build"]["status"], "build-failed")
        self.assertEqual(rec["status"], "build-failed")
        self.assertEqual(rec["metrics"]["wall_ms"], [])

    def test_build_missing_tool(self):
        rec = run_case(self._case(
            build={"argv": ["no-such-compiler-xyz", "--version"], "timeout_s": 10},
            run={"argv": ["sh", "-c", "cat {expected_file}"], "timeout_s": 10},
        ), manifest=self.manifest, root=self.root, env=self.env,
           repetitions=2, warmups=0, timeout_run_s=10, timeout_build_s=10, cooldown_s=0)
        self.assertEqual(rec["status"], "missing-tool")

    def test_build_timeout(self):
        rec = run_case(self._case(
            build={"argv": ["sh", "-c", "sleep 2"], "timeout_s": 0.1},
            run={"argv": ["sh", "-c", "cat {expected_file}"], "timeout_s": 10},
        ), manifest=self.manifest, root=self.root, env=self.env,
           repetitions=2, warmups=0, timeout_run_s=10, timeout_build_s=0.1, cooldown_s=0)
        self.assertEqual(rec["status"], "build-failed")
        self.assertTrue(rec["build"]["timed_out"])


class TestExport(unittest.TestCase):
    def test_result_json_schema_and_traceability(self):
        root = ROOT
        manifest = load_manifest(root)
        env = detect_environment(env_id="proot-android-arm64", env_class="proot")
        tcs = detect_toolchains(["python3"])
        case = {
            "workload": "P01", "size": "S", "language": "fake", "implementation": "fake",
            "runtime": "fake", "build": None,
            "run": {"argv": ["sh", "-c", "cat {expected_file}"], "timeout_s": 10},
        }
        rec = run_case(case, manifest=manifest, root=root, env=env,
                       repetitions=2, warmups=0, timeout_run_s=10, timeout_build_s=10, cooldown_s=0)
        doc = build_result_document(root=root, env=env, toolchains=tcs, cases=[rec],
                                    plan_path="/tmp/plan.json", run_id="test-run",
                                    args_dict={"repetitions": 2}, complete=True)
        # schema
        self.assertEqual(doc["schema"], "zyq-bench-result-v1")
        self.assertEqual(doc["run_id"], "test-run")
        self.assertTrue(doc["complete"])
        self.assertIn("timestamp_utc", doc)
        self.assertIn("env", doc)
        self.assertIn("toolchains", doc)
        # traceability
        c = doc["cases"][0]
        for k in ("workload","size","language","implementation","command","build","env_id","status","validation","metrics","stats","repetitions"):
            self.assertIn(k, c)
        # raw repetitions preserved
        self.assertEqual(len(c["repetitions"]), 3) # validation + 2 measures
        self.assertEqual(len(c["metrics"]["wall_ms"]), 2)
        # JSON serializable
        s = json.dumps(doc)
        self.assertTrue(s)

    def test_summary_counts(self):
        from bench.run import _summary
        s = _summary([{"status":"ok"},{"status":"mismatch"},{"status":"ok"}], complete=True)
        self.assertEqual(s["status_counts"]["ok"], 2)
        self.assertEqual(s["status_counts"]["mismatch"], 1)
        self.assertTrue(s["complete"])


class TestStats(unittest.TestCase):
    def test_stats(self):
        s = _stats([1.0, 2.0, 3.0, 4.0, 5.0])
        self.assertEqual(s["n"], 5)
        self.assertEqual(s["median"], 3.0)
        self.assertEqual(s["min"], 1.0)
        self.assertEqual(s["max"], 5.0)
        self.assertAlmostEqual(s["mean"], 3.0)
        self.assertIsNotNone(s["cv"])

    def test_empty(self):
        s = _stats([])
        self.assertEqual(s["n"], 0)


class TestCLIEndToEnd(unittest.TestCase):
    def test_cli_run_fake_plan(self):
        with tempfile.TemporaryDirectory() as td:
            plan = os.path.join(td, "plan.json")
            out = os.path.join(td, "result.json")
            make_plan([{
                "workload": "P01", "size": "S", "language": "fake", "implementation": "cat",
                "runtime": "fake", "build": None,
                "run": {"argv": ["sh", "-c", "cat {expected_file}"], "timeout_s": 10},
            }], plan)
            r = subprocess.run([sys.executable, str(ROOT / "bench/run.py"), "run",
                "--plan", plan, "--out", out, "--repetitions", "2", "--warmups", "0",
                "--env-id", "proot-android-arm64", "--env-class", "proot"],
                cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + "\n" + r.stderr)
            # stdout is just the path
            self.assertIn(out, r.stdout.strip())
            doc = json.loads(Path(out).read_text())
            self.assertEqual(doc["schema"], "zyq-bench-result-v1")
            self.assertTrue(doc["complete"])
            self.assertEqual(doc["cases"][0]["status"], "ok")
            self.assertEqual(doc["env"]["env_class"], "proot")
            self.assertFalse(doc["env"]["native"])

    def test_cli_env_detect(self):
        r = subprocess.run([sys.executable, str(ROOT / "bench/run.py"), "env"],
            cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        doc = json.loads(r.stdout)
        self.assertIn("env_class", doc)
        self.assertIn("native", doc)

    def test_cli_toolchains_missing(self):
        r = subprocess.run([sys.executable, str(ROOT / "bench/run.py"), "toolchains", "--only", "nope-tool-xyz"],
            cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        doc = json.loads(r.stdout)
        self.assertIn(doc["nope-tool-xyz"]["status"], ("missing-tool", "unsupported"))


if __name__ == "__main__":
    unittest.main()

