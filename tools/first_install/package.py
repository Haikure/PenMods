#!/usr/bin/env python3
"""Manually package the published YDP03X build 5 with its first-install tools."""
import argparse
import hashlib
import json
from pathlib import Path
import stat
import subprocess
import sys
import tarfile
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from package_update import validate_elf

INPUT_HASHES = {
    "bootstrap": "8f5d290c6d081f0a87bcaaad61d2d2b2f3cd452fb18619f3e5d68a88f0d662f5",
    "patchelf_archive": "ae13e2effe077e829be759182396b931d8f85cfb9cfe9d49385516ea367ef7b2",
    "patchelf_source": "64de10e4c6b8b8379db7e87f58030f336ea747c0515f381132e810dbf84a86e7",
}


def package(args):
    for name, digest in INPUT_HASHES.items():
        if hashlib.sha256(getattr(args, name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"input checksum mismatch: {name}")
    with zipfile.ZipFile(args.bootstrap) as archive:
        files = {name: archive.read(name) for name in (
            "penmods-update", "install-launcher.sh", "core-package.zip", "core-descriptor.json")}
    descriptor = json.loads(files["core-descriptor.json"])
    assert descriptor["model"] == "YDP03X" and descriptor["version"] == "2.7.8" and descriptor["build"] == 5
    assert hashlib.sha256(files["core-package.zip"]).hexdigest() == descriptor["sha256"]
    with tarfile.open(args.patchelf_archive) as archive:
        files["patchelf"] = archive.extractfile("./bin/patchelf").read()
    with tarfile.open(args.patchelf_source) as archive:
        files["licenses/patchelf-COPYING"] = archive.extractfile("patchelf-0.18.0/COPYING").read()
    files["sources/patchelf-0.18.0.tar.gz"] = args.patchelf_source.read_bytes()
    files["sources/stock-baseline.c"] = Path(__file__).with_name("stock-baseline.c").read_bytes()
    files["licenses/PenMods-LICENSE"] = (ROOT / "LICENSE").read_bytes()
    for name in ("install.sh", "restore-stock.sh", "README.md"):
        files[name] = Path(__file__).with_name(name).read_bytes()
    with tempfile.TemporaryDirectory(prefix="penmods-stock-baseline-") as temp:
        baseline = Path(temp) / "stock-baseline.so"
        subprocess.run(["zig", "cc", "-target", "aarch64-linux-gnu.2.27", "-shared", "-fPIC",
                        "-O2", "-nostdlib", "-Wl,--build-id=none", "-o", str(baseline),
                        str(Path(__file__).with_name("stock-baseline.c"))], check=True)
        validate_elf(baseline, True)
        files["stock-baseline.so"] = baseline.read_bytes()
        for name in ("patchelf", "penmods-update"):
            path = Path(temp) / name
            path.write_bytes(files[name])
            validate_elf(path, False)
    files["INSTALL-SHA256SUMS"] = "".join(
        f"{hashlib.sha256(value).hexdigest()}  {name}\n" for name, value in sorted(files.items())).encode()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, value in sorted(files.items()):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.compress_type = zipfile.ZIP_DEFLATED
            executable = name.endswith(".sh") or name in ("patchelf", "penmods-update")
            info.external_attr = (stat.S_IFREG | (0o755 if executable else 0o644)) << 16
            archive.writestr(info, value)
    checksum = f"{hashlib.sha256(args.output.read_bytes()).hexdigest()}  {args.output.name}\n"
    args.output.with_suffix(".zip.sha256").write_text(checksum)
    print(checksum, end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bootstrap", type=Path, required=True)
    parser.add_argument("--patchelf-archive", type=Path, required=True)
    parser.add_argument("--patchelf-source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    package(parser.parse_args())
