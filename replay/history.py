"""Read-only PHerc. 332 operator-revision check of the fitter control span.

Run with the CPU Python environment used by the final fiber replay:
  python replay/history.py --db PATH/objects-hosted-v22.vcobj \
      --stock PATH/sources/stock/spiral-fitting \
      --candidate PATH/sources/fiber/spiral-fitting --output result.json
The SQLite database and its published WAL must be together. Use a working copy of the database and WAL; SQLite may maintain its shared-memory index.
"""

import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

import numpy as np


NAME = "dj_20261021T180543008_000038"
REVISIONS = {
    28: "3d7a6a07d9044ac595100d9344a7e719",
    29: "0d6b8c506eeb4c92a328bfdb421a0d1d",
}
INTERMEDIATE_REVISIONS = (
    "905b484673994edb8f16ce1e572e782b",
)
EXPECTED_DB_SHA256 = "510bd65d2b1f005655d3ec0394ffa723d3f6f466018b52f03a9a910d1fa891e6"
EXPECTED_WAL_SHA256 = "9a9bee5d699ab04e6991eca8f8dd05c47a4b633e3b38fe289a9ebb2a83ab306c"


def sha256_file(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load_revision(connection, revision_hex, *, published_head=True):
    row = connection.execute(
        """SELECT g.uuid, g.object_uuid, g.parent_uuid, g.object_version,
                  g.created_by, g.created_at, g.content_hash,
                  g.manifest, o.name, o.kind, o.meta
           FROM geometry_revisions g JOIN objects o ON o.uuid=g.object_uuid
           WHERE g.uuid=?""", (bytes.fromhex(revision_hex),)
    ).fetchone()
    assert row is not None and row[8:10] == (NAME, "fiber")
    uuid, object_uuid, parent_uuid, version, author, created_at, content_hash, raw, _, _, meta = row
    manifest = json.loads(raw)
    assert manifest["coordinate_system"] == "source_xyz"
    assert json.loads(meta)["coordinates"] == {"scale_factor": 1, "volume_uuid": "20251211183505"}
    expected_chunks = {(key, index): bytes.fromhex(tag)
                       for key, desc in manifest["arrays"].items()
                       for index, tag in enumerate(desc["chunks"])}
    certified_chunks = {(key, index): tag for key, index, tag in connection.execute(
        "SELECT array_name, chunk_index, hash FROM geometry_revision_chunks WHERE revision_uuid=?", (uuid,)
    )}
    assert expected_chunks == certified_chunks, "Revision chunk index disagrees with complete manifest"
    arrays = {}
    for key, desc in manifest["arrays"].items():
        chunks = []
        for tag in desc["chunks"]:
            data_row = connection.execute("SELECT data FROM geometry_chunks WHERE hash=?", (bytes.fromhex(tag),)).fetchone()
            assert data_row is not None, f"Missing retained historic chunk {tag}"
            data = data_row[0]
            assert hashlib.sha256(data).hexdigest() == tag, f"Bad historic chunk {tag}"
            chunks.append(data)
        raw_array = b"".join(chunks)
        assert len(raw_array) == desc["byte_length"]
        array = np.frombuffer(raw_array, dtype=desc["dtype"]).reshape(desc["shape"])
        arrays[key] = array
    assert {"control_point_ids", "control_points", "line_points"}.issubset(arrays)
    assert arrays["control_points"].shape[1:] == (3,)
    assert arrays["line_points"].shape[1:] == (3,)
    version_row = connection.execute(
        """SELECT v.commit_seq, r.geometry_uuid
           FROM object_versions v JOIN object_revisions r ON r.uuid=v.revision_uuid
           WHERE v.object_uuid=? AND v.version=?""", (object_uuid, version)
    ).fetchone()
    assert version_row is not None
    if published_head:
        assert version_row[1] == uuid
    return {
        "uuid": uuid.hex(), "object_uuid": object_uuid.hex(),
        "parent_uuid": parent_uuid.hex() if parent_uuid else None,
        "version": version, "author": author, "created_at": created_at,
        "commit_sequence": version_row[0],
        "content_hash_recorded": content_hash.hex(),
        "array_shapes": {key: list(a.shape) for key, a in arrays.items()},
        "array_chunk_hashes": {key: desc["chunks"] for key, desc in manifest["arrays"].items()},
    }, arrays


def worker(db, source):
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as connection:
        connection.execute("PRAGMA query_only=ON")
        assert connection.execute("SELECT schema_version,commit_sequence FROM store_manifest").fetchone() == (22, 5550)
        records, arrays = {}, {}
        for version, revision_hex in REVISIONS.items():
            records[version], arrays[version] = load_revision(connection, revision_hex)
        assert records[28]["object_uuid"] == records[29]["object_uuid"]
        # Version 29 has an intervening retained geometry revision.
        intermediate = [load_revision(connection, h, published_head=False)[0]
                        for h in INTERMEDIATE_REVISIONS]
        chain = [records[28], *intermediate, records[29]]
        assert all(child["parent_uuid"] == parent["uuid"]
                   for parent, child in zip(chain, chain[1:]))
        assert [x["version"] for x in chain] == [28, 29, 29]
        assert (records[28]["commit_sequence"], records[29]["commit_sequence"]) == (5549, 5550)
        assert records[28]["author"] == records[29]["author"] == "dj"
    sys.path.insert(0, str(source.resolve()))
    from spiral_helpers import fiber_control_span
    checks = {}
    for version in REVISIONS:
        control = np.ascontiguousarray(arrays[version]["control_points"], dtype=np.float32)
        line = np.ascontiguousarray(arrays[version]["line_points"], dtype=np.float32)
        span, offset, indices = fiber_control_span(control, line)
        checks[version] = {
            "controls": len(control), "vertices": len(line),
            "control_xyz_float32_sha256": hashlib.sha256(control.tobytes()).hexdigest(),
            "line_xyz_float32_sha256": hashlib.sha256(line.tobytes()).hexdigest(),
            "span_offset": offset, "span_vertices": len(span),
            "control_line_indices": indices.tolist(),
            "trimmed_xyz_sha256": hashlib.sha256(span.tobytes()).hexdigest(),
        }
    return {"revision_records": records, "intermediate_revision": intermediate[0],
            "mapped": checks}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, required=True)
    p.add_argument("--stock", type=Path)
    p.add_argument("--candidate", type=Path)
    p.add_argument("--output", type=Path)
    p.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    args = p.parse_args()
    if args.worker:
        print(json.dumps(worker(args.db, args.worker)))
        return
    if not args.stock or not args.candidate or not args.output:
        p.error("--stock, --candidate, and --output are required")
    assert args.db.name == "objects-hosted-v22.vcobj"
    frozen = {"database": sha256_file(args.db), "wal": sha256_file(Path(str(args.db) + "-wal"))}
    assert frozen == {"database": EXPECTED_DB_SHA256, "wal": EXPECTED_WAL_SHA256}
    modes = {}
    for name, source in (("stock", args.stock), ("candidate", args.candidate)):
        modes[name] = json.loads(subprocess.check_output(
            [sys.executable, "-B", __file__, "--db", str(args.db), "--worker", str(source)],
            text=True,
        ))
    assert modes["stock"]["revision_records"] == modes["candidate"]["revision_records"]
    assert modes["stock"]["intermediate_revision"] == modes["candidate"]["intermediate_revision"]
    assert modes["stock"]["mapped"] == modes["candidate"]["mapped"]
    source_files = {
        name: {part: sha256_file(source / part) for part in
               (("spiral_helpers.py",) if name == "stock" else
                ("spiral_helpers.py", "fiber_trace_geometry.py"))}
        for name, source in (("stock", args.stock), ("candidate", args.candidate))
    }
    result = {"name": NAME, "store_file_sha256": frozen,
              "source_file_sha256": source_files,
              "revision_records": modes["stock"]["revision_records"],
              "intermediate_revision": modes["stock"]["intermediate_revision"],
              "mapped": modes["stock"]["mapped"],
              "stock_candidate_identical": True,
              "scope": "Two consecutive published object versions with complete geometry revision chain; fitter control span only. No link suggestion or full fit run."}
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"name": NAME, "versions": [28, 29], "matched": True,
                      "output": str(args.output)}, indent=2))


if __name__ == "__main__":
    main()
