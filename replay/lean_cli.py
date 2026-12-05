"""Confirm the standalone command works with only NumPy, SciPy and Click installed."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent

def hashes(folder):
    return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.glob("*.json")}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("python","completed","axis","output"):
        parser.add_argument("--"+key,required=True,type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Use normal Python mode.")
    python = args.python.resolve()
    check = "import importlib.metadata as m, importlib.util as u, json, sys; print(json.dumps({'packages':{d.metadata['Name'].lower(): d.version for d in m.distributions()},'python':sys.version.split()[0], 'torch_present':u.find_spec('torch') is not None}))"
    env_info = json.loads(subprocess.check_output([python,"-I","-B","-c",check]))
    assert not env_info["torch_present"]
    assert set(env_info["packages"]) - {"pip","setuptools","wheel","colorama"} == {"numpy","scipy","click"}
    work = args.output.resolve()
    work.mkdir(parents=True,exist_ok=False)
    reference = args.completed.resolve()
    data = reference/"cli/read/fibers"
    expected = json.loads((reference/"cli/replication.json").read_bytes())
    source_hashes = hashes(data)
    manifest = json.loads((HERE/"inputs-0332.json").read_bytes())
    assert {r["name"]:r["sha256"] for r in manifest["files"]} == source_hashes
    assert hashlib.sha256(args.axis.read_bytes()).hexdigest() == manifest["axis_sha256"]
    shutil.copytree(data,work/"fibers")
    args_end = ["fibers","--umbilicus",str(args.axis.resolve()),"--coordinate-scale","1","--report","links.json"]
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", CUDA_VISIBLE_DEVICES="")
    def cli(mode, options):
        source=reference/"sources"/mode/"spiral-fitting/bracket_fiber_links.py"
        return subprocess.run([python,"-I","-B",source,*args_end,*options],env=env,cwd=work,capture_output=True,text=True,encoding="utf-8",errors="replace")
    stock = cli("stock", [])
    assert stock.returncode != 0 and not (work/"links.json").exists()
    diagnostic = stock.stderr.strip().splitlines()[-1]
    assert diagnostic == "ModuleNotFoundError: No module named 'torch'", diagnostic
    dry = cli("fiber", [])
    assert dry.returncode == 0, dry.stderr
    report = json.loads((work/"links.json").read_bytes())
    full = json.loads((reference/"cli/0-stock.json").read_bytes())
    report.pop("fibers_dir");full.pop("fibers_dir")
    assert report == full and hashes(work/"fibers")==source_hashes
    applied=cli("fiber",["--apply","--backup-dir","backup"])
    assert applied.returncode == 0, applied.stderr
    assert expected["files"]["all_files"] == hashes(work/"fibers")
    assert expected["files"]["backups"] == hashes(work/"backup")
    assert hashes(data)==source_hashes
    result=dict(environment=env_info,upstream_exit=stock.returncode,upstream_error=diagnostic,patched_dry_exit=dry.returncode,
                patched_apply_exit=applied.returncode,normal_environment_report_matches=True,matched_annotations=len(source_hashes),
                matched_backups=len(expected["files"]["backups"]),links=len(report["links"]),verification_problems=report["problems"],
                scope="Standalone bracketing command only. The spiral fitter and regular integrated environment still use PyTorch.")
    (work/"lean-result.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result))
if __name__=="__main__":
    main()
