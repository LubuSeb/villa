"""Draw the controlled PHerc. 332 gap-tag replay from its two JSON summaries.

Requires Pillow. Example:
  python plot_edit_comparison.py --before results/cli.json \
      --after results/edit-results.json --output controlled-edit.png
"""

import argparse
import json
from pathlib import Path
from statistics import median

from PIL import Image, ImageDraw, ImageFont


WIDTH, HEIGHT = 1500, 900
INK = "#172b39"
MUTED = "#536b7a"
STOCK = "#d27035"
PATCHED = "#087f85"
GRID = "#d5e0e5"
PAPER = "#f6fafb"


def font(size, bold=False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    try:
        return ImageFont.truetype(name, size)
    except OSError:
        return ImageFont.load_default(size=size)


def validated(path, *, edited):
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["input_files"] == 255 and not data["verification_problems"]
    runs = {mode: [r for r in data["runs"] if r["mode"] == mode]
            for mode in ("stock", "candidate")}
    for mode, group in runs.items():
        assert len(group) == 4 and len({str(r["trial"]) for r in group}) == 4
        assert all(r["seconds"] > 0 for r in group)
        assert abs(median(r["seconds"] for r in group) - data["medians"][mode]["seconds"]) < 1e-8
    assert len({r["report_sha256"] for group in runs.values() for r in group}) == 1
    assert len({r["log_sha256"] for group in runs.values() for r in group}) == 1
    if edited:
        assert data["original_links"] == 4 and data["edited_links"] == 3
        assert data["edit"]["tag"] == "gap" and data["verified_input_unchanged"]
        assert data["matched_output_files"] == 255 and data["matched_backups"] == 17
    else:
        assert data["links"] == 4
    return data, runs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    before, before_runs = validated(args.before, edited=False)
    after, after_runs = validated(args.after, edited=True)

    image = Image.new("RGB", (WIDTH, HEIGHT), PAPER)
    draw = ImageDraw.Draw(image)
    draw.text((65, 43), "Fiber-link planning after marking a gap",
              font=font(39, True), fill=INK)
    draw.text((66, 104), "PHerc. 332  |  255 published annotations  |  Windows CPU  |  four runs per version and condition",
              font=font(20), fill=MUTED)

    draw.rounded_rectangle((64, 158, 1436, 234), radius=13, fill="#e5f1f1")
    draw.text((91, 178), "4 suggested links on the original input", font=font(23, True), fill=INK)
    draw.line((609, 196, 641, 196), fill=PATCHED, width=5)
    draw.polygon(((641, 186), (657, 196), (641, 206)), fill=PATCHED)
    draw.text((680, 178), "3 suggested links after marking a gap", font=font(23, True), fill=INK)
    draw.text((69, 250), "Elapsed time for the complete bracketing command (seconds)",
              font=font(19), fill=MUTED)

    x0, x1, maximum = 330, 1230, 12.0
    def x(seconds):
        return x0 + (x1 - x0) * seconds / maximum

    panels = [
        ("Original published inputs", before_runs, before, 300, 382, 455),
        ("After marking one gap", after_runs, after, 530, 612, 685),
    ]
    for heading, runs, summary, title_y, stock_y, candidate_y in panels:
        draw.rounded_rectangle((64, title_y - 10, 1436, candidate_y + 55),
                               radius=14, fill="white", outline=GRID, width=2)
        draw.text((87, title_y + 7), heading, font=font(23, True), fill=INK)
        for value in range(0, 13, 2):
            xx = round(x(value))
            draw.line((xx, title_y + 63, xx, candidate_y + 29), fill=GRID, width=2)
            if title_y == 530:
                draw.text((xx - 7, 756), str(value), font=font(17), fill=MUTED)
        for mode, y, color, label in (("stock", stock_y, STOCK, "Upstream"),
                                      ("candidate", candidate_y, PATCHED, "Patched")):
            draw.text((91, y - 16), label, font=font(23, True), fill=color)
            for i, run in enumerate(sorted(runs[mode], key=lambda r: str(r["trial"]))):
                xx, yy = x(run["seconds"]), y + (-12, -4, 4, 12)[i]
                draw.ellipse((xx - 7, yy - 7, xx + 7, yy + 7), fill=color,
                             outline="white", width=2)
            med = summary["medians"][mode]["seconds"]
            xx = x(med)
            draw.line((xx, y - 27, xx, y + 27), fill=INK, width=3)
            draw.text((1260, y - 15), f"{med:.2f} s", font=font(23, True), fill=INK)

    draw.text((330, 787), "Each dot is one run. The line marks the median.",
              font=font(19), fill=MUTED)
    draw.text((69, 837),
              "Controlled edit on one released JSON trace. Outputs match within each condition.",
              font=font(18), fill=MUTED)
    draw.text((69, 862),
              "After the edit: all 255 output files and 17 backups matched across versions. Link geometry was not independently judged.",
              font=font(17), fill=MUTED)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    image.save(args.output)
    print(args.output)


if __name__ == "__main__":
    main()
