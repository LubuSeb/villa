"""Compare both versions of Villa's fiber_control_span on a frozen PHerc. 332 object store."""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import statistics
import subprocess
import sys
import time

import numpy as np


def read_array(connection, uuid, key, description):
    chunks = []
    for tag in description["chunks"]:
        hashed = bytes.fromhex(tag)
        row = connection.execute("SELECT data FROM geometry_chunks WHERE hash=?", (hashed,)).fetchone()
        if row is None:
            row = connection.execute(
                "SELECT data FROM geometry_current_chunks WHERE object_uuid=? AND array_name=? AND hash=?",
                (uuid, key, hashed),
            ).fetchone()
        if row is None or hashlib.sha256(row[0]).hexdigest() != tag:
            raise ValueError(f"Geometry chunk failed verification for {key} {tag}")
        chunks.append(row[0])
    data = b"".join(chunks)
    if len(data) != description["byte_length"]:
        raise ValueError(f"Incorrect geometry byte count for {key}")
    arr = np.frombuffer(data, dtype=description["dtype"]).reshape(description["shape"])
    if arr.ndim != 2 or arr.shape[1] != 3:
        raise ValueError(f"Unexpected coordinate shape for {key}")
    return np.ascontiguousarray(arr, dtype=np.float32)


def geometry(database):
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as connection:
        version = connection.execute("SELECT schema_version, commit_sequence FROM store_manifest").fetchone()
        if version != (22, 5550):
            raise ValueError(f"Expected schema 22, revision 5550, received {version}")
        objects = []
        rows = connection.execute("""
            SELECT o.uuid, o.geometry_manifest, o.meta, f.control_point_count, f.line_point_count
            FROM objects o JOIN fibers f ON o.id=f.object_id
            WHERE o.state=0 AND o.kind='fiber' ORDER BY o.uuid
        """)
        for uuid, manifest, meta, controls, vertices in rows:
            if json.loads(meta)["coordinates"] != {"scale_factor": 1, "volume_uuid": "20251211183505"}:
                raise ValueError("Unexpected coordinate frame")
            arrays = json.loads(manifest)["arrays"]
            # At fit level zero the conversion casts to float32 and restores XYZ order.
            control = read_array(connection, uuid, "control_points", arrays["control_points"])
            line = read_array(connection, uuid, "line_points", arrays["line_points"])
            if (len(control), len(line)) != (controls, vertices):
                raise ValueError("Manifest and object index declare different sizes")
            objects.append((uuid, control, line))
    return objects


def measure(database, source):
    sys.path.insert(0, str(source.resolve()))
    from spiral_helpers import fiber_control_span
    objects = geometry(database)
    times = []
    digests = []
    for _ in range(4):
        elapsed = 0.0
        digest = hashlib.sha256()
        for uuid, controls, line in objects:
            start = time.perf_counter()
            span, offset, mapped = fiber_control_span(controls, line)
            elapsed += time.perf_counter() - start
            digest.update(uuid)
            digest.update(np.asarray((offset, len(span)), dtype="<i8").tobytes())
            digest.update(np.asarray(mapped, dtype="<i8").tobytes())
            digest.update(span.tobytes())
        times.append(elapsed)
        digests.append(digest.hexdigest())
    if len(set(digests)) != 1:
        raise ValueError("Output changed between repeats")
    return {"objects": len(objects), "controls": sum(len(v[1]) for v in objects),
            "vertices": sum(len(v[2]) for v in objects), "sha256": digests[0],
            "seconds": times, "median_seconds": statistics.median(times)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--sources", type=Path, help="Directory created by prepare_sources.py")
    parser.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(measure(args.db, args.worker)))
        return
    if not args.sources:
        parser.error("--sources is required")
    frozen = json.loads(Path(__file__).with_name("object-store-inputs.json").read_bytes())
    for name, metadata in frozen["files"].items():
        with (args.db.parent / name).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != metadata["sha256"]:
                raise ValueError(f"Incorrect frozen input {name}")
    if args.db.name != "objects-hosted-v22.vcobj":
        parser.error("--db must refer to the frozen database next to its WAL")
    results = {}
    for mode in ("stock", "fiber"):
        source = args.sources / mode / "spiral-fitting"
        cmd = [sys.executable, __file__, "--db", str(args.db), "--worker", str(source)]
        results[mode] = json.loads(subprocess.check_output(cmd))
    for key in ("objects", "controls", "vertices", "sha256"):
        if results["stock"][key] != results["fiber"][key]:
            raise ValueError(f"Stock and candidate differ for {key}")
    if results["stock"]["sha256"] != "74802434c58fefee58e87a76f8c9d76829a267a3bed26df0355e7af78d6c55bb":
        raise ValueError("Comparison differs from the original audit")
    report = json.dumps(results, indent=2)
    if args.output:
        args.output.write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()

