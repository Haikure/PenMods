#!/usr/bin/env python3
"""YDP03X migration/recovery integration tests; build the helper with PENMODS_MODEL=YDP03X."""
import shutil
import tempfile
import unittest
from pathlib import Path

import test_update as common


class Ydp03xTests(unittest.TestCase):
    call = common.UpdateTests.call
    status = common.UpdateTests.status
    app = common.UpdateTests.app

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="penmods-update03-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.prefix = self.base / "device"
        self.mod = self.prefix / "userdisk/PenMods"
        self.root = self.mod / "update-system"
        self.backups = self.prefix / "userdata/PenMods/ydp03x-backup"
        self.mod.mkdir(parents=True)
        (self.mod / "libPenMods.so").write_bytes(common.elf(b"baseline-main"))
        (self.mod / "libPenModsResources.so").write_bytes(common.elf(b"baseline-qml"))
        self.call("init")
        self.baseline = self.status()["active"]

    def package(self, component="core", entries=None, descriptor=None):
        return common.UpdateTests.package(self, component, entries, {"model": "YDP03X", **(descriptor or {})})

    def test_independent_backup_and_unavailable_store(self):
        backup = self.backups / "libPenMods.so.pre-update-system"
        self.assertFalse(backup.is_symlink())
        self.assertEqual(backup.read_bytes(), common.elf(b"baseline-main"))
        shutil.rmtree(self.root)
        self.root.write_text("unavailable")
        self.call("run", "--", "/bin/true")
        self.assertEqual((self.mod / "libPenMods.so").resolve(), backup)
        self.assertEqual((self.mod / "libPenModsResources.so").read_bytes(), common.elf(b"baseline-qml"))

    def test_rejects_second_generation_and_ocr_packages(self):
        self.call("stage", *self.package(descriptor={"model": "YDP02X"}), ok=False)
        self.call("stage", *self.package("ppocr", [("libyocr.so", common.elf())]), ok=False)
        self.assertIsNone(self.status()["pending"])

    def test_existing_ocr_is_untouched(self):
        shadow = self.prefix / "userdisk/Qtlib/libyocr.so"
        shadow.parent.mkdir(parents=True)
        shadow.write_bytes(common.elf(b"vendor-ocr"))
        self.call("init")
        self.assertFalse(shadow.is_symlink())
        self.assertEqual(shadow.read_bytes(), common.elf(b"vendor-ocr"))
        self.assertNotIn("ppocr", self.status()["components"])


# Exercise the same transactions and heartbeat failures as the second generation,
# with third-generation paths and descriptors. Keep fixtures shared, not copied.
for name in (
    "test_stage_merge_cancel_and_reuse",
    "test_build_revisions_confirm_cancel_rollback_and_manual_downgrade",
    "test_stage_rejects_invalid_json_build_without_changing_pending",
    "test_reject_unsafe_zip_and_local_header_mismatch",
    "test_trial_confirms_child_heartbeat_and_preserves_io_environment",
    "test_failed_hung_stale_wrong_pid_trial_rolls_back_in_parent",
    "test_stage_fault_does_not_change_active",
    "test_interrupted_trial_recovers_without_retry",
    "test_corrupt_candidate_and_confirmed_content_recovery",
    "test_low_battery_defers_without_consuming_pending",
    "test_disabled_probe_error_still_uses_emergency_backup",
    "test_disabled_direct_exec_and_signal_forwarding",
):
    setattr(Ydp03xTests, name, getattr(common.UpdateTests, name))


if __name__ == "__main__":
    unittest.main(verbosity=2)
