"""Honda USB protocol-2 candidate, separate from the upstream Wi-Fi profiles.

Wire behavior checked against SadykovIV/Carlife_on_box NativeSessionProtocol,
NativePhoneVerification and NativeCompatibilityTest. No upstream files modified.
"""
from pathlib import Path
from integrate_usb import once


def integrate_v2(source):
    app = source / "App"
    p = app / "CarLifeOutput.swift"
    s = p.read_text(encoding="utf-8")
    s = once(s, "private enum Profile { case legacy, current", "private enum Profile { case legacy, current, hondaV2")
    s = once(s, "case 1: self = .legacy; case 3, 4:", "case 1: self = .legacy; case 2: self = .hondaV2; case 3, 4:")
    s = once(s, "    private var deviceSent = false, authAnswered = false, authAccepted = false", """    private var deviceSent = false, authAnswered = false, authAccepted = false
    private var hondaStatisticReplied = false
    private var hondaMinor: Int64 = 0""")
    s = once(s, '            try require(profile == nil, "unexpected_phase")\n            let payload = try proto()', '''            let payload = try proto()
            if profile == .hondaV2, payload.number(1) == 2, payload.number(2) == hondaMinor {
                log?("USB CarLife v2 repeated VERSION; keeping existing handshake")
                return
            }
            try require(profile == nil, "unexpected_phase")''')
    s = once(s, "            profile = selected", '''            try require(major != 2 || peer == "Honda USB", "v2_requires_usb_candidate")
            profile = selected
            hondaMinor = payload.number(2) ?? 0''')
    s = once(s, 'selected == .legacy ? CWL("3.x 车机") : CWL("4.x 车机")',
             'selected == .hondaV2 ? "USB 协议 2（实验）" : (selected == .legacy ? CWL("3.x 车机") : CWL("4.x 车机"))')
    s = once(s, "            send(1, 65538, CarLifeProtoWriter().number(1, 1).number(2, major).data)", '''            if selected == .hondaV2 {
                log?("USB CarLife protocol 2.\\(hondaMinor); experimental Honda v2 handshake")
                send(1, 65538, CarLifeProtoWriter().number(1, 1).data)
                send(1, 65563) // reference native-MD startup sequence: 0x1001b
                send(1, 65560) // reference native-MD startup sequence: 0x10018
                sendDevice()  // do not wait for HU_INFO or STATISTIC_INFO
            } else {
                send(1, 65538, CarLifeProtoWriter().number(1, 1).number(2, major).data)
            }''')
    s = once(s, "        case 98343, 98307:\n            sendDevice()", '''        case 98343, 98307:
            sendDevice()
            if profile == .hondaV2, message.id == 98343, !hondaStatisticReplied {
                send(1, 65611, CarLifeProtoWriter().number(1, 1).data)
                hondaStatisticReplied = true
                var modules = CarLifeProtoWriter().number(1, 7)
                for id in [1, 2, 3, 4, 6, 8, 9] {
                    modules = modules.bytes(2, CarLifeProtoWriter().number(1, Int64(id)).number(2, 0).data)
                }
                send(1, 65574, modules.data)
                log?("USB v2 STATISTIC_INFO acknowledged; MD accepts HU; phone challenge remains separate")
            }''')
    s = once(s, '            try require(authAnswered, "unexpected_phase")', '            try require(authAnswered || profile == .hondaV2, "unexpected_phase")')
    s = once(s, "            authAnswered = true", """            authAnswered = true
            if profile == .hondaV2 { authAccepted = false; authenticated = false }""")
    s = once(s, '            authAccepted = true\n            send(1, 65611, CarLifeProtoWriter().number(1, 1).data)', '''            authAccepted = true
            if profile == .hondaV2 {
                established(reason: authAnswered ? "v2 phone verification accepted by HU" : "v2 positive HU result; no phone challenge observed")
            } else { send(1, 65611, CarLifeProtoWriter().number(1, 1).data) }''')
    s = once(s, '            let flags: [(String, Int64)] =', '''            if profile == .hondaV2 { return } // do not advertise the Wi-Fi CONNECT_TYPE=5 on iOS USB
            let flags: [(String, Int64)] =''')
    s = once(s, "            if !authenticated, profile == .legacy {", """            if profile == .hondaV2, !authenticated {
                try require(!authAnswered || authAccepted, "v2_phone_verification_pending")
                established(reason: "v2 HU requested video; no pending phone verification")
            }
            if !authenticated, profile == .legacy {""")
    s = once(s, '.text(1, "Android").text(4, Self.brand)', '.text(1, profile == .hondaV2 ? "iOS" : "Android").text(4, Self.brand)')
    s = once(s, "            case .current:\n                units = parameterSets + picture", "            case .current, .hondaV2:\n                units = parameterSets + picture")
    s = once(s, "        case 98389:", '''        case 98315 where profile == .hondaV2:
            requestKeyframe("USB v2 HU video reset")
        case 98316 where profile == .hondaV2:
            let requested = Int(try proto().number(1) ?? 0)
            fps = requested > 0 ? min(requested, maxFPS) : maxFPS
            send(1, 65549, CarLifeProtoWriter().number(1, Int64(fps)).data)
        case 98389:''')
    s = once(s, '        let text = "CARLIFE" + brand + model + sdk + challenge.dropFirst(4)\n        return Insecure.MD5.hash(data: Data(text.utf8)).map { String(format: "%02x", $0) }.joined()', '''        let nonce = challenge.dropFirst(4).split(separator: ";", omittingEmptySubsequences: false).first.map(String.init) ?? ""
        try require(!nonce.isEmpty, "unsupported_auth_challenge")
        let text = "CARLIFE" + brand + model + sdk + nonce
        // Baidu's JNI checksum uses modified UTF-8 over UTF-16 code units.
        var bytes = Data()
        for code in text.utf16 {
            if code > 0 && code < 128 { bytes.append(UInt8(code)) }
            else if code < 2048 {
                bytes.append(UInt8(0xc0 | (code >> 6))); bytes.append(UInt8(0x80 | (code & 63)))
            } else {
                bytes.append(UInt8(0xe0 | (code >> 12))); bytes.append(UInt8(0x80 | ((code >> 6) & 63))); bytes.append(UInt8(0x80 | (code & 63)))
            }
        }
        return Insecure.MD5.hash(data: bytes).map { String(format: "%02x", $0) }.joined()''')
    p.write_text(s, encoding="utf-8")

    p = app / "SameDeviceProbe.swift"
    s = p.read_text(encoding="utf-8")
    old = 'self.finish(CWL("未收到 CarPlay 控制连接，请检查 Wi-Fi 名称和密码后重试。兼容信道通常可保持默认值。"))'
    s = once(s, old, '''if configuration.hondaWiredAccessoryID != nil {
                        self.finish("有线画面源尚未建立 CarPlay 控制连接；请求地址：\\(configuration.address)。USB CarLife 握手需单独查看日志，不能据此判断 Wi-Fi 密码错误。")
                    } else { ''' + old + ' }')
    p.write_text(s, encoding="utf-8")

    p = app / "ReceiverViewController.swift"
    s = p.read_text(encoding="utf-8")
    s = once(s, '        if hondaWiredAccessoryID != nil { return "127.0.0.1" }', '''        if hondaWiredAccessoryID != nil {
            let preferred = ReceiverConfiguration.wifiIPv4Address()
            let available = ReceiverConfiguration.localIPv4Addresses().filter {
                !$0.hasPrefix("127.") && !$0.hasPrefix("169.254.") && !$0.hasPrefix("0.")
            }
            return preferred ?? available.first ?? "127.0.0.1"
        }''')
    s = s.replace('CarPlay 本机回环 127.0.0.1；车机输出走 EA USB；未请求加入 Wi-Fi', 'CarPlay 画面源尝试手机实际网络地址；车机数据走 EA USB；不请求加入车机 Wi-Fi')
    s = once(s, "            var config = ReceiverConfiguration(name: nameField.text", '''            if hondaWiredAccessoryID != nil {
                log("有线 CarPlay 画面源地址：\\(address)；若没有控制连接，需继续验证 iOS 启动条件")
            }
            var config = ReceiverConfiguration(name: nameField.text''')
    p.write_text(s, encoding="utf-8")
