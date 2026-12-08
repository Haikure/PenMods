#!/usr/bin/env python3
"""Release packaging and publication regressions; no network or device writes."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

import release


class FakeGitHub:
    def __init__(self, latest=None, existing=None, downloads=None, fail_upload=False):
        self.latest = latest
        self.existing = existing
        self.downloads = downloads or {}
        self.fail_upload = fail_upload
        self.writes = []

    def release(self, endpoint):
        return self.latest if endpoint == "latest" else self.existing

    def download(self, tag, name, directory):
        (directory / name).write_bytes(self.downloads[tag, name])

    def run(self, *arguments):
        self.writes.append(arguments)
        if arguments[1] == "upload" and self.fail_upload:
            raise RuntimeError("upload interrupted")


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="penmods-release-tests-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.project = self.root / "project"
        self.project.mkdir()
        (self.project / "xmake.lua").write_text("set_version('2.7.8')\nset_configvar('UPDATE_BUILD', 4)\n")
        self.notes = self.project / "CHANGELOG.md"
        self.notes.write_text("# 更新日志\n\n## YDP03X-v2.7.8\n\n- 支持自动发布。\n", encoding="utf-8")
        self.context = release.release_context("YDP03X-v2.7.8", "dev", self.project)
        self.artifacts = self.root / "artifacts"
        self.artifacts.mkdir()
        for name in ("libPenMods.so", "libPenModsResources.so", "penmods-update"):
            header = bytearray(64)
            header[:6] = b"\x7fELF\x02\x01"
            header[16] = 3 if name.endswith(".so") else 2
            header[18] = 183
            (self.artifacts / name).write_bytes(header + name.encode() * 32)
        (self.artifacts / "unrelated.txt").write_text("must not be packaged")
        self.output = self.root / "output"
        self.repository = "example/PenMods"

    def package(self, output=None, previous=None, context=None):
        return release.package_release(context or self.context, self.repository, self.artifacts,
                                       output or self.output, previous)

    def previous_catalog(self):
        previous_context = dict(self.context, version="2.7.7", build=3, tag="YDP03X-v2.7.7")
        catalog = self.package(self.root / "previous", context=previous_context)
        for component in ("player", "mathjax"):
            entry = copy.deepcopy(catalog["components"][0]["versions"][0])
            entry.update(id=component, version=[1, 0, 0], build=9,
                         download=f"https://example.org/{component}/v1.zip")
            entry.pop("health_protocol")
            entry.pop("md5")
            entry["requires"] = {"core": {"min": "2.7.0"}}
            catalog["components"].append({"id": component, "name": component, "versions": [entry]})
        return catalog

    def test_tag_matches_version_and_optional_build(self):
        self.notes.write_text("## YDP03X-v2.7.8-b4\n\n- 修订。\n", encoding="utf-8")
        context = release.release_context("YDP03X-v2.7.8-b4", "dev", self.project)
        self.assertEqual(context["version"], "2.7.8")
        self.assertEqual(context["build"], 4)
        for tag in ("v2.7.8", "YDP02X-v2.7.8", "YDP03X-v02.7.8", "YDP03X-v2.7.7",
                    "YDP03X-v2.7.8-b3", "YDP03X-v2.7.8-b0", "YDP03X-v2.7.8-beta"):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                release.release_context(tag, "dev", self.project)

    def test_missing_or_stale_release_notes_fail_before_build(self):
        for notes in ("", "# 更新日志\n", "## YDP03X-v2.7.7\n\n旧说明", "## YDP03X-v2.7.7\n## YDP03X-v2.7.8\n"):
            self.notes.write_text(notes, encoding="utf-8")
            with self.subTest(notes=notes), self.assertRaisesRegex(ValueError, "CHANGELOG.md"):
                release.release_context("YDP03X-v2.7.8", "dev", self.project)
        self.notes.unlink()
        with self.assertRaises(FileNotFoundError):
            release.release_context("YDP03X-v2.7.8", "dev", self.project)

    def test_packages_and_catalog_reference_exact_release_assets(self):
        catalog = self.package()
        core = catalog["components"][0]["versions"][0]
        bootstrap = catalog["versions"][0]
        for entry in (core, bootstrap):
            self.assertEqual(entry["version"], [2, 7, 8])
            self.assertEqual(entry["build"], 4)
            self.assertTrue(entry["download"].startswith(
                "https://github.com/example/PenMods/releases/download/YDP03X-v2.7.8/"))
            payload = (self.output / entry["download"].rsplit("/", 1)[1]).read_bytes()
            self.assertEqual(entry["size"], len(payload))
            self.assertEqual(entry["sha256"], hashlib.sha256(payload).hexdigest())
            self.assertEqual(entry["md5"], hashlib.md5(payload).hexdigest())
        with zipfile.ZipFile(next(self.output.glob("*-core.zip"))) as archive:
            self.assertEqual(set(archive.namelist()), {"libPenMods.so", "libPenModsResources.so"})
        descriptor = json.loads(next(self.output.glob("*-core.json")).read_text())
        self.assertEqual(descriptor, dict(core, version="2.7.8"))
        with zipfile.ZipFile(next(self.output.glob("*-bootstrap.zip"))) as archive:
            self.assertEqual(archive.read("core-package.zip"), next(self.output.glob("*-core.zip")).read_bytes())
            self.assertEqual(json.loads(archive.read("core-descriptor.json")), descriptor)
            self.assertEqual(archive.read("penmods-update"), (self.artifacts / "penmods-update").read_bytes())
            self.assertIn(b"module_dir=$prefix/userdisk/PenMods", archive.read("_do_update.sh"))
            self.assertIn(b"--model YDP03X", archive.read("_do_update.sh"))
        self.assertEqual(json.loads((self.output / release.CATALOG).read_text()), catalog)
        checksums = (self.output / "SHA256SUMS").read_text().splitlines()
        self.assertEqual(len(checksums), 4)
        for line in checksums:
            digest, name = line.split("  ")
            self.assertEqual(digest, hashlib.sha256((self.output / name).read_bytes()).hexdigest())

    def test_new_core_preserves_independent_components_and_history(self):
        previous = self.previous_catalog()
        original = copy.deepcopy(previous)
        catalog = self.package(previous=previous)
        self.assertEqual(previous, original)
        self.assertEqual(catalog["versions"][1:], previous["versions"])
        self.assertEqual(catalog["components"][0]["versions"][1:], previous["components"][0]["versions"])
        self.assertEqual(catalog["components"][1:], previous["components"][1:])
        self.assertEqual(catalog["components"][0]["versions"][0]["build"], 4)

    def test_same_version_fix_requires_a_new_build(self):
        previous = self.previous_catalog()
        core = dict(previous["components"][0]["versions"][0], build=4)
        bootstrap = dict(previous["versions"][0], build=4)
        context = dict(self.context, version="2.7.7", tag="YDP03X-v2.7.7-b4")
        self.assertEqual(release.merge_catalog(previous, context, core, bootstrap)["versions"][0]["build"], 4)
        for build in (2, 3):
            with self.subTest(build=build), self.assertRaisesRegex(ValueError, "UPDATE_BUILD"):
                release.merge_catalog(previous, dict(context, build=build), core, bootstrap)

    def test_malformed_or_incompatible_previous_catalog_is_rejected(self):
        previous = self.previous_catalog()
        for field, value in (("model", "YDP02X"), ("channel", "stable"), ("status", 500)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                release.validate_catalog(dict(previous, **{field: value}), "dev")
        for field, value in (("build", 0), ("build", True), ("sha256", None), ("model", "YDP02X"),
                             ("channel", "stable"), ("download", "https://"), ("size", 0),
                             ("unpacked_size", -1), ("health_protocol", 0)):
            catalog = copy.deepcopy(previous)
            catalog["components"][0]["versions"][0][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                release.validate_catalog(catalog, "dev")

    def test_host_helper_is_rejected(self):
        (self.artifacts / "penmods-update").write_bytes(b"host executable" * 10)
        with self.assertRaisesRegex(ValueError, "aarch64"):
            self.package()

    def test_component_versions_control_first_publish_and_rebuilds(self):
        releases = {"player": {"version": "1.0.0", "build": 9}, "mathjax": {"version": "1.0.0", "build": 9}}
        self.assertEqual(release.component_plan(None, releases, "dev"), {"player": True, "mathjax": True})
        previous = self.previous_catalog()
        self.assertEqual(release.component_plan(previous, releases, "dev"), {"player": False, "mathjax": False})
        releases["player"]["build"] = 10
        self.assertEqual(release.component_plan(previous, releases, "dev"), {"player": True, "mathjax": False})
        releases["player"] = {"version": "1.0.1", "build": 9}
        with self.assertRaisesRegex(ValueError, "without increasing"):
            release.component_plan(previous, releases, "dev")
        releases["player"] = {"version": "1.0.0", "build": 8}
        with self.assertRaisesRegex(ValueError, "regress"):
            release.component_plan(previous, releases, "dev")

    def test_unchanged_components_need_no_artifacts_and_keep_their_urls(self):
        previous = self.previous_catalog()
        releases = {"player": {"version": "1.0.0", "build": 9}, "mathjax": {"version": "1.0.0", "build": 9}}
        catalog = release.package_release(self.context, self.repository, self.artifacts, self.output,
                                          previous, releases)
        self.assertEqual(catalog["components"][1:], previous["components"][1:])
        self.assertEqual(len(list(self.output.iterdir())), 5)

    def test_first_publish_packages_all_components_with_matching_hashes(self):
        player = self.artifacts / "qml/FFmpegPlayer"
        player.mkdir(parents=True)
        (player / "libffmpegplayerplugin.so").write_bytes((self.artifacts / "libPenMods.so").read_bytes())
        (player / "qmldir").write_text("module FFmpegPlayer\nplugin ffmpegplayerplugin\n")
        mathjax = self.root / "mathjax"
        mathjax.mkdir()
        (mathjax / "mathjax-server").write_bytes((self.artifacts / "penmods-update").read_bytes())
        releases = {"player": {"version": "1.0.6", "build": 1}, "mathjax": {"version": "1.0.0", "build": 1}}
        catalog = release.package_release(self.context, self.repository, self.artifacts, self.output,
                                          releases=releases, mathjax_artifacts=mathjax)
        self.assertEqual([entry["id"] for entry in catalog["components"]], ["core", "player", "mathjax"])
        self.assertEqual(len(list(self.output.iterdir())), 9)
        for component in catalog["components"][1:]:
            entry = component["versions"][0]
            archive = self.output / entry["download"].rsplit("/", 1)[1]
            self.assertEqual(entry["sha256"], hashlib.sha256(archive.read_bytes()).hexdigest())
            self.assertEqual(entry["build"], releases[component["id"]]["build"])
            with zipfile.ZipFile(archive) as packaged:
                expected = {"FFmpegPlayer/libffmpegplayerplugin.so", "FFmpegPlayer/qmldir"} if component["id"] == "player" else {"mathjax-server"}
                self.assertEqual(set(packaged.namelist()), expected)

    def test_missing_changed_component_cannot_publish_partial_release(self):
        github = FakeGitHub()
        with self.assertRaises(ValueError):
            release.publish(self.context, self.repository, self.artifacts, self.output, github, self.notes,
                            releases={"mathjax": {"version": "1.0.0", "build": 1}})
        self.assertFalse(github.writes)

    def test_packaging_is_reproducible_for_draft_resume(self):
        self.package()
        second = self.root / "second"
        self.package(second)
        self.assertEqual({p.name: p.read_bytes() for p in self.output.iterdir()},
                         {p.name: p.read_bytes() for p in second.iterdir()})

    def publish(self, github):
        release.publish(self.context, self.repository, self.artifacts, self.output, github, self.notes)

    def test_publish_uploads_every_asset_before_moving_latest(self):
        github = FakeGitHub()
        self.publish(github)
        self.assertEqual([args[1] for args in github.writes], ["create", "upload", "edit"])
        self.assertIn("--draft", github.writes[0])
        self.assertIn("--verify-tag", github.writes[0])
        self.assertNotIn("--generate-notes", github.writes[0])
        self.assertEqual(github.writes[0][-2:], ("--notes-file", str(self.notes)))
        uploaded = {Path(arg).name for arg in github.writes[1][5:]}
        self.assertEqual(uploaded, {p.name for p in self.output.iterdir()})
        self.assertIn("--draft=false", github.writes[2])
        self.assertIn("--latest", github.writes[2])
        self.assertIn(str(self.notes), github.writes[2])

    def test_publish_merges_catalog_from_latest_release(self):
        previous = self.previous_catalog()
        github = FakeGitHub(latest={"tag_name": "mathjax-v1", "assets": [{"name": release.CATALOG}]},
                            downloads={("mathjax-v1", release.CATALOG): json.dumps(previous).encode()})
        self.publish(github)
        catalog = json.loads((self.output / release.CATALOG).read_text())
        self.assertEqual(catalog["components"][1:], previous["components"][1:])

    def test_failed_upload_never_publishes(self):
        github = FakeGitHub(fail_upload=True)
        with self.assertRaisesRegex(RuntimeError, "upload interrupted"):
            self.publish(github)
        self.assertEqual([args[1] for args in github.writes], ["create", "upload"])

    def test_published_release_is_never_overwritten(self):
        github = FakeGitHub(existing={"draft": False})
        with self.assertRaisesRegex(ValueError, "already published"):
            self.publish(github)
        self.assertFalse(github.writes)

    def test_missing_previous_catalog_does_not_reset_history(self):
        github = FakeGitHub(latest={"tag_name": "other", "assets": []})
        with self.assertRaisesRegex(ValueError, "no YDP03X catalog"):
            self.publish(github)
        self.assertFalse(github.writes)

    def test_partial_draft_resumes_without_overwriting_uploaded_asset(self):
        preview = self.root / "preview"
        self.package(preview)
        asset = next(preview.glob("*-core.zip"))
        github = FakeGitHub(existing={"draft": True, "assets": [{"name": asset.name}]},
                            downloads={(self.context["tag"], asset.name): asset.read_bytes()})
        self.publish(github)
        self.assertEqual([args[1] for args in github.writes], ["upload", "edit"])
        self.assertNotIn(str(self.output / asset.name), github.writes[0])
        self.assertNotIn("--clobber", github.writes[0])
        self.assertIn(str(self.notes), github.writes[1])

    def test_changed_draft_asset_stays_unpublished(self):
        name = "PenMods-YDP03X-2.7.8-build4-core.zip"
        github = FakeGitHub(existing={"draft": True, "assets": [{"name": name}]},
                            downloads={(self.context["tag"], name): b"other build"})
        with self.assertRaisesRegex(ValueError, "draft asset differs"):
            self.publish(github)
        self.assertFalse(github.writes)


if __name__ == "__main__":
    unittest.main()
