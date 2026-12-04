import XCTest
@testable import TDSCarKitCore

final class FusionWiFiRecoveryTests: XCTestCase {
    func testLossWhileBackgroundedIsRememberedUntilForegroundReturn() {
        var state = FusionWiFiRecovery()
        state.observePath(available: false)
        XCTAssertFalse(state.consumeIfReady(available: false, foreground: false, autoStartEnabled: true))
        state.observePath(available: true)
        XCTAssertFalse(state.consumeIfReady(available: true, foreground: false, autoStartEnabled: true))
        XCTAssertTrue(state.consumeIfReady(available: true, foreground: true, autoStartEnabled: true))
        XCTAssertFalse(state.consumeIfReady(available: true, foreground: true, autoStartEnabled: true))
    }

    func testConnectedSamplesNeverUndoAStopInTheSameWiFiSession() {
        var state = FusionWiFiRecovery()
        for _ in 0..<3 {
            state.observePath(available: true)
            XCTAssertFalse(state.consumeIfReady(available: true, foreground: true, autoStartEnabled: true))
        }
    }

    func testDisablingAutoStartDiscardsPendingRecovery() {
        var state = FusionWiFiRecovery()
        state.observePath(available: false)
        XCTAssertFalse(state.consumeIfReady(available: true, foreground: true, autoStartEnabled: false))
        XCTAssertFalse(state.consumeIfReady(available: true, foreground: true, autoStartEnabled: true))
    }
}
