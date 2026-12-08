#!/usr/bin/env python3
"""Package YDP03X releases and publish a complete catalog as a Release asset."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
from types import SimpleNamespace
from urllib.parse import urlsplit

import package_update

MODEL = "YDP03X"
CATALOG = "updates-YDP03X.json"
ROOT = Path(__file__).resolve().parents[1]
COMPONENT_NAMES = {"player": "视频播放器", "mathjax": "数学公式渲染"}


def check_release_notes(tag, path):
    notes = path.read_text(encoding="utf-8")
    heading = re.search(r"^##\s+(.+?)\s*$", notes, re.M)
    if not notes.strip() or not heading or heading[1] != tag:
        raise ValueError(f"CHANGELOG.md must begin its release entries with '## {tag}'")


def release_context(tag, channel, project=ROOT):
    match = re.fullmatch(r"YDP03X-v(\d{1,3}\.\d{1,3}\.\d{1,3})(?:-b([1-9]\d*))?", tag)
    if not match or package_update.version(match[1]) != match[1]:
        raise ValueError("tag must be YDP03X-vX.Y.Z or YDP03X-vX.Y.Z-bBUILD")
    source = (project / "xmake.lua").read_text()
    versions = re.findall(r"^set_version\(['\"]([^'\"]+)['\"]\)", source, re.M)
    builds = re.findall(r"^set_configvar\(['\"]UPDATE_BUILD['\"],\s*(\d+)\)", source, re.M)
    if len(versions) != 1 or versions[0] != match[1] or len(builds) != 1:
        raise ValueError("tag version must match xmake.lua, with exactly one UPDATE_BUILD")
    build = package_update.build_number(builds[0])
    if match[2] and int(match[2]) != build:
        raise ValueError("tag build suffix must match UPDATE_BUILD")
    if channel not in ("dev", "canary", "beta", "stable"):
        raise ValueError("invalid release channel")
    check_release_notes(tag, project / "CHANGELOG.md")
    return dict(tag=tag, version=match[1], build=build, model=MODEL, channel=channel)


def validate_catalog(catalog, channel):
    if (not isinstance(catalog, dict) or catalog.get("status") != 200
            or catalog.get("model") != MODEL or catalog.get("channel") != channel
            or not isinstance(catalog.get("versions"), list)
            or not isinstance(catalog.get("components"), list)):
        raise ValueError("previous catalog must match YDP03X and the release channel")
    seen = set()
    for component in catalog["components"]:
        if (not isinstance(component, dict) or component.get("id") not in ("core", "player", "mathjax")
                or component["id"] in seen or not isinstance(component.get("versions"), list)):
            raise ValueError("invalid or duplicate catalog component")
        seen.add(component["id"])
        for entry in component["versions"]:
            if (not isinstance(entry, dict) or entry.get("model") != MODEL
                    or entry.get("arch") != "aarch64" or entry.get("channel") != channel):
                raise ValueError("component model, architecture or channel mismatch")
    entries = catalog["versions"] + [v for c in catalog["components"] for v in c["versions"]]
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("invalid catalog release")
        version = entry.get("version")
        if (not isinstance(version, list) or len(version) != 3
                or any(type(n) is not int or not 0 <= n <= 999 for n in version)):
            raise ValueError("invalid catalog version")
        build = entry.get("build", 0)
        if type(build) is not int or not 0 <= build <= 2147483647 or ("build" in entry and build == 0):
            raise ValueError("invalid catalog build")
        if type(entry.get("size")) is not int or not 0 < entry["size"] <= package_update.MAX_ARCHIVE:
            raise ValueError("invalid catalog package size")
        download = entry.get("download")
        if not isinstance(download, str) or len(download) > 2048:
            raise ValueError("invalid catalog download URL")
        url = urlsplit(download)
        if url.scheme != "https" or not url.hostname or url.username or url.password or url.fragment:
            raise ValueError("catalog downloads must use HTTPS without credentials or fragment")
    for entry in catalog["versions"]:
        if (not isinstance(entry.get("md5"), str) or not re.fullmatch(r"[0-9a-fA-F]{32}", entry["md5"])
                or not isinstance(entry.get("note"), str)):
            raise ValueError("legacy versions need MD5 and release notes")
    for component in catalog["components"]:
        for entry in component["versions"]:
            if not isinstance(entry.get("sha256"), str) or not re.fullmatch(r"[0-9a-fA-F]{64}", entry["sha256"]):
                raise ValueError("component releases need SHA-256")
            unpacked = entry.get("unpacked_size")
            if type(unpacked) is not int or not 0 < unpacked <= package_update.MAX_UNPACKED:
                raise ValueError("invalid component unpacked size")
            if component["id"] == "core" and entry.get("health_protocol") != 1:
                raise ValueError("core releases require health_protocol 1")


def component_releases(project=ROOT):
    player = json.loads((project / "external/ffmpeg-player/release.json").read_text())
    mathjax = json.loads((project / "mathjax-server/package.json").read_text())
    releases = {"player": player,
                "mathjax": {"version": mathjax["version"], "build": mathjax["penmods"]["updateBuild"]}}
    for component, entry in releases.items():
        if (not isinstance(entry.get("version"), str)
                or package_update.version(entry["version"]) != entry["version"]
                or type(entry.get("build")) is not int):
            raise ValueError(f"invalid {component} version/build")
        package_update.build_number(str(entry["build"]))
    return releases


def component_plan(previous, releases, channel):
    if previous is not None:
        validate_catalog(previous, channel)
    plan = {}
    for component, wanted in releases.items():
        history = next((entry["versions"] for entry in (previous or {}).get("components", [])
                        if entry["id"] == component), [])
        version = [int(part) for part in wanted["version"].split(".")]
        changed = True
        for published in history:
            old_build = published.get("build", 0)
            if wanted["build"] < old_build or (not old_build and version < published["version"]):
                raise ValueError(f"{component} version/build would regress a published component")
            if wanted["build"] == old_build:
                if version != published["version"]:
                    raise ValueError(f"{component} version changed without increasing its build")
                changed = False
        plan[component] = changed
    return plan


def latest_catalog(github):
    latest = github.release("latest")
    if not latest:
        return None
    if not any(asset["name"] == CATALOG for asset in latest["assets"]):
        raise ValueError("latest Release has no YDP03X catalog; refusing to discard component history")
    with tempfile.TemporaryDirectory(prefix="penmods-release-catalog-") as directory:
        github.download(latest["tag_name"], CATALOG, Path(directory))
        path = Path(directory) / CATALOG
        if path.stat().st_size > 1024 * 1024:
            raise ValueError("previous catalog exceeds 1 MiB")
        return json.loads(path.read_text())


def merge_catalog(previous, context, core, bootstrap):
    catalog = copy.deepcopy(previous) if previous is not None else {
        "status": 200, "model": MODEL, "channel": context["channel"], "versions": [], "components": []}
    validate_catalog(catalog, context["channel"])
    old_core = next((c for c in catalog["components"] if c["id"] == "core"), None)
    existing = catalog["versions"] + (old_core["versions"] if old_core else [])
    for entry in existing:
        if entry.get("build", 0) >= context["build"]:
            raise ValueError("UPDATE_BUILD must exceed every previously published core build")
        if not entry.get("build") and tuple(entry["version"]) > tuple(core["version"]):
            raise ValueError("cannot replace a newer legacy release")
    catalog["versions"].insert(0, bootstrap)
    if old_core:
        old_core["versions"].insert(0, core)
    else:
        catalog["components"].insert(0, {"id": "core", "name": "PenMods", "versions": [core]})
    validate_catalog(catalog, context["channel"])
    return catalog


def package_release(context, repository, artifacts, output, previous=None, releases=None, mathjax_artifacts=None):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("repository must be OWNER/REPO")
    if output.exists() and any(output.iterdir()):
        raise ValueError("release output directory must be empty")
    output.mkdir(parents=True, exist_ok=True)
    prefix = f"PenMods-{MODEL}-{context['version']}-build{context['build']}"
    base = f"https://github.com/{repository}/releases/download/{context['tag']}/"
    helper = artifacts / "penmods-update"
    package_update.validate_elf(helper, False)
    args = SimpleNamespace(
        component="core", version=context["version"], build=context["build"], source=artifacts,
        output=output / (prefix + "-core.zip"), descriptor=output / (prefix + "-core.json"),
        download=base + prefix + "-core.zip", model=MODEL, channel=context["channel"], requires=None,
        note=f"PenMods {context['version']}（构建 {context['build']}）。详情：https://github.com/{repository}/releases/tag/{context['tag']}",
        bootstrap_helper=helper, bootstrap_installer=ROOT / "tools/update/install-launcher.sh",
        bootstrap_output=output / (prefix + "-bootstrap.zip"),
        bootstrap_download=base + prefix + "-bootstrap.zip", bootstrap_descriptor=None)
    core = package_update.create_package(args)
    bootstrap = package_update.create_bootstrap(args, core)
    catalog = merge_catalog(previous, context, core, bootstrap)
    releases = releases or {}
    plan = component_plan(previous, releases, context["channel"])
    for component, changed in plan.items():
        if not changed:
            continue
        entry = releases[component]
        component_prefix = f"PenMods-{MODEL}-{component}-{entry['version']}-build{entry['build']}"
        source = artifacts / "qml" if component == "player" else mathjax_artifacts
        if source is None:
            raise ValueError(f"missing build artifacts for changed component {component}")
        component_args = SimpleNamespace(
            component=component, version=entry["version"], build=entry["build"], source=source,
            output=output / (component_prefix + ".zip"), descriptor=output / (component_prefix + ".json"),
            download=base + component_prefix + ".zip", model=MODEL, channel=context["channel"], requires=None,
            note=f"{COMPONENT_NAMES[component]} {entry['version']}（构建 {entry['build']}）")
        metadata = package_update.create_package(component_args)
        existing_component = next((item for item in catalog["components"] if item["id"] == component), None)
        if existing_component is None:
            existing_component = {"id": component, "name": COMPONENT_NAMES[component], "versions": []}
            catalog["components"].append(existing_component)
        existing_component["versions"].insert(0, metadata)
    validate_catalog(catalog, context["channel"])
    payload = (json.dumps(catalog, ensure_ascii=False, indent=2) + "\n").encode()
    if len(payload) > 1024 * 1024:
        raise ValueError("catalog exceeds the device 1 MiB limit")
    (output / CATALOG).write_bytes(payload)
    checksums = [f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n"
                 for path in sorted(output.iterdir()) if path.is_file()]
    (output / "SHA256SUMS").write_text("".join(checksums))
    return catalog


class GitHub:
    def __init__(self, repository):
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
            raise ValueError("repository must be OWNER/REPO")
        self.repository = repository

    def run(self, *arguments):
        return subprocess.run(["gh", *arguments], check=True, capture_output=True, text=True).stdout

    def release(self, endpoint):
        result = subprocess.run(["gh", "api", f"repos/{self.repository}/releases/{endpoint}"],
                                capture_output=True, text=True)
        if result.returncode:
            if "(HTTP 404)" in result.stderr:
                return None
            raise RuntimeError(result.stderr.strip())
        return json.loads(result.stdout)

    def download(self, tag, name, directory):
        self.run("release", "download", tag, "--repo", self.repository,
                 "--pattern", name, "--dir", str(directory))


def publish(context, repository, artifacts, output, github=None, notes_file=ROOT / "CHANGELOG.md",
            releases=None, mathjax_artifacts=None):
    check_release_notes(context["tag"], notes_file)
    github = github or GitHub(repository)
    existing = github.release("tags/" + context["tag"])
    if existing and not existing["draft"]:
        raise ValueError("release is already published; use a new tag and build instead of overwriting assets")
    previous = latest_catalog(github)
    package_release(context, repository, artifacts, output, previous, releases, mathjax_artifacts)
    files = sorted(output.iterdir())
    if not existing:
        github.run("release", "create", context["tag"], "--repo", repository, "--verify-tag", "--draft",
                   "--title", f"PenMods {MODEL} {context['version']} (build {context['build']})",
                   "--notes-file", str(notes_file))
    else:
        # Resume an interrupted draft without replacing any uploaded bytes.
        expected = {path.name: path for path in files}
        for asset in existing["assets"]:
            if asset["name"] not in expected:
                raise ValueError("draft contains an unexpected asset")
            with tempfile.TemporaryDirectory(prefix="penmods-release-asset-") as directory:
                github.download(context["tag"], asset["name"], Path(directory))
                if (Path(directory) / asset["name"]).read_bytes() != expected[asset["name"]].read_bytes():
                    raise ValueError("draft asset differs; use a new tag/build or remove the unpublished draft")
            files.remove(expected[asset["name"]])
    if files:
        github.run("release", "upload", context["tag"], "--repo", repository, *map(str, files))
    # Every asset, including the complete catalog, exists before latest moves.
    github.run("release", "edit", context["tag"], "--repo", repository,
               "--notes-file", str(notes_file), "--draft=false", "--latest")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name in ("context", "plan", "package", "publish"):
        command = subparsers.add_parser(name)
        command.add_argument("--tag", required=True)
        command.add_argument("--channel", required=True, choices=("dev", "canary", "beta", "stable"))
        if name in ("context", "plan"):
            command.add_argument("--github-output", type=Path)
            if name == "plan":
                command.add_argument("--repository", required=True)
        else:
            command.add_argument("--repository", required=True)
            command.add_argument("--artifacts", required=True, type=Path)
            command.add_argument("--output", required=True, type=Path)
            command.add_argument("--mathjax-artifacts", type=Path)
            if name == "package":
                command.add_argument("--previous", type=Path)
            else:
                command.add_argument("--notes-file", type=Path, default=ROOT / "CHANGELOG.md")
    args = parser.parse_args()
    try:
        context = release_context(args.tag, args.channel)
        if args.command in ("context", "plan"):
            if args.command == "plan":
                plan = component_plan(latest_catalog(GitHub(args.repository)), component_releases(), args.channel)
                context.update({"build_" + component: str(changed).lower() for component, changed in plan.items()})
            if args.github_output:
                with args.github_output.open("a") as stream:
                    for key, value in context.items():
                        stream.write(f"{key}={value}\n")
            print(json.dumps(context))
        elif args.command == "package":
            previous = json.loads(args.previous.read_text()) if args.previous else None
            package_release(context, args.repository, args.artifacts, args.output, previous,
                            component_releases(), args.mathjax_artifacts)
        else:
            publish(context, args.repository, args.artifacts, args.output, notes_file=args.notes_file,
                    releases=component_releases(), mathjax_artifacts=args.mathjax_artifacts)
    except (ValueError, OSError, RuntimeError, argparse.ArgumentTypeError, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
