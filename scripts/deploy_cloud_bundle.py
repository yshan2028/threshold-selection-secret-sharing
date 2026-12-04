"""Stage a verified source ZIP on explicitly approved SSH targets; offline by default."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

from cloud_transport import load_inventory, ssh_arguments

INSTALL = r"""
import hashlib,io,json,os,pathlib,shutil,sys,tempfile,zipfile
root=pathlib.Path(sys.argv[1]); expected=sys.argv[2]
raw=sys.stdin.buffer.read(2000001)
if len(raw)>2000000 or hashlib.sha256(raw).hexdigest()!=expected:
    raise ValueError("Invalid archive bytes/hash")
with zipfile.ZipFile(io.BytesIO(raw)) as archive:
    names=archive.namelist()
    manifest=json.loads(archive.read("MANIFEST.json"))
    files=manifest["files"]
    if manifest["schema"]!="paper2-cloud-bundle/1" or len(names)!=len(set(names)) or set(names)!=set(files)|{"MANIFEST.json"}:
        raise ValueError("Invalid archive manifest")
    if len(names)>64 or sum(info.file_size for info in archive.infolist())>2000000:
        raise ValueError("Archive limits exceeded")
    for info in archive.infolist():
        p=pathlib.PurePosixPath(info.filename)
        if p.is_absolute() or ".." in p.parts or info.is_dir() or (info.external_attr>>16)&0o170000==0o120000:
            raise ValueError("Unsafe archive path/type")
        if info.filename!="MANIFEST.json" and (p.parts[0] not in ("scripts","cloud") or len(p.parts)!=2):
            raise ValueError("Unexpected archive path")
        if info.filename in files and hashlib.sha256(archive.read(info.filename)).hexdigest()!=files[info.filename]:
            raise ValueError("Member hash mismatch")
    if root.exists() and (root.is_symlink() or any(root.iterdir())):
        raise ValueError("Refusing to overwrite an existing nonempty/symlink deployment")
    root.parent.mkdir(parents=True,exist_ok=True)
    stage=pathlib.Path(tempfile.mkdtemp(prefix="paper2-stage-",dir=root.parent))
    try:
        for name in names:
            target=stage/name; target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(archive.read(name)); target.chmod(0o644)
        if root.exists(): root.rmdir()
        os.replace(stage,root)
    finally:
        if stage.exists(): shutil.rmtree(stage)
print(json.dumps({"status":"PASS","files":len(names),"archive_sha256":expected}))
"""


def deploy(archive, inventory):
    raw = Path(archive).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    reports = []
    for node in inventory["nodes"]:
        command = shlex.join(["python3", "-c", INSTALL, node["root"], sha])
        result = subprocess.run(
            [*ssh_arguments(inventory, node, read_stdin=True), f"{node['user']}@{node['host']}", command],
            input=raw, capture_output=True, timeout=45)
        if result.returncode:
            raise RuntimeError(f"Node {node['id']} deployment failed: {result.stderr.decode(errors='replace')}")
        reports.append({"node": node["id"], **json.loads(result.stdout)})
    return reports


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    inventory = load_inventory(args.inventory, execute=args.execute)
    if not args.execute:
        print(json.dumps({"network_connections": 0, "nodes": len(inventory["nodes"]),
                          "action": "offline only; explicit authorization and --execute required"}))
    else:
        print(json.dumps(deploy(args.archive, inventory), indent=2))
