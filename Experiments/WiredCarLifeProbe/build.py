#!/usr/bin/env python3
"""Build the standalone EA transport probe on macOS with Xcode; no signing."""
import argparse
import hashlib
import json
import platform
import plistlib
import re
import struct
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_PROTOCOL = "com.baidu.CarLifeVehicleProtocol"


def run(*args):
    subprocess.run([str(arg) for arg in args], check=True)


def build(output, simulator=False, protocols=None):
    sdk_name = "iphonesimulator" if simulator else "iphoneos"
    sdk = subprocess.check_output(["xcrun", "--sdk", sdk_name, "--show-sdk-path"], text=True).strip()
    arch = ("arm64" if platform.machine() == "arm64" else "x86_64") if simulator else "arm64"
    target = f"{arch}-apple-ios16.0" + ("-simulator" if simulator else "")
    app = output / sdk_name / "WiredCarLifeProbe.app"
    app.mkdir(parents=True, exist_ok=False)
    selected = list(dict.fromkeys(protocols if protocols is not None else [DEFAULT_PROTOCOL]))
    if any(not re.fullmatch(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)+", value) for value in selected):
        raise ValueError("Accessory protocols must be reverse-DNS names")
    info = {
        "CFBundleIdentifier": "local.lok.wiredcarlife.probe",
        "CFBundleExecutable": "WiredCarLifeProbe",
        "CFBundleName": "WiredCarLifeProbe",
        "CFBundleDisplayName": "����CarLife̽��",
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": "0.1.0",
        "CFBundleVersion": "1",
        "CFBundleSupportedPlatforms": ["iPhoneSimulator" if simulator else "iPhoneOS"],
        "MinimumOSVersion": "16.0",
        "LSRequiresIPhoneOS": True,
        "UIDeviceFamily": [1],
        "UILaunchScreen": {},
        "UIApplicationSceneManifest": {"UIApplicationSupportsMultipleScenes": False},
        "UISupportedInterfaceOrientations": ["UIInterfaceOrientationPortrait"],
        "UISupportedExternalAccessoryProtocols": selected,
    }
    (app / "Info.plist").write_bytes(plistlib.dumps(info))
    binary = app / "WiredCarLifeProbe"
    run("xcrun", "--sdk", sdk_name, "swiftc", "-swift-version", "5", "-parse-as-library",
        "-O", "-sdk", sdk, "-target", target, "-framework", "SwiftUI", "-framework", "UIKit",
        "-framework", "ExternalAccessory", ROOT / "WiredCarLifeProbe.swift", "-o", binary)
    # Verify the platform load command, not just the architecture: arm64 can also be a simulator.
    data = binary.read_bytes()
    magic, cpu, _, _, ncmds = struct.unpack_from("<5I", data)
    if magic != 0xFEEDFACF or cpu != (0x100000C if arch == "arm64" else 0x1000007):
        raise ValueError("Unexpected Mach-O architecture")
    offset = 32
    platforms = []
    for _ in range(ncmds):
        command, size = struct.unpack_from("<2I", data, offset)
        if size < 8 or offset + size > len(data):
            raise ValueError("Invalid Mach-O load command")
        if command == 0x32:
            platforms.append(struct.unpack_from("<I", data, offset + 8)[0])
        offset += size
    if platforms != ([7] if simulator else [2]):
        raise ValueError(f"Unexpected Mach-O platforms: {platforms}")
    run("xcrun", "--sdk", sdk_name, "swift-stdlib-tool", "--copy", "--scan-executable", binary,
        "--platform", sdk_name, "--destination", app / "Frameworks")
    report = dict(stage="EA transport probe only", target=target, platforms=platforms,
                  declared_protocols=selected, carlife_handshake_implemented=False,
                  carplay_video_implemented=False, real_vehicle_tested=False)
    if simulator:
        run("codesign", "--force", "--deep", "--sign", "-", app)
    else:
        ipa = output / "WiredCarLifeProbe-0.1.0-unsigned.ipa"
        with zipfile.ZipFile(ipa, "x", compression=zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(app.rglob("*")):
                if path.is_file():
                    archive.write(path, "Payload/WiredCarLifeProbe.app/" + path.relative_to(app).as_posix())
        report.update(ipa=ipa.name, sha256=hashlib.sha256(ipa.read_bytes()).hexdigest(), signed=False)
    (output / f"verification-{sdk_name}.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--simulator", action="store_true")
    parser.add_argument("--protocol", action="append", dest="protocols")
    options = parser.parse_args()
    build(options.output.resolve(), options.simulator, options.protocols)
