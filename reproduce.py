"""Replay the published PHerc. 332 example in a fresh directory. Originals stay untouched."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
REPLAY = HERE / "replay"
BASE = "f76124709b200dd6ba411bf048378f5761795f89"
PATCH_SHA = "e2ce1522aff08634183616579fddc8e88eb6aeb166d026b49385a47fc0813e10"
MODULES = (
    "bracket_fiber_links", "config", "devices", "fit_session", "geom_utils",
    "lasagna_source", "sample_spiral", "spiral_helpers", "surface_orientation",
    "tifxyz", "umbilicus", "vc3d_fiber_format_adapter",
)

def checked(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)

def materialize(repo, work):
    stock = work / "sources" / "stock"
    patched = work / "sources" / "fiber"
    files = [f"spiral-fitting/{module}.py" for module in MODULES]
    files += ["spiral-fitting/tests/test_bracket_fiber_links.py",
              "vesuvius/src/vc3d_fiber_format/__init__.py"]
    archive = subprocess.check_output(["git", "-C", str(repo), "archive", "--format=zip", BASE, "--", *files])
    with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
        for name in files:
            destination = stock / name
            destination.parent.mkdir(exist_ok=True, parents=True)
            destination.write_bytes(bundle.read(name))
    shutil.copytree(stock, patched)
    patch = HERE / "fiber.patch"
    if hashlib.sha256(patch.read_bytes()).hexdigest() != PATCH_SHA:
        raise ValueError("Unexpected patch digest")
    checked("git", "-C", str(patched), "init", "-q")
    checked("git", "-C", str(patched), "apply", "--check", "--whitespace=error-all", str(patch))
    checked("git", "-C", str(patched), "apply", str(patch))
    return stock / "spiral-fitting", patched / "spiral-fitting"

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path, help="Villa clone containing the pinned base")
    parser.add_argument("--work", required=True, type=Path, help="New output directory")
    parser.add_argument("--annotations", type=Path, help="Existing frozen PHerc. 332 annotation folder")
    parser.add_argument("--axis", type=Path, help="Existing frozen PHerc. 332 axis")
    parser.add_argument("--pherc139", type=Path, help="Optional frozen 60-file PHerc. 139 folder")
    parser.add_argument("--db", type=Path, help="Optional frozen PHerc. 332 database next to its WAL")
    parser.add_argument("--edit-and-rerun", action="store_true", help="Repeat the complete CLI after a controlled gap-tag edit on a separate input copy")
    args = parser.parse_args()
    if bool(args.annotations) != bool(args.axis):
        parser.error("--annotations and --axis go together")
    if not __debug__ or os.environ.get("PYTHONOPTIMIZE"):
        parser.error("Use normal Python mode so all equality checks run")
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=False)
    os.environ.update(CUDA_VISIBLE_DEVICES="", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
                      MKL_NUM_THREADS="1", PYTHONDONTWRITEBYTECODE="1")
    stock, patched = materialize(args.repo.resolve(), work)
    py = sys.executable
    checked(py, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider",
            str(patched / "tests/test_bracket_fiber_links.py"), str(patched / "tests/test_fiber_control_span.py"))
    ann, axis = args.annotations, args.axis
    if ann is None:
        checked(py, "-B", REPLAY / "fetch_frozen.py", "--out", work / "inputs")
        ann, axis = work / "inputs/fibers", work / "inputs/axis.json"
    checked(py, "-B", REPLAY / "replay_fibers.py", "--stock", stock, "--candidate", patched,
            "--data", ann, "--axis", axis, "--manifest", REPLAY / "inputs-0332.json", "--output", work / "cli")
    if args.edit_and_rerun:
        checked(py, "-B", REPLAY / "edit_and_rerun.py", "--sources", work / "sources",
                "--annotations", ann, "--axis", axis, "--output", work / "edited")
    if args.pherc139:
        manifest = json.loads((REPLAY / "inputs-0139.json").read_bytes())
        expected = {r["name"]:r["sha256"] for r in manifest["rows"]}
        found = {f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in args.pherc139.glob("*.json")}
        if found != expected:
            raise ValueError("PHerc. 139 inputs differ from the 60 frozen files")
        checked(py, "-B", REPLAY / "validate_fitter.py", "--stock", stock, "--candidate", patched,
                "--pherc139", args.pherc139, "--pherc332", ann, "--output", work / "two-scrolls.json")
    if args.db:
        # SQLite can create or update a shared-memory index even with a read-only connection.
        db_dir = work / "object-store"
        db_dir.mkdir()
        for suffix in ("", "-wal"):
            source = args.db.parent / (args.db.name + suffix)
            shutil.copyfile(source, db_dir / source.name)
        checked(py, "-B", REPLAY / "replay_object_store.py", "--sources", work / "sources",
                "--db", db_dir / args.db.name, "--output", work / "object-store.json")
    print("Verified results in", work)
if __name__ == "__main__":
    main()
