// Unofficial integration, modified 2026-12-02. Combined work: AGPL-3.0-only.
import Foundation
import Combine
import NinebotDashCore

/// One garage and one confirmed key store serve both projection modes.
@MainActor
final class FusionSession: ObservableObject {
    static let shared = FusionSession()
    let vehicle = NinebotVehicleConnection()
    // Only the visible theme tab may apply NinebotDash's per-panel window style.
    var themeModeActive = false
    private let metadataKey = "fusion.vehicle.serials.v1"
    @Published private(set) var credentialStatus = "请先在「连接车辆」完成绑定"

    private init() {
        vehicle.onAuthenticated = { [weak self] selection, serial in
            guard let self,
                  let sn = String(data: serial, encoding: .ascii)?
                    .trimmingCharacters(in: CharacterSet(charactersIn: "\0").union(.whitespacesAndNewlines)),
                  sn.count >= 4 else { return }
            // Serial numbers are metadata; secret key material stays in the original Keychain record.
            var serials = UserDefaults.standard.dictionary(forKey: self.metadataKey) as? [String: String] ?? [:]
            serials[selection.id.uuidString] = sn
            UserDefaults.standard.set(serials, forKey: self.metadataKey)
            self.credentialStatus = "配对凭证已就绪，可供两种模式共用"
        }
    }

    func selectedCredentials() throws -> NinebotBLECredentials? {
        guard let selection = vehicle.garage.selected else { return nil }
        let serials = UserDefaults.standard.dictionary(forKey: metadataKey) as? [String: String] ?? [:]
        guard let serial = serials[selection.id.uuidString],
              let key = try NinebotVehicleKeyStore().load(for: selection.id).confirmedKey else {
            credentialStatus = "尚缺车辆认证信息，请在「连接车辆」认证一次已配对车辆"
            return nil
        }
        let credentials = NinebotBLECredentials(
            sn: serial, bleKeyHex: key.map { String(format: "%02x", $0) }.joined(),
            preferredPeripheralID: selection.id.uuidString,
            preferredDeviceName: selection.name
        )
        guard credentials.isConfigured else { return nil }
        credentialStatus = "已使用所选车辆的已确认凭证"
        return credentials
    }

    func releaseVehicle() async -> Bool {
        vehicle.stopScan()
        vehicle.cancelPairing()
        vehicle.stopProjection()
        let deadline = ProcessInfo.processInfo.systemUptime + 5
        while !vehicle.fullyDisconnectedForFusion {
            guard ProcessInfo.processInfo.systemUptime < deadline else { return false }
            try? await Task.sleep(nanoseconds: 50_000_000)
        }
        return true
    }
}
