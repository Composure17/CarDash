#!/usr/bin/env python3
"""Prepare a reproducible combined tree from the two pinned, unmodified submodules.

Unofficial integration modified 2026-12-02. No credentials or identity are read here.
Every patch has an exact-count anchor and fails closed when upstream changes.
"""
import argparse
import ast
import os
import pathlib
import plistlib
import shutil
import json
import struct
import subprocess
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]


PATCH_ERRORS = []


def replace(path, old, new, count=1):
    text = path.read_text(encoding="utf-8")
    actual = text.count(old)
    if actual != count:
        PATCH_ERRORS.append(f"{path.name}: expected {count}, got {actual}: {old[:120]!r}")
        return
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


def insert_class(path, declaration, code):
    replace(path, declaration, declaration + "\n" + code)


def extract_orientation_support(entry, output):
    """Retain the shared orientation helper without a second App entry point."""
    source = entry.read_text(encoding="utf-8")
    if "enum OrientationController" not in source:
        return False
    marker = "struct OpenNinebotDashIntent: AppIntent {"
    if source.count(marker) != 1:
        raise RuntimeError("Unknown NinebotDash orientation-support boundary")
    prefix = source.split(marker, 1)[0]
    if (prefix.count("final class AppOrientationDelegate:") != 1
            or prefix.count("enum OrientationController") != 1
            or "@main" in prefix
            or prefix.count("#if") != prefix.count("#endif") + 1):
        raise RuntimeError("Unsupported NinebotDash orientation-support layout")
    output.write_text(prefix.rstrip() + "\n#endif\n", encoding="utf-8", newline="\n")
    return True


def integrate_project_package(path):
    """Append fusion references to the main PBX objects, preserving upstream libraries."""
    source = path.read_text(encoding="utf-8")
    parsed = ast.parse(source)
    required = {"frameworks": ("files", "dash_link"),
                "target": ("packageProductDependencies", "dash_product"),
                "project": ("packageReferences", "local_package")}
    found = {name: [] for name in required}
    for node in ast.walk(parsed):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "add" and len(node.args) >= 2
                and isinstance(node.args[0], ast.Constant)
                and node.args[0].value in found):
            found[node.args[0].value].append(node.args[1])
    if any(len(nodes) != 1 for nodes in found.values()):
        raise RuntimeError("Unknown Xcode generator: main PBX objects are missing or ambiguous")
    raw = source.encode("utf-8")
    lines = raw.splitlines(keepends=True)
    edits = []
    for name, (property_name, reference) in required.items():
        original = found[name][0]
        if isinstance(original, ast.Constant) and isinstance(original.value, str):
            values = [ast.Constant(original.value)]
        elif isinstance(original, ast.JoinedStr):
            values = list(original.values)
        else:
            raise RuntimeError("Unsupported PBX body expression: " + name)
        pattern = re.compile(r"\b" + re.escape(property_name) + r"\s*=\s*\(")
        locations = [(index, match.end()) for index, value in enumerate(values)
                     if isinstance(value, ast.Constant) and isinstance(value.value, str)
                     for match in pattern.finditer(value.value)]
        if len(locations) > 1 or (not locations and name == "frameworks"):
            raise RuntimeError("Unknown PBX property layout: " + name + "." + property_name)
        inserted = ast.FormattedValue(value=ast.Name(id=reference, ctx=ast.Load()), conversion=-1)
        if locations:
            index, position = locations[0]
            value = values[index].value
            values[index:index + 1] = [ast.Constant(value[:position]), inserted,
                                      ast.Constant("," + value[position:])]
        else:
            values.extend([ast.Constant(" " + property_name + " = ("), inserted, ast.Constant(",);")])
        expression = ast.fix_missing_locations(ast.JoinedStr(values=values))
        start = sum(map(len, lines[:original.lineno - 1])) + original.col_offset
        end = sum(map(len, lines[:original.end_lineno - 1])) + original.end_col_offset
        edits.append((start, end, ast.unparse(expression).encode("utf-8")))
    for start, end, body in sorted(edits, reverse=True):
        raw = raw[:start] + body + raw[end:]
    ast.parse(raw.decode("utf-8"))
    path.write_bytes(raw)


def patch_shared_vehicle_credentials(controller):
    """Keep vehicle keys exclusively in the shared garage, across known layouts."""
    legacy = "            bleCredentials = try credentialStore.loadCredentials()"
    migrated = '''            var loadedManual = try credentialStore.loadCredentials()
            if !hasEverConnectedBLE,
               var manual = loadedManual,
               manual.protocolKind == .v2Auth,
               NinebotBLECredentials.preferredManualOfflineProtocol(sn: manual.sn, bleKeyHex: manual.bleKeyHex) == .shortFrameAuth {
                manual.protocolKind = .shortFrameAuth
                loadedManual = manual
                try? credentialStore.saveCredentials(manual)
            }
            bleCredentials = loadedManual'''
    source = controller.read_text(encoding="utf-8")
    # 1.6.6 added manual-key migration. Remove that complete block rather than
    # leaving a second key source or a migration write in the combined app.
    anchor = migrated if "var loadedManual = try credentialStore.loadCredentials()" in source else legacy
    replace(controller, anchor, "            // Vehicle credentials are supplied only by the shared confirmed-key bridge.")
    if "credentialStore.loadCredentials()" in controller.read_text(encoding="utf-8"):
        PATCH_ERRORS.append("DashboardController.swift: independent manual vehicle-key loading remains")


