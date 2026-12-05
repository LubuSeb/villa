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

## After editing a trace annotation

On a copy of the complete PHerc. 332 collection, the replay added the existing `gap` tag to one span of vertical fiber `kb_20261019T182355177_000101`. Its bounding controls were at vertices 2874 and 3499. One original link used vertex 3291, inside this interval. Both commands dropped exactly that suggestion and preserved the other three in their original order. Applying the new plan produced identical contents for all 255 annotations and 17 backups.

| Same edited input, four paired runs | Upstream | Patched |
|---|---:|---:|
| Median time from launching the command to the completed report | 9.67 s | 5.23 s |
| Median peak Python worker memory | 519 MiB | 313 MiB |

![Measured runtimes and suggested link counts before and after the annotation edit](results/controlled-edit.png)

This is a controlled file edit using Villa's existing gap filter. The published trace and original input files were preserved. The timings cover the command line. The CT overlay below identifies the endpoints of the affected proposal on the original input. It uses the two independently written annotation copies, a single native X–Y slice and identical contrast. [Edited report](results/edited-links.log) · [Measurements and equality checks](results/edit-results.json) · [Overlay coordinates and CT chunk hashes](results/ct-comparison.json)

![The two original proposed endpoints on the same PHerc. 332 CT slice, before and after the patch](results/pherc0332-before-after.png)

## Running the standalone tool without PyTorch

Starting with a clean Python 3.14.6 environment, we installed only NumPy 2.5.4, SciPy 1.18.1 and Click 8.5.1. Upstream exited while importing PyTorch. The patched command completed both a dry run and an apply on the complete unedited collection. Its report, 255 output annotations and 20 backups matched the normal full-environment replay. This enables an annotator with a Villa source checkout to run the link planner separately from the training environment. The full spiral fitter continues to use PyTorch. [Environment and result](results/lean-result.json)

To try the patched CLI in a clean Python environment, install those three packages and run the following command from the patched Villa checkout with the published annotation directory and its matching axis:

```sh
python spiral-fitting/bracket_fiber_links.py FIBERS --umbilicus AXIS.json --coordinate-scale 1 --report links.json
```

## Fitter checks

The fitter also uses this lookup when preparing fibers from the object store. The PHerc. 332 release at revision 5550 contained 307 active fiber objects, 20,206 control points and 889,526 trace vertices. The span calculation preserved every selected index, span offset and trimmed coordinate array. An additional comparison used 60 PHerc. 139 files (1,910 controls), with matching results in float32 and float64. These checks cover geometric preprocessing. The measurements do not establish a faster full optimization, better sheet assignments, or newly readable text. [Object-store replay](results/object-store.json) · [Two-scroll comparison](results/two-scrolls.json) · [Public object store](https://dl.ash2txt.org/other/annotators/fibers_db/PHerc0332/) · [PHerc. 139 input list](replay/inputs-0139.json)

A separate historical check used consecutive published versions 28 and 29 of a PHerc. 332 object-store fiber. Its line went from 2,533 to 2,958 vertices while its 18 controls stayed fixed. The last control moved from trace index 2524 to 2707. Upstream and patched fitter lookups agreed on every index, offset and trimmed coordinate at both versions. This check compares real recorded geometry revisions. The controlled gap-tag test above exercises the complete bracketing command on its separate JSON input collection. [Revision records and coordinate digests](results/history.json)

## Implementation

When a control coincides with a unique vertex, an index on the trace’s widest coordinate axis finds it directly. Ambiguous or off-trace controls use the original squared-distance calculation one control at a time, retaining NumPy’s input dtype and first-index tie behavior. The fitter returns original trace indices even when its output polyline starts midway through the input. The standalone command imports the unchanged fiber classifier from the small geometry module. Both the smaller import and the bounded lookup contribute to the command-level result. Highly irregular or off-trace controls can require a full scan for each control.

The [patch](fiber.patch) is based on [Villa `f761247`](https://github.com/ScrollPrize/villa/tree/f76124709b200dd6ba411bf048378f5761795f89). The tested candidate is `6652f010fc3e169c2b475706749467eaaa1598d0`. The 11 focused test cases include full command behavior, ambiguous nearest vertices, original line indices after trimming and near-zero numeric ties. The existing proposal and output formats are preserved.

## Reproduce

Use Git and Python 3.14 with NumPy, SciPy, CPU PyTorch, tqdm, Click, pytest and psutil. The tested versions were Python 3.14.6, NumPy 2.5.4, SciPy 1.18.1, PyTorch 2.11.0+cpu, tqdm 4.70.1, Click 8.5.1, pytest 9.2.0 and psutil 7.2.2. The replay creates an output directory, reads pinned source files from the local Villa repository, applies the patch to an isolated copy, runs the tests, downloads and verifies the 255 input files and axis, and exercises both dry-run and apply on disposable copies. Allow at least 3 GB of free space. Run from this benchmark directory.

```sh
git clone --filter=blob:none --no-checkout https://github.com/ScrollPrize/villa.git villa
python reproduce.py --repo villa --work run-pherc0332 --edit-and-rerun
```

An existing download can be reused with `--annotations PATH_TO_255_JSON_FILES --axis PATH_TO_AXIS_JSON`. To include the supplementary comparisons, add `--pherc139 PATH_TO_60_JSON_FILES` and/or `--db PATH_TO/objects-hosted-v22.vcobj`. The latter requires the matching WAL beside the database and extra space for a working copy. Source URLs and SHA-256 values are in the [PHerc. 332 manifest](replay/inputs-0332.json), [PHerc. 139 manifest](replay/inputs-0139.json) and [object-store manifest](replay/object-store-inputs.json). The example links JSON uses a portable input-directory label. Digests for the unedited reports in a replay depend on its absolute working directory.

After a normal replay, verify the clean-environment result using a separate Python environment with only NumPy, SciPy and Click installed. Supply the executable of that environment to the check below. The optional history and CT checks read the database working copy made by the `--db` replay. The CT image script uses Pillow.

```sh
python replay/lean_cli.py --python LEAN_PYTHON --completed run-pherc0332 --axis AXIS.json --output lean-check
python replay/history.py --db run-pherc0332/object-store/objects-hosted-v22.vcobj --stock run-pherc0332/sources/stock/spiral-fitting --candidate run-pherc0332/sources/fiber/spiral-fitting --output history.json
python replay/ct_example.py --cli run-pherc0332/cli --db run-pherc0332/object-store/objects-hosted-v22.vcobj --out ct-example
python replay/plot_edit_comparison.py --before results/cli.json --after results/edit-results.json --output controlled-edit.png
```

The source code and patch follow [Villa’s MIT license](LICENSE). Original scroll annotations and CT data remain available from the Vesuvius Challenge. [PHerc. 332 CT volume metadata](https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com/PHerc0332/volumes/20251211183505-2.399um-0.2m-78keV-masked.zarr/.zattrs)
