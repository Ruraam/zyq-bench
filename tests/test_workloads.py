import json, subprocess, sys, tempfile, hashlib
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "workloads" / "manifest.json"

class TestWorkloads(unittest.TestCase):
    def test_manifest_valid(self):
        r = subprocess.run([sys.executable, str(ROOT / "scripts/validate_workloads.py")], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("OK: manifest valid", r.stdout)

    def test_twelve_workloads_36_cases(self):
        m = json.loads(MANIFEST.read_text())
        self.assertEqual(m["schema"], "zyq-bench-workloads-v1")
        self.assertEqual(len(m["workloads"]), 12)
        ids = [w["id"] for w in m["workloads"]]
        self.assertEqual(ids, [f"P{i:02d}" for i in range(1, 13)])
        total = sum(len(w["sizes"]) for w in m["workloads"])
        self.assertEqual(total, 36)

    def test_expected_hashes_match(self):
        m = json.loads(MANIFEST.read_text())
        for w in m["workloads"]:
            for sname, scase in w["sizes"].items():
                p = ROOT / scase["expected_file"]
                self.assertTrue(p.exists(), f"missing {p}")
                h = hashlib.sha256(p.read_bytes()).hexdigest()
                self.assertEqual(h, scase["expected_sha256"], f"hash mismatch {w['id']}/{sname}")

    def test_generator_deterministic(self):
        # run generator in a temp copy of scripts logic by comparing output hashes after regeneration
        before = {}
        for p in sorted((ROOT / "workloads" / "expected").glob("*.txt")):
            before[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()
        r = subprocess.run([sys.executable, str(ROOT / "scripts/generate_inputs.py")], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        after = {}
        for p in sorted((ROOT / "workloads" / "expected").glob("*.txt")):
            after[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()
        self.assertEqual(before, after)

    def test_check_output_mode(self):
        # validate an expected against itself
        r = subprocess.run([sys.executable, str(ROOT / "scripts/validate_workloads.py"), "--check-output", "P01", "S", str(ROOT / "workloads/expected/p01_S.expected.txt")], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        # mismatch case
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write("wrong\n")
            bad = f.name
        r = subprocess.run([sys.executable, str(ROOT / "scripts/validate_workloads.py"), "--check-output", "P01", "S", bad], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        Path(bad).unlink()

if __name__ == "__main__":
    unittest.main()