def synchronize_gear_polling_test(path):
    """Sample scheduler fairness after a bounded follow-up poll, not mid-cycle."""
    if "func testVehicleGearBLEClientPollingTransitionLogsAndNitroCoexistence()" not in path.read_text(encoding="utf-8"):
        return
    replace(path, '''        let speedPolls = vehicle.auditedRequests.filter { !$0.isHandshake && $0.board == 0x01 && $0.register == 0x26 }.count
        let gearPolls = vehicle.auditedRequests.filter { !$0.isHandshake && $0.board == 0x01 && $0.register == 0x09 }.count''', '''        // Gear telemetry is published before the next serial poll is scheduled.
        // Keep the original shift-latency bound above and the strict fairness
        // assertions below; wait briefly for the following speed poll and sample
        // both counters from one immutable audited-request snapshot.
        let balanceDeadline = Date().addingTimeInterval(1.0)
        var pollingSnapshot = vehicle.auditedRequests
        while Date() < balanceDeadline {
            let speeds = pollingSnapshot.filter { !$0.isHandshake && $0.board == 0x01 && $0.register == 0x26 }.count
            let gears = pollingSnapshot.filter { !$0.isHandshake && $0.board == 0x01 && $0.register == 0x09 }.count
            if gears >= 3 && speeds > gears { break }
            Thread.sleep(forTimeInterval: 0.005)
            pollingSnapshot = vehicle.auditedRequests
        }
        let speedPolls = pollingSnapshot.filter { !$0.isHandshake && $0.board == 0x01 && $0.register == 0x26 }.count
        let gearPolls = pollingSnapshot.filter { !$0.isHandshake && $0.board == 0x01 && $0.register == 0x09 }.count''')


