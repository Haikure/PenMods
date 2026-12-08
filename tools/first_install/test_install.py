#!/usr/bin/env python3
"""Exercise the shipped ARM64 tools through binfmt/QEMU in disposable roots.

Usage: QEMU_LD_PREFIX=/path/to/arm64/sysroot python3 test_install.py INSTALL.zip STOCK_APP
No vendor application is executed, and no real device path is written.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

PACKAGE, STOCK = map(lambda p: Path(p).resolve(), sys.argv[1:3])
sys.argv[1:] = []
LAUNCHER = '#!/bin/sh\n# vendor setup\nstdbuf -o0 ./YoudaoDictPen -platform wayland > $LOG_FILE 2>&1\n'


class InstallTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="penmods-first-install-")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.prefix = self.base / "device"
        self.app = self.prefix / "oem/YoudaoDictPen/output/YoudaoDictPen"
        self.app.parent.mkdir(parents=True)
        shutil.copy2(STOCK, self.app)
        self.launcher = self.prefix / "usr/bin/runDictPen"
        self.launcher.parent.mkdir(parents=True)
        self.launcher.write_text(LAUNCHER)
        self.launcher.chmod(0o755)
        self.mod = self.prefix / "userdisk/PenMods"
        (self.mod / "plugins").mkdir(parents=True)
        (self.mod / "plugins/keep.txt").write_text("personal plugin")
        self.root = self.mod / "update-system"
        self.package = self.base / "package"
        with zipfile.ZipFile(PACKAGE) as archive:
            archive.extractall(self.package)

    def run_script(self, name="install.sh", extra=(), ok=True, env=None):
        result = subprocess.run(["sh", str(self.package / name), "--rootfs-prefix", str(self.prefix), *extra],
                                text=True, capture_output=True, timeout=90, env=env)
        if ok:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
        return result

    def helper(self, *args):
        result = subprocess.run([str(self.mod / "penmods-update"), "--root", str(self.root),
                                 "--prefix", str(self.prefix), *args], text=True, capture_output=True, timeout=40)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def assert_stock(self):
        self.assertEqual(self.app.read_bytes(), STOCK.read_bytes())
        self.assertEqual(self.launcher.read_text(), LAUNCHER)
        self.assertEqual((self.mod / "plugins/keep.txt").read_text(), "personal plugin")
        self.assertFalse(list((self.prefix / "userdisk").glob(".penmods-install.*")))

    def test_preflight_is_read_only(self):
        self.run_script(extra=("--check",))
        self.assert_stock()
        self.assertFalse(self.root.exists())
        self.assertFalse((self.mod / "first-install-backup").exists())

    def test_install_rollback_to_stock_baseline_and_restore(self):
        self.run_script()
        self.assertEqual(Path(str(self.app) + ".original_bak").read_bytes(), STOCK.read_bytes())
        needed = subprocess.check_output([str(self.package / "patchelf"), "--print-needed", str(self.app)], text=True)
        self.assertIn("/userdisk/PenMods/libPenMods.so\n", needed)
        status = json.loads(self.helper("status").stdout)
        self.assertTrue(status["launcher_ready"])
        self.assertEqual(status["pending_components"]["core"]["build"], 5)
        self.assertEqual(status["components"]["core"]["version"], "0.0.0")
        self.run_script(ok=False)  # A second install must not overwrite managed files.
        result = self.helper("run", "--", "/bin/true")  # No heartbeat: first trial must roll back.
        self.assertIn("starting confirmed generation", result.stderr)
        status = json.loads(self.helper("status").stdout)
        self.assertIsNone(status["pending"])
        self.assertIsNone(status["trial"])
        self.assertEqual(status["components"]["core"]["version"], "0.0.0")
        self.assertEqual((self.mod / "libPenMods.so").read_bytes(), (self.package / "stock-baseline.so").read_bytes())
        self.assertFalse((self.mod / "libPenModsResources.so").exists())
        self.run_script("restore-stock.sh")
        self.assert_stock()
        self.assertTrue((self.root / "disabled").exists())

    def test_successful_first_boot_confirms_published_pair(self):
        self.run_script()
        probe = self.base / "heartbeat.py"
        probe.write_text('''import json, os, pathlib, time
root = pathlib.Path(os.environ["PENMODS_UPDATE_ROOT"])
token = os.environ["PENMODS_UPDATE_TOKEN"]
generation = os.environ["PENMODS_UPDATE_GENERATION"]
for seq in range(1, 100):
    value = dict(generation=generation, token=token, pid=os.getpid(), sequence=seq)
    temporary = root / "health/probe.tmp"
    temporary.write_text(json.dumps(value))
    temporary.replace(root / "health" / (token + ".json"))
    state = json.loads((root / "state.json").read_text())
    if state["confirmed"] == generation and state["trial"] is None:
        break
    time.sleep(0.3)
else:
    raise SystemExit("health confirmation timed out")
''')
        self.helper("run", "--", sys.executable, str(probe))
        status = json.loads(self.helper("status").stdout)
        self.assertEqual(status["components"]["core"]["build"], 5)
        self.assertEqual(status["components"]["core"]["version"], "2.7.8")
        self.assertIsNone(status["pending"])
        self.assertIsNone(status["trial"])
        self.assertEqual(status["last_error"], "")
        with zipfile.ZipFile(self.package / "core-package.zip") as core:
            for name in ("libPenMods.so", "libPenModsResources.so"):
                self.assertEqual((self.mod / name).read_bytes(), core.read(name))

    def test_wrong_firmware_rejected_without_changes(self):
        self.app.write_bytes(b"unsupported firmware")
        self.run_script(ok=False)
        self.assertEqual(self.app.read_bytes(), b"unsupported firmware")
        self.assertFalse(self.root.exists())

    def test_existing_mod_and_custom_launcher_rejected(self):
        (self.mod / "libPenMods.so").write_bytes(b"keep")
        self.run_script(ok=False)
        self.assertEqual((self.mod / "libPenMods.so").read_bytes(), b"keep")
        self.assert_stock()
        (self.mod / "libPenMods.so").unlink()
        self.launcher.write_text(LAUNCHER + "export LD_PRELOAD=another.so\n")
        self.run_script(ok=False)
        self.assertFalse(self.root.exists())

    def test_corrupt_package_rejected(self):
        (self.package / "core-package.zip").write_bytes(b"broken")
        self.run_script(ok=False)
        self.assert_stock()
        self.assertFalse(self.root.exists())

    def test_native_stage_failure_leaves_original_entry(self):
        (self.package / "core-package.zip").write_bytes(b"broken")
        checksums = self.package / "INSTALL-SHA256SUMS"
        lines = checksums.read_text().splitlines()
        checksums.write_text("\n".join(
            hashlib.sha256(b"broken").hexdigest() + "  core-package.zip"
            if line.endswith("  core-package.zip") else line for line in lines) + "\n")
        self.run_script(ok=False)
        self.assert_stock()
        self.assertFalse(self.root.exists())
        self.assertFalse((self.mod / "first-install-backup").exists())

    def test_publication_failure_restores_original_entry(self):
        shim = self.base / "shim"
        shim.mkdir()
        mv = shim / "mv"
        mv.write_text('#!/bin/sh\ncase "$1" in */YoudaoDictPen.penmods-install) '
                      '[ "$2" != "' + str(self.app) + '" ] || exit 73 ;; esac\nexec /bin/mv "$@"\n')
        mv.chmod(0o755)
        self.run_script(ok=False, env={**os.environ, "PATH": str(shim) + ":" + os.environ["PATH"]})
        self.assert_stock()
        self.assertTrue((self.root / "disabled").exists())

    def test_restore_refuses_changed_backup_or_host(self):
        self.run_script()
        original = self.app.read_bytes()
        self.app.write_bytes(original + b"third party change")
        self.run_script("restore-stock.sh", ok=False)
        self.assertEqual(self.app.read_bytes(), original + b"third party change")
        self.app.write_bytes(original)
        backup = self.mod / "first-install-backup/YoudaoDictPen"
        backup.write_bytes(b"corrupt")
        self.run_script("restore-stock.sh", ok=False)
        self.assertEqual(self.app.read_bytes(), original)


if __name__ == "__main__":
    unittest.main(verbosity=2)
