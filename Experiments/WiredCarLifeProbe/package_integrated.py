#!/usr/bin/env python3
"""Verify the real iPhoneOS build; authentication resources are restored locally only."""
import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "Tools"))
from package_unsigned_ipa import package_app
from complete_ipa import inspect_ipa


def package(app, output, bench_result):
    bench = json.loads(bench_result.read_text(encoding="utf-8"))
    assert {r["major"] for r in bench} == {2, 4}
    assert all(r["connected"] and not r["swift_errors"] for r in bench)
    report = package_app(app, output)
    details = inspect_ipa(output)
    info = details["info"]
    assert info["CFBundleIdentifier"] == "local.lok.hondaplay"
    assert info["CFBundleDisplayName"] == "hondaplay"
    assert info["CFBundleShortVersionString"] == "0.3.4"
    assert info["HondaPlayExperimental"] is True
    assert info["CFBundleIcons"]["CFBundlePrimaryIcon"]["CFBundleIconName"] == "AppIcon"
    with zipfile.ZipFile(output) as archive:
        names = archive.namelist()
        assert details["prefix"] + "Assets.car" in names
        assert not any(details["prefix"] + name in names for name in ("private.x963", "certificate.p7b", "leaf.cer"))
    report.update(app_name="hondaplay", version="0.3.4", icon="black Honda H on white",
        wired_video_presets=[[1920, 1080], [1920, 720], [1280, 720]],
        wired_default_video=[1920, 1080, 30], source_wifi_descriptor=True,
        usb_carlife_audio_implemented=False, audio_route_picker=True,
        wifi_carlife_implemented=True, wired_carlife="experimental USB mux; reused CarWithin handshake/video/touch; vehicle unverified",
        auto_connect="remembered Wi-Fi; active app; subnet fallback when SSID unavailable",
        real_vehicle_tested=False, runtime_tested=False, policy_smoke_checks=20,
        independent_pc_handshake_protocols=[2, 4], independent_pc_real_video_tested=False,
        source_icon_sha256=hashlib.sha256((HERE / "hondaplay-icon.png").read_bytes()).hexdigest())
    report_path = output.with_suffix(".verification.json")
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--bench-result", type=Path, required=True)
    options = parser.parse_args()
    package(options.app.resolve(), options.output.resolve(), options.bench_result.resolve())