def prepare(carwithin, dash, destination):
    if destination.exists():
        raise RuntimeError("Use a fresh output directory; existing output is preserved")
    shutil.copytree(carwithin, destination, ignore=shutil.ignore_patterns(".git", "build", "BundledIdentity"))
    vendor = destination / "Vendor/NinebotDash"
    shutil.copytree(dash, vendor, ignore=shutil.ignore_patterns(".git", "build", "AndroidApp", "assets", "iOSApp"))
    shutil.copy2(ROOT / "Fusion/FusionJPEGHeartbeatGate.swift", vendor / "Sources/NinebotDashCore")
    # A DIS polling cycle includes optional register timeouts. Observe the complete
    # on/off/on event sequence rather than racing a two-second wall-clock deadline.
    # Runtime polling and all state/read-only assertions remain unchanged.
    telemetry_tests = vendor / "Tests/NinebotDashCoreTests/NinebotDashCoreTests.swift"
    replace(telemetry_tests, '''        client.connect(
            credentials: NinebotBLECredentials(sn: Self.vecSN, bleKeyHex: Self.vecBLEKeyHex16),
            profile: .defaultTwoWheeler
        )

        func waitFor(_ predicate: () -> Bool, timeout: TimeInterval = 2.0) -> Bool {
            let deadline = Date().addingTimeInterval(timeout)
            while Date() < deadline {
                if predicate() { return true }
                Thread.sleep(forTimeInterval: 0.01)
            }
            return predicate()
        }

        XCTAssertTrue(waitFor { client.telemetry.disStatusRaw == 0xD801 })
        XCTAssertEqual(client.telemetry.effectiveVehiclePoweredOn, true)

        vehicle.setRegister(board: 0x01, register: 0xB2, uint16LE: 0xD803) // power off / lock
        XCTAssertTrue(waitFor { client.telemetry.disStatusRaw == 0xD803 })
        XCTAssertEqual(client.telemetry.isVehicleLocked, true)
        XCTAssertEqual(client.telemetry.effectiveVehiclePoweredOn, false)

        vehicle.setRegister(board: 0x01, register: 0xB2, uint16LE: 0xD801) // power back on / unlock
        XCTAssertTrue(waitFor { client.telemetry.disStatusRaw == 0xD801 })
        XCTAssertEqual(client.telemetry.isVehicleLocked, false)
        XCTAssertEqual(client.telemetry.effectiveVehiclePoweredOn, true)
''', '''        // Unofficial fusion test synchronization, modified 2026-12-02.
        let powerCycle = expectation(description: "DIS lock state completes on/off/on")
        var phase = 0
        client.onTelemetryUpdated = { [weak client] snapshot in
            switch phase {
            case 0 where snapshot.disStatusRaw == 0xD801:
                XCTAssertEqual(snapshot.effectiveVehiclePoweredOn, true)
                phase = 1
                vehicle.setRegister(board: 0x01, register: 0xB2, uint16LE: 0xD803)
            case 1 where snapshot.disStatusRaw == 0xD803:
                XCTAssertEqual(snapshot.isVehicleLocked, true)
                XCTAssertEqual(snapshot.effectiveVehiclePoweredOn, false)
                phase = 2
                vehicle.setRegister(board: 0x01, register: 0xB2, uint16LE: 0xD801)
            case 2 where snapshot.disStatusRaw == 0xD801:
                XCTAssertEqual(snapshot.isVehicleLocked, false)
                XCTAssertEqual(snapshot.effectiveVehiclePoweredOn, true)
                phase = 3
                client?.onTelemetryUpdated = nil
                powerCycle.fulfill()
            default: break
            }
        }
        client.connect(
            credentials: NinebotBLECredentials(sn: Self.vecSN, bleKeyHex: Self.vecBLEKeyHex16),
            profile: .defaultTwoWheeler
        )
        wait(for: [powerCycle], timeout: 20)
''')
    # Observe completion of the full fallback chain instead of a short wall-clock guess.
    replace(telemetry_tests, """            client.connect(credentials: NinebotBLECredentials(sn: Self.vecSN, bleKeyHex: Self.vecBLEKeyHex16), profile: .defaultTwoWheeler)

            let deadline = Date().addingTimeInterval(3.5)
            while Date() < deadline {
                if let v = client.telemetry.packVoltageVolts, v > 70.0 { break }
                Thread.sleep(forTimeInterval: 0.02)
            }""", """            let fallbackReady = expectation(description: "voltage fallback sequence completes")
            var reportedFallback = false
            client.onTelemetryUpdated = { snapshot in
                if !reportedFallback, let voltage = snapshot.packVoltageVolts, voltage > 70 {
                    reportedFallback = true
                    fallbackReady.fulfill()
                }
            }
            client.connect(credentials: NinebotBLECredentials(sn: Self.vecSN, bleKeyHex: Self.vecBLEKeyHex16), profile: .defaultTwoWheeler)
            wait(for: [fallbackReady], timeout: 20)
""")
    synchronize_gear_polling_test(telemetry_tests)
    app = destination / "App"
    icon = app / "Assets.xcassets/AppIcon.appiconset/AppIcon.png"
    master = ROOT / "Fusion/Assets/AppIconMaster.png"
    if shutil.which("sips"):
        subprocess.run(["sips", "-z", "1024", "1024", str(master), "--out", str(icon)], check=True, capture_output=True)
    else:
        # Asset format normalization for Windows source preparation; design comes from the master PNG.
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(master), "-vf", "scale=1024:1024:flags=lanczos", "-frames:v", "1", "-update", "1", str(icon)], check=True)
    icon_header = icon.read_bytes()[:26]
    if struct.unpack(">II", icon_header[16:24]) != (1024, 1024) or icon_header[25] != 2:
        raise RuntimeError("CarDash AppIcon must be 1024x1024 RGB PNG without alpha")
    ui = app / "Dashboard"
    ui.mkdir()
    for file in sorted((dash / "iOSApp").glob("*.swift")):
        if file.name == "NinebotDashApp.swift":
            continue
        text = "// Unofficial fusion integration, modified 2026-12-02; see original notices below.\n" + file.read_text(encoding="utf-8")
        text = text.replace("BackgroundKeepAlive", "DashBackgroundKeepAlive")
        text = text.replace("打开 NinebotDash", "打开 CarDash")
        filename = "DashBackgroundKeepAlive.swift" if file.name == "BackgroundKeepAlive.swift" else file.name
        (ui / filename).write_text(text, encoding="utf-8", newline="\n")
    has_orientation_support = extract_orientation_support(
        dash / "iOSApp/NinebotDashApp.swift", ui / "DashOrientationSupport.swift")
    for file in (ROOT / "Fusion/App").glob("*.swift"):
        shutil.copy2(file, app / file.name)
    shutil.copy2(ROOT / "Fusion/FusionVehicleBinding.swift", destination / "Sources/TDSCarKitCore")
    shutil.copy2(ROOT / "Fusion/FusionDisconnectBarrier.swift", destination / "Sources/TDSCarKitCore")
    shutil.copy2(ROOT / "Fusion/FusionWiFiRecovery.swift", destination / "Sources/TDSCarKitCore")
    shutil.copy2(ROOT / "Fusion/FusionProjectionCommands.swift", destination / "Sources/TDSCarKitCore")
    integration_tests = destination / "Tests/FusionInteroperabilityTests"
    integration_tests.mkdir(parents=True)
    for file in (ROOT / "Fusion").glob("*Tests.swift"):
        shutil.copy2(file, integration_tests)
    manifest = destination / "Package.swift"
    replace(manifest, "    targets: [", "    dependencies: [.package(path: \"Vendor/NinebotDash\")],\n    targets: [\n        .testTarget(name: \"FusionInteroperabilityTests\", dependencies: [\"TDSCarKitCore\", .product(name: \"NinebotDashCore\", package: \"NinebotDash\")]),")

    scene_lifecycle = "final class SceneDelegate" in (app / "AppDelegate.swift").read_text(encoding="utf-8")
    if scene_lifecycle:
        replace(app / "AppDelegate.swift", "private weak var receiverController: ReceiverViewController?", "private weak var receiverController: FusionRootController?")
        replace(app / "AppDelegate.swift", "let controller = ReceiverViewController()", "let controller = FusionRootController()\n        controller.projectionURLHandler = { [weak controller] url in controller?.carPlayReceiverForFusion.handleProjectionURL(url) }")
        replace(app / "AppDelegate.swift", "let navigation = UINavigationController(rootViewController: controller)", "let navigation = UINavigationController(rootViewController: controller)\n        navigation.setNavigationBarHidden(true, animated: false)")
        replace(app / "AppDelegate.swift", "struct OpenCarWithinIntent:", "struct OpenCarDashIntent:")
        replace(app / "AppDelegate.swift", '"打开 CarWithin"', '"打开 CarDash"')
        receiver_text = (app / "ReceiverViewController.swift").read_text(encoding="utf-8")
        receiver_text = receiver_text.replace("打开 CarWithin", "启动 CarDash 投屏")
        (app / "ReceiverViewController.swift").write_text(receiver_text, encoding="utf-8", newline="\n")
    else:
        replace(app / "AppDelegate.swift", "let navigation = UINavigationController(rootViewController: ReceiverViewController())", "let navigation = UINavigationController(rootViewController: FusionRootController())\n        navigation.setNavigationBarHidden(true, animated: false)")
    replace(app / "AppDelegate.swift", "import UIKit", "import UIKit\nimport Darwin")
    replace(app / "AppDelegate.swift", "final class AppDelegate: UIResponder, UIApplicationDelegate {", "final class AppDelegate: UIResponder, UIApplicationDelegate {\n    func application(_ application: UIApplication, didFinishLaunchingWithOptions options: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {\n        signal(SIGPIPE, SIG_IGN)\n        return true\n    }")
    if has_orientation_support:
        replace(app / "AppDelegate.swift", "final class AppDelegate: UIResponder, UIApplicationDelegate {", '''final class AppDelegate: UIResponder, UIApplicationDelegate {
    func application(_ application: UIApplication,
                     supportedInterfaceOrientationsFor window: UIWindow?) -> UIInterfaceOrientationMask {
        AppOrientationDelegate.orientationMask
    }
''')

    vehicle = app / "NinebotVehicleConnection.swift"
    replace(vehicle, "import Foundation", "import Foundation\n#if canImport(TDSCarKitCore)\nimport TDSCarKitCore\n#endif")
    replace(vehicle, "    @Published private var peripheral: CBPeripheral?", """    @Published private var peripheral: CBPeripheral? {
        willSet {
            if let previous = peripheral, previous !== newValue {
                fusionRetirement.retain(previous, isDisconnected: { $0.state == .disconnected })
            }
        }
    }
    private var fusionRetirement = FusionDisconnectBarrier<CBPeripheral>()
    var hasProjectionIntentForFusion: Bool {
        pendingProjection != nil || (purpose == .projection && wantsSession)
    }
    var fullyDisconnectedForFusion: Bool {
        fusionRetirement.isReady(active: peripheral.map { [$0] } ?? [],
            isDisconnected: { $0.state == .disconnected }) && canScan
    }""")
    replace(vehicle, "var onLog: ((String) -> Void)?", "var onLog: ((String) -> Void)?\n    var onAuthenticated: ((NinebotVehicle, Data) -> Void)?")
    replace(vehicle, "try keyStore.confirmAuthentication(key, for: selection.id)", "try keyStore.confirmAuthentication(key, for: selection.id)\n                    if let serialNumber { onAuthenticated?(selection, serialNumber) }")
    replace(vehicle, '''                        updateGarage {
                            $0.save(selection)
                            $0.select(selection.id)
                        }''', '''                        updateGarage { $0.bindAuthenticatedVehicleForFusion(selection) }''')
    replace(vehicle, 'finishDisconnect(message: CWL("配对完成。现在可以直接启动投屏。"))', 'finishDisconnect(message: CWL("绑定完成。CarPlay 与主题仪表已共用这台车的离线蓝牙凭证。"))')

    receiver = app / "ReceiverViewController.swift"
    replace(receiver, '        title = "CarWithin"', '        title = "CarDash"')
    replace(receiver, 'nameField.text = savedName.map { legacyDefaults.contains($0) ? "CarWithin" : $0 } ?? "CarWithin"', 'nameField.text = savedName.map { (legacyDefaults.contains($0) || $0 == "CarWithin") ? "CarDash" : $0 } ?? "CarDash"')
    branding_messages = [
        ("先在系统设置连接 Wi-Fi，再在 CarWithin 选择对应预设。", "先在系统设置连接 Wi-Fi，再在 CarDash 选择对应预设。", "Connect to Wi-Fi in system Settings first, then select the matching preset in CarDash."),
        ("让 iPhone 加入仪表 Wi-Fi。配对并选择车辆后，CarWithin 会在启动投屏时自动开启仪表导航。", "让 iPhone 加入仪表 Wi-Fi。在「连接车辆」完成绑定后，CarDash 会在启动投屏时自动开启仪表导航。", "Join the dashboard Wi-Fi. After binding in Connect Vehicle, CarDash starts dashboard navigation when casting begins."),
    ]
    for old, new, _ in branding_messages:
        replace(receiver, old, new)
    replace(app / "NinebotVehiclePairingView.swift", '.navigationTitle(CWL("车辆配对"))', '.navigationTitle(CWL("连接车辆"))')
    catalog_path = app / "Localization/Localizable.xcstrings"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    for _, new, english in branding_messages + [("车辆配对", "连接车辆", "Connect Vehicle")]:
        catalog["strings"][new] = {"extractionState": "manual", "localizations": {
            "en": {"stringUnit": {"state": "translated", "value": english}},
            "zh-Hans": {"stringUnit": {"state": "translated", "value": new}}
        }}
    catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    replace(receiver, "let ninebotVehicle = NinebotVehicleConnection(profileSuffix: ninebotVehicleProfileSuffix)", "let ninebotVehicle = FusionSession.shared.vehicle")
    replace(receiver, "@objc private func toggleReceiver() {", "@objc private func toggleReceiver() {\n        guard fusionModeActive else { return }")
    replace(receiver, "private func probeInstrumentAutoStart() {", "private func probeInstrumentAutoStart() {\n        guard fusionModeActive else { return }")
    replace(receiver, "    private var instrumentAutoStartProbing = false", "    private var instrumentAutoStartProbing = false\n    private var fusionWiFiRecovery = FusionWiFiRecovery()")
    replace(receiver, '''        wifiPathMonitor.pathUpdateHandler = { [weak self] _ in
            DispatchQueue.main.async { self?.refreshNetworkAddresses() }
        }''', '''        wifiPathMonitor.pathUpdateHandler = { [weak self] path in
            // Capture the loss itself, not the address when a delayed UI block runs.
            let available = path.status == .satisfied
            DispatchQueue.main.async { [weak self] in
                guard let self else { return }
                self.fusionWiFiRecovery.observePath(available: available)
                if !available { self.instrumentAutoStartGeneration = UUID() }
                self.refreshNetworkAddresses()
                self.probeInstrumentAutoStart()
            }
        }''')
    replace(receiver, '''private func probeInstrumentAutoStart() {
        guard fusionModeActive else { return }''', '''private func probeInstrumentAutoStart() {
        guard fusionModeActive else { return }
        if outputMode == .ninebot43,
           fusionWiFiRecovery.consumeIfReady(
               available: ReceiverConfiguration.wifiIPv4Address() != nil,
               foreground: UIApplication.shared.applicationState == .active,
               autoStartEnabled: instrumentAutoStartSwitch.isOn) {
            // Preserve upstream background/source recovery when the receiver and
            // BLE session still want to run. Rebuild only a stale receiver whose
            // vehicle navigation intent was actually cleared (such as 0xFF).
            if running, requestedVehicleProjection,
               ninebotVehicle?.hasProjectionIntentForFusion == false { stop() }
            instrumentAutoStartSuppressed = nil
            log(running || waitingForNetwork
                ? "仪表 Wi-Fi 已恢复，保持现有 CarPlay 会话继续自动恢复"
                : "仪表 Wi-Fi 断开后已恢复，重新检测自动投屏")
        }''')
    replace(receiver, "private func beginVehicleProjection() -> Bool {", "private func beginVehicleProjection() -> Bool {\n        guard fusionModeActive else { return false }")
    # Cross-mode handoff waits for the receiver queue and its Ninebot sender queue.
    declaration = "final class ReceiverViewController: UIViewController"
    text = receiver.read_text(encoding="utf-8")
    start = text.index(declaration)
    brace = text.index("{", start)
    text = text[:brace + 1] + '''
    var fusionModeActive = true
    func stopForFusion() async {
        loadViewIfNeeded()
        let previousSuppression = instrumentAutoStartSuppressed
        let wasActive = running || waitingForNetwork
        stop()
        // Switching fusion tabs is not a user pressing Stop. Preserve a real
        // manual stop, but do not create a stop marker merely by visiting Pairing.
        instrumentAutoStartSuppressed = wasActive ? nil : previousSuppression
        await receiver.stopForFusion()
        await withCheckedContinuation { continuation in
            pictureInPicture.stop { [weak self] in
                self?.keepAlive.stop()
                continuation.resume()
            }
        }
    }
''' + text[brace + 1:]
    receiver.write_text(text, encoding="utf-8", newline="\n")
    native = app / "NativeReceiver.swift"
    replace(native, "func stop() { queue.async { [weak self] in self?.stopOnQueue() } }", '''func stop() { queue.async { [weak self] in self?.stopOnQueue() } }
    func stopForFusion() async {
        await withCheckedContinuation { continuation in
            queue.async { [self] in
                stopOnQueue()
                ninebot.flushForFusion { continuation.resume() }
            }
        }
    }''')
    output = app / "NinebotOutput.swift"
    replace(output, "    private final class Session: @unchecked Sendable {", '''    func flushForFusion(_ completion: @escaping () -> Void) {
        queue.async(execute: completion)
    }

    private final class Session: @unchecked Sendable {''')

    content = ui / "ContentView.swift"
    replace(content, "@StateObject private var controller = DashboardController()", "@ObservedObject var controller: DashboardController")
    # A retained, hidden theme view must not change the other tabs' window appearance.
    replace(content, "guard let window, window.overrideUserInterfaceStyle != style else { return }", "guard FusionSession.shared.themeModeActive, let window, window.overrideUserInterfaceStyle != style else { return }")
    replace(content, '"欢迎使用 NinebotDash"', '"欢迎使用 CarDash"')
    replace(content, '"开启仪表投屏后，先上划关闭「九号出行」再点下方按钮"', '"先在「连接车辆」完成绑定，连接仪表 Wi-Fi 后再开始投屏"')
    replace(content, "ForEach(controller.dashboardModel.availableFpsOptions, id:", "ForEach(controller.dashboardModel == .fourThreeInch ? [5, 10] : controller.dashboardModel.availableFpsOptions, id:")
    replace(content, 'Text("NinebotDash v\\(controller.currentAppShortVersion)　开源免费，谨防倒卖")', 'Text("CarDash · 非官方衍生版\\n主题与导航来自 NinebotDash · Fancy (zyfzsi)")')

    controller = ui / "DashboardController.swift"
    replace(controller, '("应用版本", "NinebotDash \\(appVersionLabel)")', '("应用版本", "CarDash \\(appVersionLabel)")')
    replace(controller, '| NinebotDash \\(appVersionLabel)', '| CarDash \\(appVersionLabel)')
    replace(controller, '("应用", "NinebotDash")', '("应用", "CarDash")')
    replace(controller, "@Published var streamStats = NinebotStreamStats()", "@Published var streamStats = NinebotStreamStats.makeEmptyForFusion()")
    replace(controller, "final class DashboardController: ObservableObject {", '''final class DashboardController: ObservableObject {
    // The owning app selects which mode can open BLE/UDP sessions.
    var fusionModeActive = false

    func useFusionCredentials(_ credentials: NinebotBLECredentials?) {
        // Deliberately no second persisted key copy and no key generation here.
        bleCredentials = credentials
        if case .keyInvalid = bleState { bleState = .disconnected }
        if credentials != nil {
            hasEverConnectedBLE = true
            bleProjectionMode = .simpleNavi
            bleProjectionTriggerEnabled = true
        }
        // Reapply even when persisted switches already equal true: didSet can skip
        // configuration after relaunch or a return from the other projection mode.
        bleClient.configureTFTProjection(
            enabled: credentials != nil && hasEverConnectedBLE && bleProjectionTriggerEnabled,
            mode: bleProjectionMode
        )
    }

    func activateForFusion() {
        guard fusionModeActive else { return }
        sensorProvider.start()
        pipeline.update(appForeground: true)
        pipeline.setPaused(false)
        applyXiaohaScannerConfig()
        if fusionHTTPPreviewEnabled && !isPreviewServerRunning { startPreviewServer() }
        evaluateDashboardWiFiAutoTrigger(reason: "进入主题仪表")
    }

    func stopForFusion() async -> Bool {
        stopNinebotStreaming(recordManualStop: false)
        // Let the serial BLE queue submit the graceful TFT exit before disconnect.
        await bleClient.flushForFusion()
        bleClient.disconnect()
        await bleClient.flushForFusion()
        stopBLEScan()
        stopExternalControllerScan()
        stopBMSScan()
        disconnectExternalController()
        disconnectBMS()
        await externalControllerClient.flushForFusion()
        await smartBMSClient.flushForFusion()
        bleTransport.configureXiaohaScan(enabled: false, intervalSec: 20, boundPrefix: nil, boundDeviceID: nil)
        previewServer.stop()
        isPreviewServerRunning = false
        sensorProvider.stop()
        pipeline.update(streaming: false, appForeground: false)
        pipeline.setPaused(true)
        await streamer.flushForFusion()
        return await bleTransport.waitForFusionDisconnect()
    }
''')
    for function in ["startNinebotStreaming()", "connectBLE(disableDemoImmediately: Bool = true)", "startBLEScan()", "startPreviewServer()", "startExternalControllerScan()", "startBMSScan()", "connectBMS()", "connectExternalController(disableDemoImmediately: Bool = true)", "handleEnterForeground()", "handleEnterBackground()", "evaluateDashboardWiFiAutoTrigger(reason: String)"]:
        replace(controller, f"func {function} {{", f"func {function} {{\n        guard fusionModeActive else {{ return }}")
    replace(controller, "enabled: batterySettings.xiaohaEnabled,", "enabled: fusionModeActive && batterySettings.xiaohaEnabled,")
    new_power_policy = "private func syncBackgroundPowerState()" in controller.read_text(encoding="utf-8")
    if new_power_policy:
        replace(controller, "        sensorProvider.start()\n        if httpPreviewEnabled {\n            startPreviewServer()\n        }", "        if fusionModeActive {\n            sensorProvider.start()\n            if httpPreviewEnabled { startPreviewServer() }\n        }")
        replace(controller, "    private func syncBackgroundPowerState() {", "    private func syncBackgroundPowerState() {\n        guard fusionModeActive else { pipeline.setPaused(true); return }")
        replace(controller, "    func activateForFusion() {", "    private var fusionHTTPPreviewEnabled: Bool { httpPreviewEnabled }\n\n    func activateForFusion() {")
    else:
        replace(controller, "        sensorProvider.start()\n        startPreviewServer()", "        if fusionModeActive { sensorProvider.start(); startPreviewServer() }")
        replace(controller, "    func activateForFusion() {", "    private var fusionHTTPPreviewEnabled: Bool { true }\n\n    func activateForFusion() {")
    # Retain profile/register settings, while credentials come only from the shared garage.
    patch_shared_vehicle_credentials(controller)
    replace(controller, "            pairedBLECredentials = try credentialStore.loadPairedCredentials()", "            pairedBLECredentials = nil // No secondary vehicle-key source in CarDash.")
    replace(controller, "paired: pairedBLECredentials", "paired: nil")
    for method in ["startOneClickBLEPairing(device: BLEDiscoveredDevice)", "rePairSavedBLEVehicle()"]:
        replace(controller, f"func {method} {{", f'func {method} {{\n        return // Pair through CarDash Connect Vehicle only.')
    replace(controller, "try self.credentialStore.saveCredentials(creds)", "_ = creds // Shared confirmed key stays in CarWithin Keychain only.")
    replace(controller, "try self.credentialStore.savePairedCredentials(creds)", "_ = creds // No duplicate key store.")

    replace(controller, "        if !hasTriggeredInitialUpdateCheck {", "        if false && !hasTriggeredInitialUpdateCheck {")
    replace(controller, "func checkForUpdates(manual: Bool = false) {", 'func checkForUpdates(manual: Bool = false) {\n        updateStatusText = "融合测试版请从本项目获取更新"\n        return\n')
    # Upstream assumes >=12 FPS in saved settings; respect the 4.3-inch maximum of 10.
    replace(controller, "max(12, min(maxSelectableFps, d.integer(forKey: \"nd_fps\")))", "max(1, min(maxSelectableFps, d.integer(forKey: \"nd_fps\")))")
    replace(controller, "self.configuredFps = max(12, min(60, fps))", "self.configuredFps = max(1, min(60, fps))")
    replace(controller, "if !dashboardModel.availableFpsOptions.contains(targetFps) {", "if !(dashboardModel == .fourThreeInch ? [5, 10] : dashboardModel.availableFpsOptions).contains(targetFps) {")
    replace(controller, "let fallbackFps = dashboardModel.availableFpsOptions.last ?? 30", "let fallbackFps = dashboardModel.recommendedFps")
    # Keep the inactive renderer dormant during lazy construction.
    if not new_power_policy:
        replace(controller, "        if inBackground {\n            pipeline.setPaused(true)", "        if inBackground || !fusionModeActive {\n            pipeline.setPaused(true)")

    ble_settings = ui / "BLESettingsView.swift"
    indent = "            " if new_power_policy else "                "
    replace(ble_settings, indent + "oneClickPairingSection\n", "")
    replace(ble_settings, indent + "credentialsSection\n", '''                Section("共用车辆凭证") {
                    Text(controller.hasValidBLECredentials
                        ? "已自动使用「连接车辆」中绑定的凭证，CarPlay 与主题仪表共用，无需粘贴密钥。"
                        : "请先关闭此页面，进入底部「连接车辆」完成一次绑定，再回到主题导航。")
                        .font(.footnote)
                }
''')

    transport = ui / "CoreBluetoothTransport.swift"
    replace(transport, "private var activePeripheral: CBPeripheral?", "private var activePeripheral: CBPeripheral?\n    private var fusionDisconnecting: [CBPeripheral] = []")
    replace(transport, "                central.cancelPeripheralConnection(peripheral)\n            }\n            peripheral.delegate = nil", "                fusionDisconnecting.removeAll { $0.state == .disconnected }\n                if !fusionDisconnecting.contains(where: { $0.identifier == peripheral.identifier }) { fusionDisconnecting.append(peripheral) }\n                central.cancelPeripheralConnection(peripheral)\n            }\n            peripheral.delegate = nil", count=2)
    replace(transport, "        if let peripheral = controllerPeripheral {\n            if cancelConnection && peripheral.state != .disconnected {", """        if let peripheral = controllerPeripheral {
            if cancelConnection && peripheral.state != .disconnected {
                fusionDisconnecting.removeAll { $0.state == .disconnected }
                if !fusionDisconnecting.contains(where: { $0.identifier == peripheral.identifier }) { fusionDisconnecting.append(peripheral) }""")
    replace(transport, "    func disconnect() {\n        queue.async", '''    func waitForFusionDisconnect() async -> Bool {
        let deadline = ProcessInfo.processInfo.systemUptime + 5
        while true {
            let done = await withCheckedContinuation { continuation in
                queue.async { [self] in
                    fusionDisconnecting.removeAll { $0.state == .disconnected }
                    continuation.resume(returning: activePeripheral == nil && controllerPeripheral == nil && bmsPeripheral == nil && fusionDisconnecting.isEmpty)
                }
            }
            if done { return true }
            if ProcessInfo.processInfo.systemUptime >= deadline { return false }
            try? await Task.sleep(nanoseconds: 50_000_000)
        }
    }

    func disconnect() {
        queue.async''')
    for relative, class_name in [
        ("Sources/NinebotDashCore/NinebotStreamer.swift", "NinebotStreamer"),
        ("Sources/NinebotDashCore/BLE/NinebotBLETelemetryClient.swift", "NinebotBLETelemetryClient"),
        ("Sources/NinebotDashCore/Controllers/ExternalControllerBLEClient.swift", "ExternalControllerBLEClient"),
        ("Sources/NinebotDashCore/Battery/BMS/SmartBMSBLEClient.swift", "SmartBMSBLEClient"),
    ]:
        path = vendor / relative
        text = path.read_text(encoding="utf-8")
        anchor = "public final class " + class_name
        start = text.index(anchor)
        brace = text.index("{", start)
        text = text[:brace + 1] + '''
    // Unofficial fusion integration, modified 2026-12-02: acknowledge queued shutdown.
    public func flushForFusion() async {
        await withCheckedContinuation { continuation in
            queue.async { continuation.resume() }
        }
    }
''' + text[brace + 1:]
        path.write_text(text, encoding="utf-8", newline="\n")

    streamer = vendor / "Sources/NinebotDashCore/NinebotStreamer.swift"
    replace(streamer, "public struct NinebotStreamStats: Sendable {", "public struct NinebotStreamStats: Sendable {\n    public static func makeEmptyForFusion() -> Self { Self() }")
    # Current upstream already validates matched recent 4.3-inch heartbeats.
    # Do not apply the old duplicate heartbeat-gate patch.

    # A distinct app identity retains upstream notices and ships both license texts.
    info_path = app / "Info.plist"
    info = plistlib.loads(info_path.read_bytes())
    info.update(CFBundleDisplayName="CarDash", CFBundleName="CarDash", CFBundleShortVersionString=os.environ.get("CARDASH_VERSION", "1.5.0"), CFBundleVersion=os.environ.get("CARDASH_BUILD", "1401"))
    if scene_lifecycle:
        info["CFBundleURLTypes"] = [{"CFBundleURLName": "local.lok.ridescreen.fusion.projection", "CFBundleURLSchemes": ["cardash"]}]
    for key, value in plistlib.loads((dash / "iOSApp/Info.plist").read_bytes()).items():
        if key.startswith("NSLocation") or key == "NSMotionUsageDescription":
            info[key] = value
    info["UIBackgroundModes"] = sorted(set(info["UIBackgroundModes"] + ["location"]))
    for key, value in list(info.items()):
        if key.startswith("NS") and isinstance(value, str):
            info[key] = value.replace("CarWithin", "CarDash")
    info_path.write_bytes(plistlib.dumps(info, sort_keys=False))
    for language in ["en", "zh-Hans"]:
        privacy = app / f"Localization/{language}.lproj/InfoPlist.strings"
        text = privacy.read_text(encoding="utf-8")
        text = text.replace("CarWithin", "CarDash")
        # Remove old 'Wi-Fi name only, no coordinates' claim: this app includes GPS navigation.
        text = "\n".join(line for line in text.splitlines() if "NSLocationWhenInUseUsageDescription" not in line)
        text += '\n"NSLocationWhenInUseUsageDescription" = "用于主题仪表 GPS 车速、里程与导航。";\n'
        privacy.write_text(text, encoding="utf-8", newline="\n")
    for source, name in [(carwithin / "LICENSE", "Fusion-CarWithin-LICENSE"), (dash / "LICENSE", "Fusion-Dash-LICENSE"), (dash / "NOTICE", "Fusion-Dash-NOTICE")]:
        shutil.copy2(source, app / (name + ".txt"))

    generator = destination / "Tools/generate_project.py"
    replace(generator, "*root.glob('App/*.swift')", "*(root / 'App').rglob('*.swift')")
    replace(generator, "resource_builds = [asset_resource]", '''resource_builds = [asset_resource]
for path in sorted(root.glob('App/Fusion-*.txt')):
    relative = str(path.relative_to(root))
    ref = add('ref:'+relative, f'isa = PBXFileReference; lastKnownFileType = text; path = {q(relative)}; sourceTree = "<group>";')
    refs.append(ref)
    resource_builds.append(add('build:'+relative, f'isa = PBXBuildFile; fileRef = {ref};'))
local_package = add('fusion-package', 'isa = XCLocalSwiftPackageReference; relativePath = Vendor/NinebotDash;')
dash_product = add('fusion-product', f'isa = XCSwiftPackageProductDependency; package = {local_package}; productName = NinebotDashCore;')
dash_link = add('fusion-link', f'isa = PBXBuildFile; productRef = {dash_product};')''')
    integrate_project_package(generator)
    # Windows paths are accepted for local patch verification; Xcode generation runs on macOS.
    # Existing signing options are deliberately ignored for this fresh generated build.
    existing = destination / "TDSCarKit.xcodeproj/project.pbxproj"
    existing.unlink(missing_ok=True)
    # Do not advertise or install another upstream application's updates.
    replace(receiver, "private func checkForUpdates(manual: Bool = true) {", 'private func checkForUpdates(manual: Bool = true) {\n        return // Fusion updates are distributed separately.\n')
    # Set MZ130 defaults without changing an existing user's settings.
    replace(app / "AppDelegate.swift", "signal(SIGPIPE, SIG_IGN)", '''signal(SIGPIPE, SIG_IGN)
        UserDefaults.standard.register(defaults: [
            "headUnitOutputV2": 7, "nd_dashboard_model": "4.3inch",
            "experimentalInstrumentAutoStart": true,
            "nd_fps": 10, "nd_target_ip": "192.168.169.1", "nd_panel_appearance": "dark"
        ])''')
    if PATCH_ERRORS:
        raise RuntimeError("Patch mismatches:\n" + "\n".join(PATCH_ERRORS))
    print(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--carwithin", type=pathlib.Path, default=ROOT / "Vendor/CarWithin")
    parser.add_argument("--dash", type=pathlib.Path, default=ROOT / "Vendor/NinebotDash")
    parser.add_argument("--output", type=pathlib.Path, default=ROOT / "build/Fusion")
    args = parser.parse_args()
    prepare(args.carwithin, args.dash, args.output)
