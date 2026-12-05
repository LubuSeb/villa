"""Change one span tag on a copy of the real dataset, then rerun Villa's full CLI."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import statistics
from replay_fibers import run_cli

HERE = Path(__file__).resolve().parent
TRACE = "kb_20261019T182355177_000101.json"
VERTEX = 3291

def read(path):
    return json.loads(path.read_bytes())

def file_hashes(folder):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.glob("*.json")}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("sources","annotations","axis","output"):
        parser.add_argument("--"+name, required=True, type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Use normal Python mode to enable equality checks.")
    work = args.output.resolve()
    work.mkdir(parents=True, exist_ok=False)
    folder = work / "run"
    fibers = folder / "fibers"
    shutil.copytree(args.annotations, fibers)
    manifest = read(HERE / "inputs-0332.json")
    original_hashes = file_hashes(fibers)
    assert original_hashes == {v["name"]:v["sha256"] for v in manifest["files"]}
    axis = args.axis.resolve()
    assert hashlib.sha256(axis.read_bytes()).hexdigest() == manifest["axis_sha256"]
    sources = {"stock": args.sources.resolve()/"stock/spiral-fitting", "candidate": args.sources.resolve()/"fiber/spiral-fitting"}
    def cli(mode, stage, directory, apply=False):
        return run_cli(sources[mode], mode, stage, directory, axis, work, apply)

    _, original = cli("stock","original",folder)
    assert cli("candidate","original",folder)[1] == original
    matched = [x for x in original["links"] if x["vertical"] == TRACE and x["vertical_line_index"] == VERTEX]
    assert len(original["links"]) == 4 and len(matched) == 1
    target = fibers / TRACE
    doc = read(target)
    assert doc["version"] == 4
    indices = [doc["line_points"].index(cp["position"]) for cp in doc["control_points"]]
    entry = next(i for i,(start,end) in enumerate(zip(indices,indices[1:])) if start < VERTEX < end)
    assert indices[entry:entry+2] == [2874,3499]
    span = doc["control_points"][entry]["segment_to_next"]
    assert span.get("tags",[]) == []
    span["tags"] = ["gap"]
    target.write_text(json.dumps(doc,ensure_ascii=False),encoding="utf-8")
    edited_hashes = file_hashes(fibers)
    assert [k for k in edited_hashes if edited_hashes[k] != original_hashes[k]] == [TRACE]

    expected = [link for link in original["links"] if link != matched[0]]
    reference = None
    runs = []
    for trial,order in enumerate([("stock","candidate"),("candidate","stock"),("candidate","stock"),("stock","candidate")]):
        for mode in order:
            row, report = cli(mode,"edited-"+str(trial),folder)
            assert report["links"] == expected and not report["problems"]
            diagnostic = (work/f"edited-{trial}-{mode}.log").read_text(encoding="utf-8")
            assert "inside a gap span (skipped): 1" in diagnostic
            if reference is None:
                reference = report
            assert report == reference
            runs.append({k:row[k] for k in ("trial","mode","seconds","peak_bytes","report_sha256","log_sha256")})
    assert len({r["report_sha256"] for r in runs}) == len({r["log_sha256"] for r in runs}) == 1
    writes = {}
    for mode in sources:
        apply_dir = work / ("apply-"+mode)
        shutil.copytree(fibers, apply_dir/"fibers")
        _,report = cli(mode,"apply",apply_dir,True)
        assert report == reference
        after = file_hashes(apply_dir/"fibers")
        backups = file_hashes(apply_dir/"backup")
        changed = sorted(k for k in after if after[k] != edited_hashes[k])
        assert set(after) == set(edited_hashes)
        assert set(changed) == set(backups) == set(report["files"])
        assert all(backups[k] == edited_hashes[k] for k in changed)
        writes[mode] = (after,backups)
    assert writes["stock"] == writes["candidate"]
    assert original_hashes == file_hashes(args.annotations)
    medians = {mode:{k:statistics.median(r[k] for r in runs if r["mode"]==mode) for k in ("seconds","peak_bytes")} for mode in sources}
    result = dict(input_files=len(original_hashes),edit={"file":TRACE,"start_vertex":indices[entry],"end_vertex":indices[entry+1],"tag":"gap","source_sha256":original_hashes[TRACE],"edited_sha256":edited_hashes[TRACE]},
                  removed_link=matched[0],remaining_links=expected,original_links=len(original["links"]),edited_links=len(expected),
                  matched_output_files=len(writes["stock"][0]),matched_backups=len(writes["stock"][1]),verified_input_unchanged=True,verification_problems=reference["problems"],medians=medians,runs=runs)
    (work/"edit-results.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:result[k] for k in ("original_links","edited_links","matched_output_files","matched_backups","medians")}),flush=True)
if __name__=="__main__":
    main()
