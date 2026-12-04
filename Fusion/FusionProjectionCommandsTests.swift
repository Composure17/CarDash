import XCTest
@testable import TDSCarKitCore

final class FusionProjectionCommandsTests: XCTestCase {
    func testValidRoutesTranslateToTheUpstreamReceiver() {
        XCTAssertEqual(FusionProjectionCommand(url: URL(string: "cardash://start")!), .start)
        XCTAssertEqual(FusionProjectionCommand(url: URL(string: "CARDASH://STOP")!), .stop)
        XCTAssertEqual(FusionProjectionCommand.start.receiverURL.absoluteString, "carwithin://start")
    }

    func testUnexpectedRoutesCannotSwitchModesOrStartProjection() {
        for value in ["carwithin://start", "cardash://start/path", "cardash://start?x=1",
                      "cardash://stop#x", "cardash://user:pass@start", "cardash://start:80", "cardash://unknown"] {
            XCTAssertNil(FusionProjectionCommand(url: URL(string: value)!), value)
        }
    }

    @MainActor func testColdLaunchRetainsTheLatestUserCommand() async {
        let store = FusionProjectionRequestStore()
        store.request(.start)
        store.request(.stop)
        var received: [FusionProjectionCommand] = []
        store.connect { received.append($0); return true }
        XCTAssertEqual(received, [.stop])
        store.request(.start)
        XCTAssertEqual(received, [.stop, .start])
    }

    @MainActor func testUnavailableSceneDoesNotLoseAnIntent() async {
        let store = FusionProjectionRequestStore()
        store.connect { _ in false }
        store.request(.start)
        var received: [FusionProjectionCommand] = []
        store.connect { received.append($0); return true }
        XCTAssertEqual(received, [.start])
    }

    @MainActor func testDeliveredStopCannotReplayAnOlderPendingStart() async {
        let store = FusionProjectionRequestStore()
        var ready = false
        var received: [FusionProjectionCommand] = []
        store.connect { command in
            guard ready else { return false }
            received.append(command)
            return true
        }
        store.request(.start)
        ready = true
        store.request(.stop)
        store.connect { received.append($0); return true }
        XCTAssertEqual(received, [.stop])
    }
}
