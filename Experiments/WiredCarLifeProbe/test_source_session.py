"""Exercise the shipping requestSession body, not a reimplemented descriptor builder."""
import argparse
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run(source):
    actual = (source / "App/SameDeviceProbe.swift").read_text(encoding="utf-8")
    start = actual.index("    private func requestSession(")
    end = actual.index("    private func stage(", start)
    method = actual[start:end].replace("private func requestSession", "func requestSession")
    # UIKit/CoreAccessories are not available in the macOS test target. Only the
    # configuration boundary is substituted; the production method body is exact.
    method = method.replace("_ configuration: ReceiverConfiguration", "_ configuration: SourceConfiguration")
    tests = r'''
import XCTest
@testable import TDSCarKitCore

private struct SourceConfiguration {
    var hondaWiredAccessoryID: Int? = 123
    var ssid = "Test Network"
    var password = "test-passphrase"
    var wifiChannel: UInt8 = 44
    var address = "192.168.43.221"
    var port: UInt16 = 7000
    var deviceID = "02:03:04:05:06:07"
}
private final class SourceUnderTest {
    var message: IAP2Message?
    var logs: [String] = []
    lazy var onLog: ((String) -> Void)? = { [weak self] in self?.logs.append($0) }
    func send(_ message: IAP2Message) throws { self.message = message }
__METHOD__
}

final class HondaSourceSessionTests: XCTestCase {
    func testWiredSourceIncludesSavedNetworkAndPhoneAddress() throws {
        let source = SourceUnderTest()
        let config = SourceConfiguration()
        try source.requestSession(config)
        let message = try IAP2Message.parse(XCTUnwrap(source.message).encoded())
        XCTAssertEqual(message.id, 0x4301)
        let wifi = try IAP2Parameter.parse(XCTUnwrap(message.parameters.first { $0.id == 1 }).value)
        XCTAssertEqual(wifi.first { $0.id == 0 }?.value, Data((config.ssid + "\0").utf8))
        XCTAssertEqual(wifi.first { $0.id == 1 }?.value, Data((config.password + "\0").utf8))
        XCTAssertEqual(wifi.first { $0.id == 2 }?.value, Data([44]))
        XCTAssertEqual(wifi.first { $0.id == 3 }?.value, Data((config.address + "\0").utf8))
        XCTAssertEqual(wifi.first { $0.id == 4 }?.value, Data([2]))
        XCTAssertEqual(message.parameters.first { $0.id == 2 }?.value, Data([0, 0, 0x1b, 0x58]))
        XCTAssertFalse(source.logs.isEmpty)
        XCTAssertFalse(source.logs.joined().contains(config.password))
        XCTAssertFalse(source.logs.joined().contains(config.ssid))
    }
    func testOpenNetworkStillHasDescriptor() throws {
        let source = SourceUnderTest()
        var config = SourceConfiguration(); config.password = ""
        try source.requestSession(config)
        let wifi = try IAP2Parameter.parse(XCTUnwrap(source.message?.parameters.first { $0.id == 1 }).value)
        XCTAssertEqual(wifi.first { $0.id == 4 }?.value, Data([0]))
    }
    func testInvalidNetworkDoesNotSendSessionRequest() {
        let source = SourceUnderTest()
        var config = SourceConfiguration(); config.ssid = ""
        XCTAssertThrowsError(try source.requestSession(config))
        XCTAssertNil(source.message)
        config.ssid = "Test"; config.password = "short"
        XCTAssertThrowsError(try source.requestSession(config))
        XCTAssertNil(source.message)
    }
    func testWirelessSourceRetainsSameDescriptor() throws {
        let source = SourceUnderTest()
        var config = SourceConfiguration(); config.hondaWiredAccessoryID = nil
        try source.requestSession(config)
        XCTAssertNotNil(source.message?.parameters.first { $0.id == 1 })
    }
    func testWiredVideoChoicesHaveExactSizes() {
        XCTAssertEqual(HondaWiredVideoPreset.defaultPreset, .accordWide)
        XCTAssertEqual(HondaWiredVideoPreset.fullHD.width, 1920)
        XCTAssertEqual(HondaWiredVideoPreset.fullHD.height, 1080)
        XCTAssertEqual(HondaWiredVideoPreset.accordWide.width, 1920)
        XCTAssertEqual(HondaWiredVideoPreset.accordWide.height, 720)
        XCTAssertEqual(HondaWiredVideoPreset.hd.width, 1280)
        XCTAssertEqual(HondaWiredVideoPreset.hd.height, 720)
    }
}
'''.replace("__METHOD__", method)
    # Raw Python strings preserve backslashes; Swift needs its actual NUL escape.
    tests = tests.replace(r'"\\0"', r'"\0"')
    preset = (source / "App/HondaWiredVideoPreset.swift").read_text(encoding="utf-8")
    target = source / "Tests/TDSCarKitCoreTests/HondaSourceSessionTests.swift"
    target.write_text(preset + tests, encoding="utf-8")
    subprocess.run(["swift", "test", "--package-path", str(source), "--filter", "HondaSourceSessionTests"], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    run(parser.parse_args().source.resolve())
