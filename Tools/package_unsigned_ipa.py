#!/usr/bin/env python3
"""Package a built iPhoneOS .app as unsigned IPA. This does not build or sign it."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import plistlib
import stat
import sys
import zipfile
from pathlib import Path

IDENTITY_NAMES = ("certificate.p7b", "leaf.cer", "private.x963")


def package_app(app: Path, output: Path) -> dict:
    app = app.resolve(strict=True)
    if app.suffix != ".app" or not app.is_dir():
        raise ValueError("Input must be a built .app directory")
    with (app / "Info.plist").open("rb") as source:
        info = plistlib.load(source)
    if info.get("CFBundleSupportedPlatforms") != ["iPhoneOS"]:
        raise ValueError("Only iPhoneOS device builds can be packaged; simulator/Catalyst builds are not IPA inputs")
    executable = info.get("CFBundleExecutable", "")
    if (not isinstance(executable, str) or not executable or executable in (".", "..")
            or "/" in executable or "\\" in executable):
        raise ValueError("CFBundleExecutable must name a file inside the app")
    binary = app / executable
    if not binary.is_file():
        raise ValueError("Built app executable is missing")
    paths = sorted(app.rglob("*"))
    # Do not follow bundle links outside the selected app or archive the output itself.
    output_resolved = output.resolve()
    if output_resolved == app or app in output_resolved.parents:
        raise ValueError("IPA output must be outside the app bundle")
    for path in paths:
        if path.is_symlink():
            resolved = path.resolve(strict=True)
            if resolved != app and app not in resolved.parents:
                raise ValueError("Bundle symlink escapes app directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in paths:
            name = "Payload/" + app.name + "/" + path.relative_to(app).as_posix()
            if path.is_symlink():
                entry = zipfile.ZipInfo(name)
                entry.create_system = 3
                entry.external_attr = (stat.S_IFLNK | 0o777) << 16
                archive.writestr(entry, os.readlink(path).encode("utf-8"))
            elif path.is_file():
                entry = zipfile.ZipInfo.from_file(path, name)
                entry.create_system = 3
                mode = stat.S_IMODE(path.stat().st_mode)
                if path == binary:
                    mode |= 0o111
                entry.external_attr = (stat.S_IFREG | mode) << 16
                archive.writestr(entry, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
    present = all((app / name).is_file() for name in IDENTITY_NAMES)
    return dict(ipa=str(output.resolve()), bundle_id=info.get("CFBundleIdentifier"),
                minimum_ios=info.get("MinimumOSVersion"), signed=False,
                identity_status="present-unverified" if present else "missing",
                carplay_readiness_verified=False,
                sha256=hashlib.sha256(output.read_bytes()).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    try:
        report = package_app(args.app, args.output)
        text = json.dumps(report, ensure_ascii=False, indent=2)
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            with args.report.open("x", encoding="utf-8") as target:
                target.write(text + "\n")
        print(text)
        if report["identity_status"] == "missing":
            print("WARNING: build-only IPA; valid accessory identity is still required to start CarPlay.")
        return 0
    except (OSError, ValueError, plistlib.InvalidFileException) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
