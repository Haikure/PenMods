#!/usr/bin/env python3
"""Run the stock YDP03X app with candidate libraries in a private filesystem.

Uses ../pen's firmware and qemu-user; it does not emulate the pen's peripherals.
The host and firmware are mounted read-only; only disposable userdata/userdisk,
/tmp and /run are writable. VNC stays inside the private network namespace;
the page probe saves screenshots without exposing a server to the host network.
Logs and screenshots can be kept with --work.
"""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pen", type=Path, default=root.parent / "pen")
    parser.add_argument("--libraries", type=Path, default=root / "build/ydp03x-qemu/linux/arm64-v8a/release")
    parser.add_argument("--work", type=Path)
    parser.add_argument("--player", type=Path, help="optional compiled FFmpegPlayer module directory")
    parser.add_argument("--seconds", type=int, default=45)
    parser.add_argument("--platform", choices=("vnc", "offscreen"), default="vnc")
    args = parser.parse_args()
    pen = args.pen.resolve()
    work = (args.work or Path(tempfile.mkdtemp(prefix="penmods-qemu03-"))).resolve()
    work.mkdir(parents=True, exist_ok=True)
    data, disk = work / "userdata", work / "userdisk"
    data.mkdir(exist_ok=True)
    (disk / "PenMods").mkdir(parents=True, exist_ok=True)
    if not (disk / "database").exists():
        shutil.copytree(pen / "qemu_rootfs/userdisk/database", disk / "database")
    for name in ("libPenMods.so", "libPenModsResources.so"):
        shutil.copy2(args.libraries / name, disk / "PenMods" / name)
    if args.player:
        shutil.copytree(args.player, disk / "PenMods/qml/FFmpegPlayer", dirs_exist_ok=True)
    sysroot = pen / "qemu_rootfs"
    output = pen / "output"
    command = ["bwrap", "--unshare-all", "--die-with-parent", "--ro-bind", "/", "/",
               "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--tmpfs", "/run",
               "--bind", str(data), str(Path("/userdata").resolve()),
               "--bind", str(disk), str(Path("/userdisk").resolve()),
               "--chdir", str(output), "qemu-aarch64", "-L", str(sysroot)]
    variables = {
        "LD_PRELOAD": "/userdisk/PenMods/libPenMods.so",
        "LD_LIBRARY_PATH": str(output / "libs") + ":/userdisk/PenMods",
        "QT_PLUGIN_PATH": str(sysroot / "usr/lib/qt/plugins"),
        "QML2_IMPORT_PATH": f"{sysroot}/usr/qml:{output}/aarch64_libs:{output}",
        "APP_ROOT_PATH": str(output),
        "QT_QPA_PLATFORM": args.platform,
        "QT_QUICK_BACKEND": "software",
        "QSG_RENDER_LOOP": "basic",
        "PENMODS_NO_CA_MOUNT": "1",
        "PENMODS_NO_FONT_CACHE": "1",
        "PENMODS_QEMU_CHECK_PAGES": "1",
        "PENMODS_QEMU_SCREENSHOTS": "/userdisk/screenshots" if args.platform == "vnc" else "",
    }
    for key, value in variables.items():
        command.extend(["-E", key + "=" + value])
    command.extend([str(output / "YoudaoDictPen"), "-platform", args.platform])
    log = work / "startup.log"
    with log.open("w") as stream:
        process = subprocess.Popen(command, stdout=stream, stderr=subprocess.STDOUT)
        try:
            result = process.wait(timeout=args.seconds)
        except subprocess.TimeoutExpired:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            result = 124
    print(f"exit={result} log={log}")
    messages = log.read_text(errors="replace")
    completed = re.search(r"QEMU_PAGES_COMPLETE failures=(\d+)", messages)
    probe_messages = messages.partition("QEMU_PAGES_BEGIN")[2]
    binding_errors = re.findall(r"[^\n]*(?:ReferenceError|TypeError|Cannot assign to|Unable to assign)[^\n]*", probe_messages)
    if result != 124 or not completed or completed[1] != "0" or binding_errors:
        for error in binding_errors:
            print(error)
        print("FAIL: expected a surviving app and a complete page probe with zero failures")
        return 1
    print("PASS: stock YDP03X app survived; migrated pages instantiated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
