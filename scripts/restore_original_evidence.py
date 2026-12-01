"""Reassemble the checked historical archive and restore its original trial paths."""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import shutil
import tempfile
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "AfterClick" / "evidence"


def checksum(path):
    digest = sha256()
    with path.open("rb") as handle:
        while block := handle.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def restore_archive():
    parts = EVIDENCE / "archive-parts"
    manifest = json.loads((parts / "manifest.json").read_text())
    archive = EVIDENCE / manifest["archive"]
    if archive.is_file() and checksum(archive) == manifest["sha256"]:
        return archive
    total = sha256()
    with tempfile.NamedTemporaryFile(dir=EVIDENCE, delete=False) as temp:
        temporary = Path(temp.name)
    try:
        with temporary.open("wb") as output:
            for descriptor in manifest["parts"]:
                part = parts / descriptor["name"]
                if part.stat().st_size != descriptor["size"] or checksum(part) != descriptor["sha256"]:
                    raise ValueError(f"Archive part failed verification: {part.name}")
                with part.open("rb") as stream:
                    while block := stream.read(1024 * 1024):
                        total.update(block)
                        output.write(block)
        if total.hexdigest() != manifest["sha256"]:
            raise ValueError("Reconstructed archive failed verification")
        temporary.replace(archive)
    finally:
        temporary.unlink(missing_ok=True)
    return archive


def restore_runs(archive):
    with (EVIDENCE / "history" / "index.csv").open(newline="") as index:
        sources = {
            row["trial"]: next(source for source in json.loads(row["sources"]) if "!/" not in source)
            for row in csv.DictReader(index)
        }

    with ZipFile(archive) as evidence:
        for entry in evidence.infolist():
            relative = Path(entry.filename)
            if entry.is_dir() or relative.parts[0] != "trials":
                continue
            _, trial, *filename = relative.parts
            path = (ROOT / sources[trial] / Path(*filename)).resolve()
            if not path.is_relative_to(ROOT):
                raise ValueError(f"Trial entry leaves the checkout: {entry.filename}")
            if path.exists():
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            with evidence.open(entry) as source, path.open("xb") as target:
                shutil.copyfileobj(source, target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expand-runs", action="store_true", help="Restore historical browser logs and screenshots to their indexed paths")
    args = parser.parse_args()
    archive = restore_archive()
    if args.expand_runs:
        restore_runs(archive)
    print(archive)


if __name__ == "__main__":
    main()
