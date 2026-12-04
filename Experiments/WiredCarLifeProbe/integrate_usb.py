#!/usr/bin/env python3
"""Patch only the isolated hondaplay source copy; vendor stays pinned and untouched."""
from pathlib import Path

HERE = Path(__file__).resolve().parent


def once(code, before, after):
    if code.count(before) != 1:
        raise ValueError("USB integration anchor changed: " + before[:100])
    return code.replace(before, after, 1)


def integrate_usb(source):
    app = source / "App"
    for name in ["HondaUSBFraming.swift", "HondaUSBTransport.swift"]:
        (app / name).write_bytes((HERE / name).read_bytes())
    p = app / "CarLifeOutput.swift"
    code = p.read_text(encoding="utf-8")
    code = once(code, "    private var session: Session?", """    private var session: Session?
    private var hondaUSB: HondaUSBTransport?
    private var hondaUSBBuffer = Data()
    private var hondaUSBFrames = 0""")
    code = once(code, "        link.connection.receive(minimumIncompleteLength:", "        guard let connection = link.connection else { return }\n        connection.receive(minimumIncompleteLength:")
    code = code.replace("link.connection.cancel()", "link.cancel()")
    code = code.replace("?.connection.cancel()", "?.cancel()")
    code = code.replace("$0.connection.cancel()", "$0.cancel()")
    code = once(code, "        generation = UUID(); running = false", """        generation = UUID(); running = false
        if let transport = hondaUSB {
            DispatchQueue.main.async { transport.close(reason: "receiver_stopped") }
        }
        hondaUSB = nil; hondaUSBBuffer.removeAll(); hondaUSBFrames = 0""")
    a = code.index("private final class Link {")
    b = code.index("// MARK: - Framing", a)
    code = code[:a] + '''private final class Link {
    let connection: NWConnection?
    let channel: Int
    var buffer = Data()
    var pendingBytes = 0
    var progressAt = DispatchTime.now()
    private var failed = false
    private var writer: ((Data, @escaping (Error?) -> Void) -> Void)?
    private var closeHandler: (() -> Void)?
    init(connection: NWConnection, channel: Int) { self.connection = connection; self.channel = channel }
    init(channel: Int, writer: @escaping (Data, @escaping (Error?) -> Void) -> Void, close: @escaping () -> Void) {
        connection = nil; self.channel = channel; self.writer = writer; closeHandler = close
    }
    func cancel() { connection?.cancel(); closeHandler?() }
    func write(_ data: Data) {
        guard !failed else { return }
        if pendingBytes == 0 { progressAt = .now() }
        pendingBytes += data.count
        let completed: (Error?) -> Void = { [weak self] error in
            guard let self else { return }
            self.pendingBytes = max(0, self.pendingBytes - data.count)
            self.progressAt = .now()
            if error != nil { self.failed = true; self.cancel() }
        }
        if let connection { connection.send(content: data, completion: .contentProcessed { completed($0) }) }
        else if let writer { writer(data, completed) }
        else { completed(HondaUSBError.invalid("usb_no_writer")) }
    }
    var stalled: Bool { failed || (pendingBytes > 0 && DispatchTime.now().uptimeNanoseconds - progressAt.uptimeNanoseconds > 4_000_000_000) }
}

''' + code[b:]
    code += (HERE / "HondaCarLifeUSB.swift.inc").read_text(encoding="utf-8")
    p.write_text(code, encoding="utf-8")

    p = app / "ReceiverConfiguration.swift"
    code = p.read_text(encoding="utf-8")
    code = once(code, "struct ReceiverConfiguration {", "struct ReceiverConfiguration {\n    var hondaWiredAccessoryID: Int? = nil")
    p.write_text(code, encoding="utf-8")

    p = app / "NativeReceiver.swift"
    code = p.read_text(encoding="utf-8")
    code = once(code, """                self.carLife.start(targetAddress: configuration.carLifeAddress, width: configuration.width,
                                   height: configuration.height, fps: configuration.maxFPS)""", """                if let accessoryID = configuration.hondaWiredAccessoryID {
                    self.carLife.startUSB(accessoryID: accessoryID, width: configuration.width,
                                         height: configuration.height, fps: configuration.maxFPS)
                } else {
                    self.carLife.start(targetAddress: configuration.carLifeAddress, width: configuration.width,
                                       height: configuration.height, fps: configuration.maxFPS)
                }""")
    p.write_text(code, encoding="utf-8")

    p = app / "SameDeviceProbe.swift"
    code = p.read_text(encoding="utf-8")
    code = once(code, "        let wifi = try AccessoryMessages.WiFi(ssid: configuration.ssid, password: configuration.password, channel: configuration.wifiChannel)", """        let wifi: AccessoryMessages.WiFi? = configuration.hondaWiredAccessoryID == nil
            ? try AccessoryMessages.WiFi(ssid: configuration.ssid, password: configuration.password, channel: configuration.wifiChannel) : nil""")
    p.write_text(code, encoding="utf-8")

    p = app / "ReceiverViewController.swift"
    code = p.read_text(encoding="utf-8")
    code = once(code, "final class ReceiverViewController:", "final class ReceiverViewController:")  # fail clearly if upstream renames it
    code = once(code, "    private var needsNetworkDetails: Bool { modeControl.selectedSegmentIndex != 0 || bluetoothSetupSwitch.isOn }", """    private var hondaWiredAccessoryID: Int?
    private var needsNetworkDetails: Bool { hondaWiredAccessoryID == nil && (modeControl.selectedSegmentIndex != 0 || bluetoothSetupSwitch.isOn) }""")
    code = once(code, "    private var localCarPlayAddress: String? {", "    private var localCarPlayAddress: String? {\n        if hondaWiredAccessoryID != nil { return \"127.0.0.1\" }")
    code = once(code, "        config.carLifeEnabled = outputMode == .carLife", """        config.carLifeEnabled = outputMode == .carLife
        config.hondaWiredAccessoryID = hondaWiredAccessoryID
        if hondaWiredAccessoryID != nil { config.ssid = ""; config.password = "" }""")
    code = once(code, "try config.validate(requiresWiFiCredentials: requiresWiFiCredentials)", "try config.validate(requiresLocalAddress: hondaWiredAccessoryID == nil, requiresWiFiCredentials: requiresWiFiCredentials)")
    code = once(code, "            watchStartupAddress(address)", "            if hondaWiredAccessoryID == nil { watchStartupAddress(address) }")
    code = once(code, "    private func log(_ message: String) {", """    private func log(_ message: String) {
        if hondaWiredAccessoryID != nil {
            NotificationCenter.default.post(name: Notification.Name("hondaplay.wiredLog"), object: message)
        }""")
    code = once(code, "    private func updateCarLifeStatus(_ message: String) {", """    private func updateCarLifeStatus(_ message: String) {
        if hondaWiredAccessoryID != nil {
            NotificationCenter.default.post(name: Notification.Name("hondaplay.wiredState"), object: message)
        }""")
    code = once(code, '        if Bundle.main.bundleIdentifier == "local.lok.hondaplay" { return }', '        if Bundle.main.object(forInfoDictionaryKey: "HondaPlayExperimental") as? Bool == true { return }')
    code += '''
extension ReceiverViewController {
    func hondaStartWiredCarPlay(accessoryID: Int) -> String? {
        guard identity != nil else { return "认证资源尚未就绪，请稍等后重试" }
        if running || waitingForNetwork { stop() }
        hondaWiredAccessoryID = accessoryID
        headUnitOutput.selectedSegmentIndex = HeadUnitOutput.carLife.menuIndex
        modeControl.selectedSegmentIndex = 1
        modeChanged()
        log("有线实验：CarPlay 本机回环 127.0.0.1；车机输出走 EA USB；未请求加入 Wi-Fi")
        toggleReceiver()
        if !running { hondaWiredAccessoryID = nil; return statusLabel.text ?? "启动失败" }
        return nil
    }
    func hondaStopWiredCarPlay() {
        guard hondaWiredAccessoryID != nil else { return }
        if running || waitingForNetwork { stop() }
        hondaWiredAccessoryID = nil
    }
}
'''
    p.write_text(code, encoding="utf-8")
