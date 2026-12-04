"""Compile and exercise the actual patched Swift session with an in-memory USB writer."""
import argparse
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run(source, output):
    output.mkdir(parents=True, exist_ok=True)
    actual = (source / "App/CarLifeOutput.swift").read_text(encoding="utf-8")
    actual = actual[actual.index("// MARK: - Transport link"):]
    actual = actual[:actual.index("// USB adapter:")]
    harness = '''import Foundation
import Network
import CryptoKit
import CommonCrypto
import Security
import Darwin
func CWL(_ text: String, _ values: [String] = []) -> String { text }
struct TouchPoint { let id: Int; let x: Double; let y: Double }
enum CarPlayControl { case home, back, knobPrevious, knobNext, select, playPause, next, previous, siri }
enum VideoCodec { case h264; func nalType(_ data: Data) -> Int { Int((data.first ?? 0) & 31) } }
'''
    harness += actual + (HERE / "HondaV2SessionSmoke.swift.inc").read_text(encoding="utf-8")
    swift = output / "SessionUnderTest.swift"
    swift.write_text(harness, encoding="utf-8")
    subprocess.run(["swiftc", "-parse-as-library", str(source / "App/HondaUSBFraming.swift"), str(swift), "-o", str(output / "v2-session")], check=True)
    subprocess.run([str(output / "v2-session")], check=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    run(a.source, a.output)
