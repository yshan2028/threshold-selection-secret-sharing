#!/usr/bin/env python3
"""Compare a rerun output folder with the retained results, file by file.

Usage: compare_outputs.py RETAINED RERUN [--summary FILE]

Every file must exist in both folders. CSV and JSON files are compared value
by value (relative tolerance 1e-12); every field takes part except those
listed in ALLOWED, which record run time, output paths, software versions or
hashes of files that are themselves compared. Text files must be identical
except the version lines in ALLOWED_LINES. PNG figures must have the same size
and differ by at most PIXEL_TOLERANCE intensity levels per channel (Docker
reruns are pixel-identical; the tolerance covers anti-aliasing on other
platforms). PDF and TIFF files are checked only for presence, because they
embed font and file metadata. Exit code 0 only if all files match.
"""

import argparse
import csv
import fnmatch
import hashlib
import json
import sys
from pathlib import Path

# (file pattern, JSON field pattern) pairs that may differ between runs.
ALLOWED = [
    ("primary/*/run_record.json", "artifacts.output_dir"),
    ("primary/*/run_record.json", "artifacts.files.*"),
    ("primary/*/run_record.json", "environment.command"),
    ("primary/*/run_record.json", "environment.completed_at_utc"),
    ("primary/*/run_record.json", "environment.elapsed_seconds"),
    ("primary/*/run_record.json", "environment.platform"),
    ("primary/*/run_record.json", "environment.python"),
    ("heldout/*/run_record.json", "elapsed_seconds"),
    ("heldout/*/run_record.json", "python"),
    ("heldout/*/summary.json", "numpy"),
    ("sensitivity/*/run_record.json", "elapsed_seconds"),
    ("sensitivity/*/run_record.json", "python"),
    ("seed_comparison/comparison.json", "primary_dir"),
    ("seed_comparison/comparison.json", "second_dir"),
    ("run_info.json", "*"),
]
# (file pattern, line prefix): text lines that record software versions.
ALLOWED_LINES = [("independent_checks.txt", "Python ")]
PRESENCE_ONLY = ("*.pdf", "*.tiff")
TOLERANCE = 1e-12
PIXEL_TOLERANCE = 1


def allowed(rel, path):
    return any(
        fnmatch.fnmatch(rel, pattern) and fnmatch.fnmatch(path, field)
        for pattern, field in ALLOWED
    )


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def same(a, b):
    if a == b:
        return True
    if isinstance(a, bool) or isinstance(b, bool):
        return False
    x, y = num(a), num(b)
    if x is None or y is None:
        return False
    return abs(x - y) <= TOLERANCE * max(1.0, abs(x), abs(y))


def walk(a, b, path, rel, out):
    if allowed(rel, path):
        return
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b), key=str):
            walk(
                a.get(k, "<missing>"),
                b.get(k, "<missing>"),
                f"{path}.{k}" if path else str(k),
                rel,
                out,
            )
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append((path, f"{len(a)} items", f"{len(b)} items"))
            return
        for i, (x, y) in enumerate(zip(a, b)):
            walk(x, y, f"{path}[{i}]", rel, out)
    elif not same(a, b):
        out.append((path, a, b))


def png_difference(a, b):
    """Largest per-channel difference between two PNG files (None if sizes differ)."""
    from PIL import Image, ImageChops

    with Image.open(a) as ia, Image.open(b) as ib:
        if ia.size != ib.size or ia.mode != ib.mode:
            return None
        extrema = ImageChops.difference(ia, ib).getextrema()
    if isinstance(extrema[0], int):
        extrema = [extrema]
    return max(high for _, high in extrema)


def text_lines(path, rel):
    prefixes = [p for pattern, p in ALLOWED_LINES if fnmatch.fnmatch(rel, pattern)]
    lines = path.read_text().splitlines()
    return [line for line in lines if not any(line.startswith(p) for p in prefixes)]


def compare_file(a, b, rel):
    if any(fnmatch.fnmatch(rel, pattern) for pattern in PRESENCE_ONLY):
        return "present", []
    if a.suffix == ".json":
        out = []
        walk(json.loads(a.read_text()), json.loads(b.read_text()), "", rel, out)
        return "values", out
    if a.suffix == ".csv":
        with a.open(newline="") as f:
            ra = list(csv.DictReader(f))
        with b.open(newline="") as f:
            rb = list(csv.DictReader(f))
        out = []
        if ra and rb and list(ra[0]) != list(rb[0]):
            out.append(("header", list(ra[0]), list(rb[0])))
        walk(ra, rb, "", rel, out)
        return "values", out
    if a.suffix == ".png":
        diff = png_difference(a, b)
        ok = diff is not None and diff <= PIXEL_TOLERANCE
        return "pixels", [] if ok else [("max pixel difference", 0, diff)]
    if any(fnmatch.fnmatch(rel, pattern) for pattern, _ in ALLOWED_LINES):
        la, lb = text_lines(a, rel), text_lines(b, rel)
        return "lines", [] if la == lb else [("text", len(la), len(lb))]
    ha = hashlib.sha256(a.read_bytes()).hexdigest()
    hb = hashlib.sha256(b.read_bytes()).hexdigest()
    return "bytes", [] if ha == hb else [("sha256", ha, hb)]


def compare(old, new):
    files = sorted(
        {p.relative_to(old).as_posix() for p in old.rglob("*") if p.is_file()}
        | {p.relative_to(new).as_posix() for p in new.rglob("*") if p.is_file()}
    )
    report = {"retained": str(old), "rerun": str(new), "files": {}, "ok": True}
    if not files:
        report["ok"] = False
        report["error"] = "no files found"
    for rel in files:
        a, b = old / rel, new / rel
        if not a.exists() or not b.exists():
            status = {
                "status": "missing-in-rerun" if a.exists() else "missing-in-retained"
            }
        else:
            how, diffs = compare_file(a, b, rel)
            status = {
                "status": "same" if not diffs else "different",
                "compared_by": how,
            }
            if diffs:
                status["n_differences"] = len(diffs)
                status["first_differences"] = [
                    {"where": w, "retained": str(x)[:120], "rerun": str(y)[:120]}
                    for w, x, y in diffs[:5]
                ]
        report["files"][rel] = status
        if status["status"] != "same":
            report["ok"] = False
    counts = {}
    for s in report["files"].values():
        counts[s["status"]] = counts.get(s["status"], 0) + 1
    report["counts"] = counts
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("retained", type=Path, help="retained results folder")
    parser.add_argument("rerun", type=Path, help="new output folder")
    parser.add_argument("--summary", type=Path, help="write the full report as JSON")
    args = parser.parse_args(argv)
    if not args.retained.is_dir() or not args.rerun.is_dir():
        print(f"FAIL: folder not found ({args.retained} or {args.rerun})")
        return 1
    report = compare(args.retained, args.rerun)
    for rel, s in report["files"].items():
        if s["status"] != "same":
            print(f"{s['status'].upper()} {rel}")
            for d in s.get("first_differences", []):
                print(f"    {d['where']} | {d['retained']} | {d['rerun']}")
    if args.summary:
        args.summary.write_text(json.dumps(report, indent=2) + "\n")
    print(("PASS" if report["ok"] else "FAIL") + " " + json.dumps(report["counts"]))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
