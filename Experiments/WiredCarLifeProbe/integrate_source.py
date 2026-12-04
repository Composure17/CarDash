"""Restore the proven same-device start descriptor while retaining USB CarLife output."""
from integrate_usb import once


def integrate_source(source):
    app = source / "App"
    p = app / "SameDeviceProbe.swift"
    s = p.read_text(encoding="utf-8")
    s = once(s, """        let wifi: AccessoryMessages.WiFi? = configuration.hondaWiredAccessoryID == nil
            ? try AccessoryMessages.WiFi(ssid: configuration.ssid, password: configuration.password, channel: configuration.wifiChannel) : nil""",
             "        let wifi = try AccessoryMessages.WiFi(ssid: configuration.ssid, password: configuration.password, channel: configuration.wifiChannel)")
    s = once(s, "    private func requestSession(_ configuration: ReceiverConfiguration) throws {", """    private func requestSession(_ configuration: ReceiverConfiguration) throws {
        if configuration.hondaWiredAccessoryID != nil {
            onLog?("有线画面源：发送完整 iAP2 Wi-Fi 参数组；沿用已保存网络，凭据不写入日志")
        }""")
    p.write_text(s, encoding="utf-8")

    p = app / "ReceiverViewController.swift"
    s = p.read_text(encoding="utf-8")
    s = once(s, "    private var needsNetworkDetails: Bool { hondaWiredAccessoryID == nil && (modeControl.selectedSegmentIndex != 0 || bluetoothSetupSwitch.isOn) }", """    private var hondaWiredVideoPreset = HondaWiredVideoPreset.defaultPreset
    private var needsNetworkDetails: Bool { modeControl.selectedSegmentIndex != 0 || bluetoothSetupSwitch.isOn }""")
    s = once(s, '        if hondaWiredAccessoryID != nil { config.ssid = ""; config.password = "" }', '')
    s = once(s, "    private func planDisplay(for screen: CarScreen?) -> DisplayPlan {", """    private func planDisplay(for screen: CarScreen?) -> DisplayPlan {
        if hondaWiredAccessoryID != nil {
            let size = hondaWiredVideoPreset
            let icon = ReceiverConfiguration.iconSizes[max(0, iconSizeControl.selectedSegmentIndex)].widthMM
            return DisplayPlan(width: size.width, height: size.height, fps: 30, codec: .h264, iconWidthMM: icon)
        }""")
    s = once(s, "func hondaStartWiredCarPlay(accessoryID: Int) -> String? {", "func hondaStartWiredCarPlay(accessoryID: Int, videoPreset: Int) -> String? {")
    s = once(s, "        hondaWiredAccessoryID = accessoryID", """        hondaWiredVideoPreset = HondaWiredVideoPreset(rawValue: videoPreset) ?? .defaultPreset
        hondaWiredAccessoryID = accessoryID""")
    s = once(s, "车机数据走 EA USB；不请求加入车机 Wi-Fi", "车机数据走 EA USB；内部 CarPlay 恢复完整网络启动参数")
    # Publish terminal source state so a timeout does not leave the only Start button disabled.
    s = once(s, """        sameDevice.onFinished = { [weak self] message in
            self?.stop()
            self?.statusLabel.text = message
        }""", """        sameDevice.onFinished = { [weak self] message in
            let wired = self?.hondaWiredAccessoryID != nil
            self?.stop()
            self?.statusLabel.text = message
            if wired {
                self?.hondaWiredAccessoryID = nil
                NotificationCenter.default.post(name: Notification.Name("hondaplay.wiredFinished"), object: message)
            }
        }""")
    p.write_text(s, encoding="utf-8")
