"""Create and byte-check a small allowlisted deployment ZIP with no credentials."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_NAMES = (
    "threshold_rule.py", "local_nodes_service.py", "local_nodes_comparators.py",
    "run_local_nodes.py", "check_local_nodes.py", "cloud_custodian.py",
    "cloud_transport.py", "run_cloud_pilot.py", "check_cloud_pilot.py",
    "deploy_cloud_bundle.py", "cloud_local_rehearsal.py", "cloud_budget.py",
    "build_cloud_bundle.py",
)
FILES = [f"scripts/{name}" for name in SCRIPT_NAMES] + [
    "cloud/README.md", "cloud/protocol.md", "cloud/pilot.json",
    "cloud/inventory.example.json", "cloud/budget.template.json",
    "cloud/Dockerfile.rehearsal", "cloud/rehearsal-entrypoint.sh"]


def build(output):
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    root = output / "bundle"
    root.mkdir()
    hashes = {}
    for name in FILES:
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)
        hashes[name] = hashlib.sha256(target.read_bytes()).hexdigest()
    manifest = {"schema": "paper2-cloud-bundle/1", "files": hashes,
                "scope": "source/configuration only; no data, results, author details or credentials"}
    (root / "MANIFEST.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    archive = output / "paper2-cloud-bundle.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as handle:
        for name in sorted([*FILES, "MANIFEST.json"]):
            handle.write(root / name, name)
    with zipfile.ZipFile(archive) as handle:
        assert set(handle.namelist()) == set(FILES) | {"MANIFEST.json"}
        assert len(handle.namelist()) == len(FILES) + 1
        assert handle.testzip() is None
        for name in handle.namelist():
            assert handle.read(name) == (root / name).read_bytes()
    report = {"status": "PASS", "files": len(FILES) + 1, "archive": archive.name,
              "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
              "bytes": archive.stat().st_size,
              "verified": "ZIP paths, CRC, source/bundle/ZIP byte equality, explicit allowlist"}
    (output / "verification.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    print(json.dumps(build(parser.parse_args().output_dir), indent=2))
