import Foundation

struct HondaWiFiBinding: Codable, Equatable {
    var ssid: String?
    var networkKey: String

    func matches(_ current: HondaWiFiBinding) -> Bool {
        // A known different SSID must never match just because both routers use 192.168.1.x.
        if let expected = ssid, !expected.isEmpty,
           let actual = current.ssid, !actual.isEmpty { return expected == actual }
        return networkKey == current.networkKey
    }

    static func networkKey(address: String, mask: String) -> String? {
        func octets(_ value: String) -> [UInt8]? {
            let fields = value.split(separator: ".", omittingEmptySubsequences: false)
            guard fields.count == 4 else { return nil }
            let bytes = fields.compactMap { UInt8($0) }
            return bytes.count == 4 ? bytes : nil
        }
        guard let ip = octets(address), let maskBytes = octets(mask) else { return nil }
        let network = zip(ip, maskBytes).map { String($0.0 & $0.1) }.joined(separator: ".")
        return network + "/" + mask
    }
}

struct HondaAutoConnectPolicy {
    private var observedNetwork: String?
    private var attempted = false
    private var suppressed = false

    mutating func reset() { observedNetwork = nil; attempted = false; suppressed = false }
    mutating func userStopped() { suppressed = true }

    mutating func shouldStart(binding: HondaWiFiBinding?, current: HondaWiFiBinding?,
                              enabled: Bool, active: Bool, running: Bool, ready: Bool) -> Bool {
        guard let binding, let current, binding.matches(current) else { reset(); return false }
        if observedNetwork != current.networkKey {
            observedNetwork = current.networkKey; attempted = false; suppressed = false
        }
        guard enabled, active, ready, !running, !attempted, !suppressed else { return false }
        attempted = true
        return true
    }
}
