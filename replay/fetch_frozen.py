"""Fetch the frozen PHerc0332 annotation release and reference axis."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import time
from urllib.request import urlopen


def fetch(url, target, known_hash):
    if target.is_file() and sha256(target.read_bytes()).hexdigest() == known_hash:
        return
    for attempt in range(3):
        try:
            with urlopen(url, timeout=30) as response:
                raw = response.read()
            break
        except OSError:
            if attempt == 2:
                raise
            time.sleep(1 + attempt)
    if sha256(raw).hexdigest() != known_hash:
        raise ValueError(f"Published bytes changed for {url}")
    temp = target.with_suffix(target.suffix + ".partial")
    temp.write_bytes(raw)
    temp.replace(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, default=Path(__file__).with_name("inputs-0332.json"))
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_bytes())
    folder = args.out / "fibers"
    folder.mkdir(parents=True, exist_ok=True)
    fetch(manifest["axis"], args.out / "axis.json", manifest["axis_sha256"])

    def annotation(record):
        name = record["name"]
        if Path(name).name != name:
            raise ValueError("Invalid annotation filename")
        fetch(manifest["url"] + name, folder / name, record["sha256"])

    with ThreadPoolExecutor(max_workers=3) as pool:
        for _ in pool.map(annotation, manifest["files"]):
            pass
    print(f"Verified {len(manifest['files'])} annotation files and the reference axis.")

