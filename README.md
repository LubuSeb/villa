# Preparing fiber links on PHerc. 332

Villa uses annotated papyrus fibers to constrain a spiral fit. The bracketing command looks for same-sheet links between horizontal and vertical traces. Preparing those links requires locating recorded control points on each trace. This change speeds up that step and allows the standalone command to start without importing the full fitter.

![One proposed link on the published traces, with runtime and memory measurements](results/pherc0332.png)

## Full command

On the December 5 Windows CPU run, all 255 archived PHerc. 332 annotation files and the published axis were supplied to the same command. It loaded 253 eligible fibers, considered 15 bracketed pairs, skipped 11 existing links and proposed four. A separate apply run for each build wrote to its own fresh copy. Both produced identical contents for all 255 annotations and all 20 backup files. The structural verifier reported zero problems. These are geometric link proposals for a human to inspect.

| Four paired runs per version | Upstream | Patched |
|---|---:|---:|
| Median elapsed time including Python startup, imports and reading the files | 8.85 s | 4.88 s |
| Median peak working set of the Python worker | 518 MiB | 313 MiB |
| Proposed links / modified files | 4 / 20 | 4 / 20 |

The complete packaged replay above used the final candidate and includes the new fitter regression test. Two earlier four-pair runs on the same production hunks also reduced median time, from 10.01 to 5.11 seconds and from 9.08 to 4.98 seconds. [Initial run](results/cli-initial.json) · [Repeat](results/cli-repeat.json)

The benchmark alternated run order in fresh processes on the same PC. The host file cache was uncontrolled. The memory measurement uses the largest individual worker’s Windows lifetime peak working set. The stored per-trial observations include report and console digests. The replay compares all written files as well as the dry-run report. For example, both builds chose line index 3291 on vertical trace `kb_20261019T182355177_000101` and 2765 on horizontal trace `lt_20261020T060604707_000091`. The figure projects their local paths into X–Z. [Trial results and per-file hashes](results/cli.json) · [Four proposed links](results/links.json) · [Console output](results/links.log) · [Public annotation collection](https://dl.ash2txt.org/other/annotators/0332_fibers/)

## Fitter checks

The fitter also uses this lookup when preparing fibers from the object store. The PHerc. 332 release at revision 5550 contained 307 active fiber objects, 20,206 control points and 889,526 trace vertices. The span calculation preserved every selected index, span offset and trimmed coordinate array. An additional comparison used 60 PHerc. 139 files (1,910 controls), with matching results in float32 and float64. These checks cover geometric preprocessing. The measurements do not establish a faster full optimization, better sheet assignments, or newly readable text. [Object-store replay](results/object-store.json) · [Two-scroll comparison](results/two-scrolls.json) · [Public object store](https://dl.ash2txt.org/other/annotators/fibers_db/PHerc0332/) · [PHerc. 139 input list](replay/inputs-0139.json)

## Implementation

When a control coincides with a unique vertex, an index on the trace’s widest coordinate axis finds it directly. Ambiguous or off-trace controls use the original squared-distance calculation one control at a time, retaining NumPy’s input dtype and first-index tie behavior. The fitter returns original trace indices even when its output polyline starts midway through the input. The standalone command imports the unchanged fiber classifier from the small geometry module. Both the smaller import and the bounded lookup contribute to the command-level result. Highly irregular or off-trace controls can require a full scan for each control.

The [patch](fiber.patch) is based on [Villa `f761247`](https://github.com/ScrollPrize/villa/tree/f76124709b200dd6ba411bf048378f5761795f89). The tested candidate is `6652f010fc3e169c2b475706749467eaaa1598d0`. The 11 focused test cases include full command behavior, ambiguous nearest vertices, original line indices after trimming and near-zero numeric ties. The existing proposal and output formats are preserved.

## Reproduce

Use Git and Python 3.14 with NumPy, SciPy, CPU PyTorch, tqdm, Click, pytest and psutil. The tested versions were Python 3.14.6, NumPy 2.5.4, SciPy 1.18.1, PyTorch 2.11.0+cpu, tqdm 4.70.1, Click 8.5.1, pytest 9.2.0 and psutil 7.2.2. The replay creates an output directory, reads pinned source files from the local Villa repository, applies the patch to an isolated copy, runs the tests, downloads and verifies the 255 input files and axis, and exercises both dry-run and apply on disposable copies. Allow at least 3 GB of free space. Run from this benchmark directory.

```sh
git clone --filter=blob:none --no-checkout https://github.com/ScrollPrize/villa.git villa
python reproduce.py --repo villa --work run-pherc0332
```

An existing download can be reused with `--annotations PATH_TO_255_JSON_FILES --axis PATH_TO_AXIS_JSON`. To include the supplementary comparisons, add `--pherc139 PATH_TO_60_JSON_FILES` and/or `--db PATH_TO/objects-hosted-v22.vcobj`. The latter requires the matching WAL beside the database and extra space for a working copy. Source URLs and SHA-256 values are in the [PHerc. 332 manifest](replay/inputs-0332.json), [PHerc. 139 manifest](replay/inputs-0139.json) and [object-store manifest](replay/object-store-inputs.json). The example links JSON uses a portable input-directory label. Digests for the unedited reports in a replay depend on its absolute working directory.

The source code and patch follow [Villa’s MIT license](LICENSE). Original scroll annotations remain available from the linked project data sources.
