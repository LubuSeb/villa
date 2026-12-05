"""Replay the PHerc. 332 fiber-link CLI on two Villa revisions using fresh output directories."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import time

import psutil


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_cli(source, mode, trial, folder, axis, report_dir, apply):
    cmd = [sys.executable, str(source / "bracket_fiber_links.py"), "fibers", "--coordinate-scale", "1",
           "--umbilicus", str(axis), "--report", "links.json"]
    if apply:
        cmd.extend(["--apply", "--backup-dir", "backup"])
    log = report_dir / f"{trial}-{mode}.log"
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
               CUDA_VISIBLE_DEVICES="", PYTHONIOENCODING="utf-8")
    with log.open("wb") as stream:
        start = time.perf_counter()
        proc = subprocess.Popen(cmd, cwd=folder, stdout=stream, stderr=subprocess.STDOUT, env=env)
        monitor = psutil.Process(proc.pid)
        peak = 0
        peak_pid = None
        while proc.poll() is None:
            try:
                # A Windows venv may use a small forwarding executable. Measure the actual
                # Python worker as well, taking one process peak and never summing the tree.
                for child in [monitor, *monitor.children(recursive=True)]:
                    try:
                        info = child.memory_info()
                        value = getattr(info, "peak_wset", info.rss)
                        if value > peak:
                            peak, peak_pid = value, child.pid
                    except psutil.NoSuchProcess:
                        pass
            except psutil.NoSuchProcess:
                pass
            time.sleep(.025)
        seconds = time.perf_counter() - start
    if proc.returncode:
        raise RuntimeError(f"CLI exited {proc.returncode}. See {log}")
    report = folder / "links.json"
    preserved = report_dir / f"{trial}-{mode}.json"
    shutil.copyfile(report, preserved)
    doc = json.loads(report.read_bytes())
    doc.pop("fibers_dir")  # Each untouched/mutated copy lives in its own directory.
    return {"mode": mode, "trial": trial, "seconds": seconds, "peak_bytes": peak, "peak_pid": peak_pid, "launcher_pid": proc.pid,
            "report_sha256": sha(report), "log_sha256": sha(log)}, doc


def replay(args):
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    data = args.data.resolve()
    manifest = json.loads(args.manifest.read_bytes())
    expected = {r["name"]: r["sha256"] for r in manifest["files"]}
    assert {p.name: sha(p) for p in data.glob("*.json")} == expected
    axis = args.axis.resolve()
    assert sha(axis) == manifest["axis_sha256"]
    source = {"stock": args.stock.resolve(), "candidate": args.candidate.resolve()}
    runs = []
    read = out / "read"
    read.mkdir()
    shutil.copytree(data, read / "fibers")
    reference = None
    for trial in range(4):
        order = ["candidate", "stock"] if trial in (1, 2) else ["stock", "candidate"]
        for mode in order:
            row, doc = run_cli(source[mode], mode, trial, read, axis, out, False)
            if reference is None:
                reference = doc
            assert reference == doc
            runs.append(row)
            print(mode, round(row["seconds"], 3), "s", flush=True)
    assert len({r["report_sha256"] for r in runs}) == 1
    assert len({r["log_sha256"] for r in runs}) == 1
    assert not reference["problems"]
    writes = {}
    for mode in source:
        parent = out / ("apply-" + mode)
        parent.mkdir()
        target = parent / "fibers"
        shutil.copytree(data, target)
        _, doc = run_cli(source[mode], mode, "apply", parent, axis, out, True)
        assert reference == doc
        files = {p.name: sha(p) for p in target.glob("*.json")}
        backups = {p.name: sha(p) for p in (parent / "backup").glob("*.json")}
        assert all(expected[k] == v for k, v in backups.items())
        writes[mode] = {"all_files": files, "changed": sorted(k for k in files if files[k] != expected[k]),
                        "backups": backups}
    assert writes["stock"] == writes["candidate"]
    assert set(writes["stock"]["changed"]) == set(reference["files"])
    median = {mode: {key: statistics.median(r[key] for r in runs if r["mode"] == mode)
                     for key in ["seconds", "peak_bytes"]} for mode in source}
    result = {"runs": runs, "medians": median, "input_files": len(expected), "links": len(reference["links"]),
              "files": writes["stock"], "verification_problems": reference["problems"],
              "python": sys.version, "platform": sys.platform}
    (out / "replication.json").write_text(json.dumps(result, indent=2))
    print(json.dumps({k:result[k] for k in ("medians","input_files","links","verification_problems")}),flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("stock", "candidate", "data", "axis", "manifest", "output"):
        parser.add_argument("--"+name, type=Path, required=True)
    replay(parser.parse_args())

