// Unofficial integration, modified 2026-12-02. Synthetic keys only.
import XCTest
import Foundation
import TDSCarKitCore
import NinebotDashCore

final class FusionInteroperabilityTests: XCTestCase {
    func testJPEGWaitsForFreshMatchedHeartbeatAndRejectsReplay() {
        var gate = FusionJPEGHeartbeatGate()
        XCTAssertFalse(gate.canSend(at: 10))
        XCTAssertFalse(gate.accept(sentAt: nil, now: 10))
        XCTAssertFalse(gate.accept(sentAt: 2, now: 10))
        XCTAssertTrue(gate.accept(sentAt: 9, now: 10))
        XCTAssertTrue(gate.canSend(at: 12.9))
        XCTAssertFalse(gate.canSend(at: 13))
        XCTAssertFalse(gate.accept(sentAt: 9, now: 10.1))
        XCTAssertFalse(gate.accept(sentAt: 8.9, now: 10.1))
        XCTAssertFalse(gate.accept(sentAt: 15, now: 14))
        XCTAssertFalse(gate.accept(sentAt: .nan, now: 14))
        gate.reset()
        XCTAssertFalse(gate.canSend(at: 10))
        XCTAssertTrue(gate.accept(sentAt: 1, now: 1.2))
    }

    func testBLENameDerivationMatchesAcrossBothApps() throws {
        for name in ["NINEBOT12345678", "Ninebot-Long-Display-Abc"] {
            let carplay = V2Crypto()
            carplay.resetSerial()
            try carplay.setKey(Data(name.utf8.suffix(16)), nil)
            let dash = NinebotV2SessionCipher()
            dash.configurePreComm(bleName: name)
            let plain = try VehicleBLEFrame(src: 0x3e, dst: 0x04, command: 0x5b, index: 0).encode()
            XCTAssertEqual(try carplay.encrypt(plain), try dash.encryptPreComm().wire)
        }
    }

    func testConfirmedKeyAuthenticatesAndStartsSameProjectionProtocol() throws {
        let auth = Data((0..<16).map { UInt8($0 + 40) })
        let serial = Data("NINEBOT12345678".utf8)
        for length in [16, 32] {
            let key = Data((0..<length).map { UInt8($0 + 1) })
            let carplay = V2Crypto()
            try carplay.setAuthParam(auth)
            try carplay.setKey(key, auth)
            carplay.startSerial()
            let dash = NinebotV2SessionCipher()
            try dash.activateAuthSession(bleKey: key, authParam: auth)
            let plain = try VehicleBLEFrame(src: 0x3e, dst: 0x04, command: 0x5d, index: 0, payload: serial).encode()
            XCTAssertEqual(try carplay.encrypt(plain), try dash.encryptAuth(vehicleSN: serial).wire)

            for command: NinebotTFTProjectionCommand in [.start(.simpleNavi), .keepaliveReply, .stop, .exitAck] {
                let frame = try VehicleBLEFrame(src: 0x3e, dst: 0x23, command: 0x71,
                    index: command.indexByte, payload: Data(command.payloadBytes)).encode()
                XCTAssertEqual(try carplay.encrypt(frame), try dash.encryptTFTProjectionCommand(command: command).wire)
            }
            let reply = try dash.encryptMockVehicleAuthResponse(counter: 12)
            let expected = try VehicleBLEFrame(src: 0x04, dst: 0x3e, command: 0x5d, index: 1).encode()
            XCTAssertEqual(try carplay.decrypt(reply), expected)
            XCTAssertThrowsError(try carplay.decrypt(reply), "Replayed authentication response must be rejected")
        }
    }
}
