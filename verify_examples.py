"""Validate V1 and the recorded traces. Use --replay for a fresh Icarus run."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
CASES = ("repair", "readback", "periodic", "diagnosis", "priority", "wrap", "blocked")
STAGES = (("before", "before"), ("after", "submitted"), ("independent", "independent"))

def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf8"))

def sha(data):
    return hashlib.sha256(data).hexdigest()

def check_core():
    for name, expected in read("evidence/product-lock.json").items():
        assert sha((ROOT / name).read_bytes()) == expected, name
    for row in read("evidence/external.json"):
        directory = ROOT / "fixtures" / str(row["index"])
        meta = read(directory / "source.json")
        assert sha((directory / "design.v").read_bytes()) == row["sha256"]
        for name, key in (("design.v", "blob"), ("LICENSE", "licenseBlob")):
            raw = (directory / name).read_bytes()
            blob = b"blob " + str(len(raw)).encode() + b"\0" + raw
            assert hashlib.sha1(blob).hexdigest() == meta[key], directory

def validate(z, record, expected):
    assert z.testzip() is None
    assert record["status"] == expected["status"]
    assert sha(z.read("original.sv")) == record["sha"]
    good = record["status"] in ("clean", "repaired")
    assert ("verified.sv" in z.namelist()) == good
    assert ("changes.diff" in z.namelist()) == (record["status"] == "repaired")
    if good:
        assert record["qualityAfter"]["ok"] and record["independent"]["ok"] and record["after"]["ok"]
        if record["status"] == "clean":
            assert z.read("original.sv") == z.read("verified.sv")
        else:
            assert record["diff"].encode() == z.read("changes.diff")
            assert record["attempts"][-1]["accepted"]
    for key, folder in STAGES:
        if key not in record:
            continue
        data = record[key]
        samples = data["samples"]
        assert len(samples) == data["cycles"]
        assert sum(bool(x[-1]) for x in samples) == data["errors"]
        assert next((x[0] for x in samples if x[-1]), None) == data["first"]
        assert len(z.read(folder + "/vectors.hex").splitlines()) == data["cycles"]
        assert z.read(folder + "/trace.vcd")
    if "design.v" in z.namelist():
        assert "LICENSE" in z.namelist() and "source.json" in z.namelist()

def replay(z, expected):
    # Use the local replay script and only the fixed input files from the example.
    with tempfile.TemporaryDirectory() as temp:
        dst = Path(temp)
        for name in ("replay.py", "lab/common.py", "lab/__init__.py"):
            target = dst / name
            target.parent.mkdir(exist_ok=True)
            target.write_bytes((ROOT / name).read_bytes())
        (dst / "run.json").write_bytes(z.read("run.json"))
        for _, folder in STAGES:
            if folder + "/tb.sv" not in z.namelist():
                continue
            (dst / folder).mkdir()
            for file in ("dut.sv", "tb.sv", "vectors.hex"):
                (dst / folder / file).write_bytes(z.read(folder + "/" + file))
        env = dict(os.environ)
        env.setdefault("PHASE_TOOLS", str(ROOT.parent / "tmp/phase-tools"))
        proc = subprocess.run([sys.executable, "-B", "replay.py"], cwd=dst, env=env,
                              text=True, capture_output=True, timeout=100)
        assert proc.returncode == expected["replayCode"], (proc.stdout, proc.stderr)
        assert proc.stdout.splitlines() == expected["output"], (proc.stdout, proc.stderr)

def external_suite():
    from lab.common import WORK
    from rtl import quality
    from simulation import run_test
    for row in read("evidence/external.json"):
        i = row["index"]
        src = (ROOT / "fixtures" / str(i) / "design.v").read_bytes().decode()
        with tempfile.TemporaryDirectory(dir=WORK) as temp:
            folder = Path(temp)
            r = run_test(src, row["contract"], folder, row["plan"])
            assert all(r[k] == row[k] for k in ("cycles", "errors", "first", "signal")), i
            q = quality(src, row["contract"], folder)
            assert q["ok"] == row["quality"]["ok"], (i, q)
            if row["independent"]:
                check = run_test(src, row["contract"], folder, row["plan"], hidden=True)
                assert check["ok"] and check["cycles"] == row["independent"], i
            print("fixture", i, r["errors"], "mismatches, quality gate", q["ok"])

def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--replay", action="store_true", help="Replay the seven example bundles with Icarus")
    cli.add_argument("--external", action="store_true", help="Recheck the eight unmodified third-party designs")
    cli.add_argument("--export", action="store_true", help="Rebuild the read-only viewer data from the archived runs")
    args = cli.parse_args()
    if not __debug__:
        raise SystemExit("Please run without -O to keep integrity checks enabled.")
    check_core()
    expected = read("evidence/replay-checks.json")
    cases = {}
    for name in CASES:
        file = ROOT / "docs/runs" / (name + ".zip")
        with zipfile.ZipFile(file) as z:
            r = json.loads(z.read("run.json"))
            validate(z, r, expected[name])
            if args.replay:
                replay(z, expected[name])
            keep = ["status", "origin", "modelCalls", "contract", "qualityBefore", "qualityAfter", "diff", "attempts"]
            data = {k:r[k] for k in keep if k in r}
            for k, _ in STAGES:
                if k in r:
                    data[k] = r[k]
            cases[name] = data
            print(name, r["status"], r["before"]["errors"], "mismatches")
    path = ROOT / "docs/trace-data.js"
    viewer = "const traces=" + json.dumps(cases, ensure_ascii=False, separators=(",", ":")) + ";\n"
    if args.export:
        path.write_bytes(viewer.encode())
    assert path.read_text(encoding="utf8") == viewer
    if args.external:
        external_suite()
    print("Verified the core, source references and seven trace bundles.")

if __name__ == "__main__":
    main()
