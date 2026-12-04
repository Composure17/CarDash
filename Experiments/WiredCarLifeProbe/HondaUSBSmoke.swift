import Foundation

@main struct HondaUSBSmoke {
    static var checks = 0
    static func check(_ condition: Bool, _ name: String) {
        checks += 1
        if !condition { fatalError("USB test failed: " + name) }
    }
    static func rejects(_ name: String, _ operation: () throws -> Void) {
        do { try operation(); check(false, name) } catch { check(true, name) }
    }
    static func main() throws {
        // Golden bytes: channel 1, 12 inner bytes, HU protocol version 98305, protobuf major=1/minor=0.
        let golden = Data([0,0,0,1, 0,0,0,12, 0,4,0,0, 0,1,128,1, 8,1,16,0])
        let command = Data([0,4,0,0, 0,1,128,1, 8,1,16,0])
        check(try HondaUSBFraming.wrap(command, channel: 1) == golden, "golden big endian framing")
        for split in 0..<golden.count {
            var buffer = Data(golden.prefix(split))
            let before = buffer
            check(try HondaUSBFraming.take(from: &buffer) == nil && buffer == before, "fragment does not consume: \(split)")
            buffer.append(golden.dropFirst(split))
            let frame = try HondaUSBFraming.take(from: &buffer)
            check(frame?.channel == 1 && frame?.id == 98305 && frame?.inner == command && buffer.isEmpty, "fragment reassembly: \(split)")
        }
        // One byte at a time with a non-zero Data.startIndex after removing a previous frame.
        var stream = golden
        _ = try HondaUSBFraming.take(from: &stream)
        for byte in golden { stream.append(byte) }
        check(try HondaUSBFraming.take(from: &stream)?.id == 98305, "Data slice indexing")
        var all = Data()
        for channel in 1...7 {
            let short = channel == 1 || channel == 6
            let inner = (short ? Data([0,0,0,0]) : Data(repeating: 0, count: 8)) + HondaUSBFraming.be(UInt32(100 + channel))
            all.append(try HondaUSBFraming.wrap(inner, channel: channel))
        }
        for channel in 1...7 {
            let f = try HondaUSBFraming.take(from: &all)
            check(f?.channel == channel && f?.id == UInt32(100 + channel), "concatenated channel \(channel)")
        }
        check(all.isEmpty, "concatenated fully consumed")
        for bad in [UInt32(0), 8, UInt32.max] {
            rejects("invalid channel \(bad)") {
                var b = HondaUSBFraming.be(bad) + HondaUSBFraming.be(8)
                _ = try HondaUSBFraming.take(from: &b)
            }
        }
        rejects("outer underflow rejected before body allocation") {
            var b = HondaUSBFraming.be(2) + HondaUSBFraming.be(1)
            _ = try HondaUSBFraming.take(from: &b)
        }
        rejects("huge outer rejected before body allocation") {
            var b = HondaUSBFraming.be(2) + HondaUSBFraming.be(UInt32.max)
            _ = try HondaUSBFraming.take(from: &b)
        }
        rejects("inner outer mismatch") {
            var b = golden; b[7] = 13; _ = try HondaUSBFraming.take(from: &b)
        }
        rejects("huge inner rejected before payload allocation") {
            var b = HondaUSBFraming.be(2) + HondaUSBFraming.be(12) + HondaUSBFraming.be(UInt32.max) + Data(repeating: 0, count: 8)
            _ = try HondaUSBFraming.take(from: &b)
        }
        rejects("outbound wrong length") { _ = try HondaUSBFraming.wrap(Data([0,1,0,0,0,0,0,1]), channel: 1) }
        var q = HondaUSBWriteBuffer(limit: 100)
        try q.append(golden); try q.append(Data([90,91,92]))
        var emitted = Data(), completions = 0
        while let piece = q.next(maximum: 3) {
            let n = min(2, piece.count) // deliberately shorter than offered write
            emitted.append(piece.prefix(n)); if try q.consume(n) { completions += 1 }
        }
        check(emitted == golden + Data([90,91,92]), "partial writes preserve bytes and frame order")
        check(completions == 2 && q.pendingBytes == 0 && q.isEmpty, "exact completion and pending accounting")
        try q.append(Data(repeating: 1, count: 99))
        rejects("bounded outbound backlog") { try q.append(Data([1,2])) }
        check(q.pendingBytes == 99, "overflow retains previous queue")
        rejects("zero progress not a completion") { _ = try q.consume(0) }
        rejects("too much progress") { _ = try q.consume(100) }
        q.removeAll(); check(q.isEmpty && q.pendingBytes == 0, "stop resets queue")
        for _ in 0..<100 {
            try q.append(Data([1,2,3])); check(try q.consume(3), "reuse after drain")
        }
        print("Honda USB framing and partial-write checks passed: \(checks)")
    }
}
