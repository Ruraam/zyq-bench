#!/usr/bin/env python3
"""Generate deterministic inputs and canonical expected outputs for zyq-bench.

This script is the reference oracle for workload definitions (LOT 0).
It does NOT benchmark Python; it defines canonical outputs.
"""
from __future__ import annotations
import json, hashlib, math, os, random, struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
W = ROOT / "workloads"
INPUTS = W / "inputs"
EXPECTED = W / "expected"

def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()

def sha256_file(p: Path) -> str:
    return sha256_bytes(p.read_bytes())

def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")

def write_bytes(path: Path, b: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b)

def canonical_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=False) + "\n"

# -------------------------
# P01 Integer arithmetic
# -------------------------
# Algorithm: s = 0; for i in 1..N: s += (i*31 + (i%97) - (i//3)); output s as signed 64-bit integer.
# All operations integer. N chosen so result fits signed 64.
P01_SIZES = {"S": 100_000, "M": 1_000_000, "L": 5_000_000}

def p01(n: int) -> str:
    s = 0
    # loop form is the reference; implementations may use equivalent iteration
    for i in range(1, n + 1):
        s += i * 31 + (i % 97) - (i // 3)
    return f"{s}\n"

# -------------------------
# P02 Floating point
# -------------------------
# Algorithm: sum = 0.0; for i in 1..N: x = i*0.001; sum += sin(x)*cos(x*0.7) + sqrt(x+1.0);
# Output formatted as "%.9f\n" (C printf format). Deterministic IEEE-754 double order.
P02_SIZES = {"S": 100_000, "M": 1_000_000, "L": 5_000_000}

def p02(n: int) -> str:
    s = 0.0
    for i in range(1, n + 1):
        x = i * 0.001
        s += math.sin(x) * math.cos(x * 0.7) + math.sqrt(x + 1.0)
    # canonical formatting: fixed 9 decimals
    return f"{s:.9f}\n"

# -------------------------
# P03 Matrix multiply (naive O(n^3))
# -------------------------
# Matrices A,B are NxN int64 generated deterministically:
# A[i][j] = (i*17 + j*31 + 7) % 100 - 50
# B[i][j] = (i*13 + j*29 + 3) % 100 - 50
# Compute C = A*B (naive triple loop, integer arithmetic).
# Output: checksum = sum of all C[i][j] as signed 64 + "\n" and also N + " " + checksum.
P03_SIZES = {"S": 64, "M": 192, "L": 384}

def p03(n: int) -> str:
    # build matrices
    A = [[(i * 17 + j * 31 + 7) % 100 - 50 for j in range(n)] for i in range(n)]
    B = [[(i * 13 + j * 29 + 3) % 100 - 50 for j in range(n)] for i in range(n)]
    # naive multiply
    Csum = 0
    for i in range(n):
        # row result
        for j in range(n):
            acc = 0
            Ai = A[i]
            for k in range(n):
                acc += Ai[k] * B[k][j]
            Csum += acc
    return f"{n} {Csum}\n"

# -------------------------
# P04 Sort
# -------------------------
# Generate N int64 values from LCG seed=123456789:
#   x = (x * 6364136223846793005 + 1442695040888963407) mod 2^64; value = int64(x % 2000001) - 1000000
# Sort ascending.
# Output: first 10 values, last 10 values, checksum = sum of values at indices i%97==0 (0-based in sorted array), all as integers.
P04_SIZES = {"S": 10_000, "M": 100_000, "L": 500_000}

def lcg_seq(n: int, seed: int = 123456789):
    mod = 2**64
    x = seed
    out = []
    for _ in range(n):
        x = (x * 6364136223846793005 + 1442695040888963407) % mod
        v = (x % 2000001) - 1000000
        # convert to signed 64-like Python int range is fine
        out.append(int(v))
    return out

def p04(n: int) -> str:
    arr = lcg_seq(n)
    arr.sort()
    first = arr[:10]
    last = arr[-10:]
    chk = sum(arr[i] for i in range(0, n, 97))
    lines = [" ".join(map(str, first)), " ".join(map(str, last)), str(chk)]
    return "\n".join(lines) + "\n"

# -------------------------
# P05 Hash maps
# -------------------------
# Deterministic operation sequence.
# Start empty map. For i in 0..N-1: key = "k" + str((i*2654435761) % KSPACE); value = i
#   op = i % 3
#   if op == 0: map[key] = value
#   if op == 1: if key in map: del map[key] else map[key] = value
#   if op == 2: lookup key (count hits)
# Then compute checksum: number of entries, number of hits, sum of values for keys sorted lexicographically.
P05_SIZES = {"S": 50_000, "M": 200_000, "L": 500_000}

def p05(n: int) -> str:
    kspace = max(10, n // 2)
    m = {}
    hits = 0
    for i in range(n):
        key = "k" + str((i * 2654435761) % kspace)
        op = i % 3
        if op == 0:
            m[key] = i
        elif op == 1:
            if key in m:
                del m[key]
            else:
                m[key] = i
        else:
            if key in m:
                hits += 1
                # access value to make lookup real
                _ = m[key]
    svals = sum(v for _, v in sorted(m.items()))
    return f"size={len(m)} hits={hits} sum={svals}\n"

# -------------------------
# P06 Strings
# -------------------------
# Input: a deterministic base text repeated to reach ~N chars.
# Operations: count occurrences of "ab", replace "ab"->"ba" (single pass semantics as per language), split on "\n" and count words, build a result string of summary.
# We define precisely: given text T, count substring "na" occurrences (non-overlapping left-to-right), 
# produce R = T with all "foo" replaced by "bar" (left-to-right, non-overlapping), then compute
# length, count of 'e', count of "bar", sha256 of R.
P06_SIZES = {"S": 10_000, "M": 100_000, "L": 500_000}

def p06_make_text(n: int) -> str:
    base = "lorem ipsum foo bar baz na na foo\nalpha beta gamma delta epsilon foo\n"
    # repeat to reach at least n chars
    reps = (n // len(base)) + 2
    t = (base * reps)[:n]
    return t

def p06(n: int) -> str:
    t = p06_make_text(n)
    # count non-overlapping "na"
    count_na = 0
    i = 0
    while i <= len(t) - 2:
        if t[i:i+2] == "na":
            count_na += 1
            i += 2
        else:
            i += 1
    r = t.replace("foo", "bar")  # Python replace is left-to-right non-overlapping
    count_e = r.count("e")
    count_bar = r.count("bar")
    h = sha256_bytes(r.encode("utf-8"))[:16]
    return f"len={len(r)} count_na={count_na} count_e={count_e} count_bar={count_bar} hash={h}\n"

# -------------------------
# P07 JSON
# -------------------------
# Input: JSON file containing a list of N records.
# record i: {"id": i, "name": "user<i>", "score": (i*37)%100, "tags": ["t"+str(i%5), "g"+str(i%3)], "active": i%2==0}
# Task: parse JSON, filter active==true, group by tag tX (first tag) summing scores, return canonical JSON of sorted keys.
P07_SIZES = {"S": 1_000, "M": 10_000, "L": 50_000}

def p07_make_records(n: int):
    recs = []
    for i in range(n):
        recs.append({
            "id": i,
            "name": f"user{i}",
            "score": (i * 37) % 100,
            "tags": [f"t{i%5}", f"g{i%3}"],
            "active": (i % 2 == 0)
        })
    return recs

def p07(n: int) -> str:
    recs = p07_make_records(n)
    groups = {}
    count = 0
    total = 0
    for r in recs:
        if not r["active"]:
            continue
        count += 1
        k = r["tags"][0]
        groups[k] = groups.get(k, 0) + r["score"]
        total += r["score"]
    # canonical: sorted keys
    out = {"active_count": count, "total_score": total, "by_tag": {k: groups[k] for k in sorted(groups)}}
    return canonical_json(out)

# -------------------------
# P08 Files
# -------------------------
# Input: a deterministic text file with N lines.
# Each line: "id=<i>;value=<v>;flag=<true|false>;name=item-<i>\n"
# Task: read file, count lines, count flag=true, sum values where flag=true, count names containing "7".
# Output canonical summary.
P08_SIZES = {"S": 10_000, "M": 100_000, "L": 500_000}

def p08_make_file_content(n: int) -> str:
    lines = []
    for i in range(n):
        v = (i * 13 + 7) % 1000
        flag = "true" if i % 3 != 0 else "false"
        lines.append(f"id={i};value={v};flag={flag};name=item-{i}")
    return "\n".join(lines) + "\n"

def p08(n: int) -> str:
    content = p08_make_file_content(n)
    # simulate file processing
    lines = content.splitlines()
    count = 0
    true_count = 0
    sum_true = 0
    name7 = 0
    for line in lines:
        if not line:
            continue
        count += 1
        # parse simple format
        parts = {}
        for part in line.split(";"):
            k, v = part.split("=", 1)
            parts[k] = v
        if parts["flag"] == "true":
            true_count += 1
            sum_true += int(parts["value"])
        if "7" in parts["name"]:
            name7 += 1
    return f"lines={count} true={true_count} sum_true={sum_true} name7={name7}\n"

# -------------------------
# P09 Lazy streams
# -------------------------
# Algorithm: consider stream of i=1..N; keep values where i%3==0; map to i*i; take running sum;
# return count of selected elements and final sum. The definition requires a stream/iterator/range
# pipeline (not building an intermediate full source array of 1..N when the language supports lazy ranges).
# Output: count and sum.
P09_SIZES = {"S": 100_000, "M": 1_000_000, "L": 5_000_000}

def p09(n: int) -> str:
    count = 0
    s = 0
    for i in range(1, n + 1):
        if i % 3 == 0:
            count += 1
            s += i * i
    return f"count={count} sum={s}\n"

# -------------------------
# P10 Recursion
# -------------------------
# Algorithm: compute fib(n) with naive tree recursion for a bounded n, and ackermann-like/memo-free
# function? Naive fib is exponential and clear. But large n is impossible.
# Use: fib(35/38/40) is standard but slow in interpreted langs. Also need to be bounded.
# Better: a deterministic tree recursion: f(0)=1, f(1)=1, f(n)=f(n-1)+f(n-2)+ (n%3) for n>1? No, not standard.
# Use standard: naive fibonacci f(0)=0,f(1)=1,f(n)=f(n-1)+f(n-2).
# Sizes chosen so native is fast but measurable and Zyq/interpreted may be slow but possible.
P10_SIZES = {"S": 30, "M": 35, "L": 39}

def fib(n: int) -> int:
    if n <= 1:
        return n
    return fib(n - 1) + fib(n - 2)

def p10(n: int) -> str:
    r = fib(n)
    return f"fib({n})={r}\n"

# -------------------------
# P11 Array transformations
# -------------------------
# Input: array of N integers generated deterministically: a[i] = (i*1103515245 + 12345) mod 1000000
# Pipeline: map (*3 + 7), filter (value % 2 == 0), map (value // 2), reduce sum and count.
# Output: count and sum.
P11_SIZES = {"S": 100_000, "M": 1_000_000, "L": 5_000_000}

def p11(n: int) -> str:
    count = 0
    s = 0
    for i in range(n):
        a = (i * 1103515245 + 12345) % 1000000
        v = a * 3 + 7
        if v % 2 == 0:
            v2 = v // 2
            count += 1
            s += v2
    return f"count={count} sum={s}\n"

# -------------------------
# P12 Aggregations
# -------------------------
# Input: N records (category, amount) generated deterministically.
# category = i % K (K=100), amount = (i*7919 + 17) % 10000 - 5000
# Task: compute global count/sum/min/max and per-category sum/count for all categories; output
# global summary and checksum of per-category sums sorted by category.
P12_SIZES = {"S": 100_000, "M": 1_000_000, "L": 5_000_000}

def p12(n: int) -> str:
    K = 100
    cats_sum = [0] * K
    cats_count = [0] * K
    gcount = 0
    gsum = 0
    gmin = None
    gmax = None
    for i in range(n):
        cat = i % K
        amount = (i * 7919 + 17) % 10000 - 5000
        gcount += 1
        gsum += amount
        if gmin is None or amount < gmin:
            gmin = amount
        if gmax is None or amount > gmax:
            gmax = amount
        cats_sum[cat] += amount
        cats_count[cat] += 1
    # checksum over categories
    cat_checksum = 0
    for c in range(K):
        cat_checksum += (c + 1) * cats_sum[c] + cats_count[c]
    return f"count={gcount} sum={gsum} min={gmin} max={gmax} cat_checksum={cat_checksum}\n"


WORKLOADS = [
    {"id": "P01", "name": "int_arith", "family": "Arithmétique entière", "sizes": P01_SIZES, "fn": p01,
     "input_kind": "arg:n", "output_kind": "stdout"},
    {"id": "P02", "name": "float_math", "family": "Flottants", "sizes": P02_SIZES, "fn": p02,
     "input_kind": "arg:n", "output_kind": "stdout"},
    {"id": "P03", "name": "matrix_mul", "family": "Matrices", "sizes": P03_SIZES, "fn": p03,
     "input_kind": "arg:n", "output_kind": "stdout"},
    {"id": "P04", "name": "sort", "family": "Tri", "sizes": P04_SIZES, "fn": p04,
     "input_kind": "arg:n", "output_kind": "stdout"},
    {"id": "P05", "name": "hashmap", "family": "Hash maps", "sizes": P05_SIZES, "fn": p05,
     "input_kind": "arg:n", "output_kind": "stdout"},
    {"id": "P06", "name": "strings", "family": "Chaînes", "sizes": P06_SIZES, "fn": p06,
     "input_kind": "arg:n", "output_kind": "stdout"},
    {"id": "P07", "name": "json", "family": "JSON", "sizes": P07_SIZES, "fn": p07,
     "input_kind": "file:json", "output_kind": "stdout"},
    {"id": "P08", "name": "files", "family": "Fichiers", "sizes": P08_SIZES, "fn": p08,
     "input_kind": "file:text", "output_kind": "stdout"},
    {"id": "P09", "name": "lazy_stream", "family": "Streams paresseux", "sizes": P09_SIZES, "fn": p09,
     "input_kind": "arg:n", "output_kind": "stdout"},
    {"id": "P10", "name": "recursion", "family": "Récursion", "sizes": P10_SIZES, "fn": p10,
     "input_kind": "arg:n", "output_kind": "stdout"},
    {"id": "P11", "name": "array_transform", "family": "Transformations de tableaux", "sizes": P11_SIZES, "fn": p11,
     "input_kind": "arg:n", "output_kind": "stdout"},
    {"id": "P12", "name": "aggregation", "family": "Agrégations", "sizes": P12_SIZES, "fn": p12,
     "input_kind": "arg:n", "output_kind": "stdout"},
]


def generate():
    INPUTS.mkdir(parents=True, exist_ok=True)
    EXPECTED.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema": "zyq-bench-workloads-v1",
        "version": "0.1.0",
        "seed_note": "All inputs are deterministic. LCG seed=123456789 where used. No random clock/time.",
        "workloads": []
    }
    for w in WORKLOADS:
        w_entry = {
            "id": w["id"],
            "name": w["name"],
            "family": w["family"],
            "input_kind": w["input_kind"],
            "output_kind": w["output_kind"],
            "sizes": {},
        }
        for size_name, n in w["sizes"].items():
            case = {"n": n}
            # generate input files where needed
            if w["id"] == "P07":
                data = p07_make_records(n)
                inp_name = f"p07_{size_name}.json"
                inp_path = INPUTS / inp_name
                write_text(inp_path, canonical_json(data))
                case["input_file"] = f"workloads/inputs/{inp_name}"
                case["input_sha256"] = sha256_file(inp_path)
            elif w["id"] == "P08":
                content = p08_make_file_content(n)
                inp_name = f"p08_{size_name}.txt"
                inp_path = INPUTS / inp_name
                write_text(inp_path, content)
                case["input_file"] = f"workloads/inputs/{inp_name}"
                case["input_sha256"] = sha256_file(inp_path)
            else:
                case["input_file"] = None
                case["input_sha256"] = None

            # generate expected output
            out = w["fn"](n)
            exp_name = f"{w['id'].lower()}_{size_name}.expected.txt"
            exp_path = EXPECTED / exp_name
            write_text(exp_path, out)
            case["expected_file"] = f"workloads/expected/{exp_name}"
            case["expected_sha256"] = sha256_file(exp_path)
            w_entry["sizes"][size_name] = case
            print(f"generated {w['id']} {size_name} n={n} -> {exp_name}")
        manifest["workloads"].append(w_entry)

    manifest_path = W / "manifest.json"
    write_text(manifest_path, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(f"wrote {manifest_path}")

if __name__ == "__main__":
    generate()
