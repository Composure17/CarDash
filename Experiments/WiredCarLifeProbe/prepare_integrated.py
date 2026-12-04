#!/usr/bin/env python3
"""Prepare an isolated CarWithin-based hondaplay, keeping the vendor checkout unchanged."""
import argparse
import json
import plistlib
import re
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def replace_once(text, before, after):
    if text.count(before) != 1:
        raise ValueError("Upstream integration anchor changed: " + before[:80])
    return text.replace(before, after, 1)


def prepare(output, skip_icons=False):
    source = output / "Sources"
    shutil.copytree(REPO / "Vendor/CarWithin", source,
                    ignore=shutil.ignore_patterns(".git", ".build", "build"))
    app = source / "App"
    probe = (HERE / "WiredCarLifeProbe.swift").read_text(encoding="utf-8")
    probe = probe[:probe.index("@main\nstruct HondaPlayApp")]
    (app / "HondaWiredProbe.swift").write_text(probe, encoding="utf-8")
    for name in ["HondaPlayRootController.swift", "HondaAutoConnectPolicy.swift", "HondaWiredVideoPreset.swift"]:
        shutil.copy2(HERE / name, app / name)

    delegate = app / "AppDelegate.swift"
    code = delegate.read_text(encoding="utf-8")
    code = replace_once(code, "final class AppDelegate: UIResponder, UIApplicationDelegate {", '''final class AppDelegate: UIResponder, UIApplicationDelegate {
    func application(_ application: UIApplication, didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]? = nil) -> Bool {
        UserDefaults.standard.register(defaults: ["headUnitOutputV2": 1, "connectionMode": 1,
            "receiverName": "hondaplay", "autoRestart": true, "experimentalInstrumentAutoStart": false])
        return true
    }''')
    code = replace_once(code, "window.rootViewController = navigation", "window.rootViewController = HondaPlayRootController()")
    delegate.write_text(code, encoding="utf-8")

    controller = app / "ReceiverViewController.swift"
    code = controller.read_text(encoding="utf-8")
    code, count = re.subn(r"static let menuOrder: \[Self\] = \[[^\n]+\]", "static let menuOrder: [Self] = [.carLife]", code)
    if count != 1:
        raise ValueError("Upstream output menu anchor changed")
    code = replace_once(code, "var menuIndex: Int { Self.menuOrder.firstIndex(of: self)! }",
                        "var menuIndex: Int { Self.menuOrder.firstIndex(of: self) ?? 0 }")
    code = replace_once(code, "headUnitOutput.groups = brands.map { ChoiceMenu.Group(title: $0.0, indices: $0.1.map(\\.menuIndex)) }",
                        'headUnitOutput.groups = [ChoiceMenu.Group(title: "CarLife", indices: [0])]')
    code = replace_once(code, "if running || waitingForNetwork { stop(); return }", '''if running || waitingForNetwork {
            NotificationCenter.default.post(name: Notification.Name("hondaplay.userStopped"), object: nil)
            stop(); return
        }''')
    code = replace_once(code, "private func checkForUpdates(manual: Bool = true) {", '''private func checkForUpdates(manual: Bool = true) {
        if Bundle.main.bundleIdentifier == "local.lok.hondaplay" { return }''')
    code += '''

// hondaplay integration; this extension shares the original file's private members.
extension ReceiverViewController {
    var hondaIsRunning: Bool { running || waitingForNetwork }
    var hondaAutoConnectReady: Bool {
        identity != nil && outputMode == .carLife && presentedViewController == nil && viewIfLoaded?.window != nil &&
        !(ssidField.text ?? "").isEmpty && (openNetworkSwitch.isOn || !(passwordField.text ?? "").isEmpty)
    }
    func hondaStartCarLife() {
        guard !running, !waitingForNetwork, identity != nil else { return }
        headUnitOutput.selectedSegmentIndex = HeadUnitOutput.carLife.menuIndex
        modeControl.selectedSegmentIndex = 1
        modeChanged()
        toggleReceiver()
    }
    func hondaStopCarLife() {
        if running || waitingForNetwork { stop() }
    }
}
'''
    controller.write_text(code, encoding="utf-8")

    from integrate_usb import integrate_usb
    integrate_usb(source)
    from integrate_v2 import integrate_v2
    integrate_v2(source)
    from integrate_ack import patch as integrate_ack
    integrate_ack(source)
    from integrate_source import integrate_source
    integrate_source(source)

    info_path = app / "Info.plist"
    info = plistlib.loads(info_path.read_bytes())
    info.update(CFBundleDisplayName="hondaplay", CFBundleName="hondaplay",
                CFBundleShortVersionString="0.3.4", CFBundleVersion="8", HondaPlayExperimental=True,
                UISupportedExternalAccessoryProtocols=["com.baidu.CarLifeVehicleProtocol"],
                TDSWiFiNameDetection="YES")
    for key in ["NSBluetoothAlwaysUsageDescription", "NSCameraUsageDescription",
                "NSLocalNetworkUsageDescription", "NSLocationWhenInUseUsageDescription", "NSMicrophoneUsageDescription"]:
        if key in info:
            info[key] = info[key].replace("CarWithin", "hondaplay")
    info_path.write_bytes(plistlib.dumps(info))

    if not skip_icons:
        from build import build_icon
        icon_work = output / "icon-work"
        icon_app = icon_work / "Icon.app"
        icon_app.mkdir(parents=True)
        build_icon(icon_work, icon_app, "iphoneos")
        destination = app / "Assets.xcassets/AppIcon.appiconset"
        if not destination.resolve().is_relative_to(source.resolve()):
            raise ValueError("Icon destination escaped isolated source directory")
        if destination.exists():
            shutil.rmtree(destination)
        shutil.copytree(icon_work / "assets-iphoneos/Assets.xcassets/AppIcon.appiconset", destination)
        logo = app / "Assets.xcassets/hondaplay-logo.imageset"
        logo.mkdir()
        shutil.copy2(icon_app / "hondaplay-logo.png", logo / "hondaplay-logo.png")
        (logo / "Contents.json").write_text(json.dumps({"images": [{"idiom": "universal", "filename": "hondaplay-logo.png"}],
            "info": {"author": "xcode", "version": 1}}))

    print(json.dumps({"source": str(source), "bundle_id": "local.lok.hondaplay",
        "wifi_carlife": True, "wired": "experimental USB mux + reused CarLife handshake/video; unverified on vehicle", "auto_connect_policy": "remembered Wi-Fi; foreground",
        "identity_bundled": False, "version": "0.3.4"}))
    return source


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--skip-icons", action="store_true", help="Validate source integration without macOS icon tools")
    options = parser.parse_args()
    prepare(options.output.resolve(), options.skip_icons)
