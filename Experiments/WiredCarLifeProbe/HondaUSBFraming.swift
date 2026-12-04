// SPDX-License-Identifier: AGPL-3.0-only
// USB multiplexing follows OpenXPlay-Stream CarlifeFraming.kt (AGPL-3.0-only).
import Foundation

enum HondaUSBError: Error, LocalizedError {
    case invalid(String)
    var errorDescription: String? { if case .invalid(let code) = self { return code }; return nil }
}

struct HondaUSBFrame: Equatable {
    let channel: Int
    let id: UInt32
    let inner: Data
}

enum HondaUSBFraming {
    // The existing CarWithin inbound parser also limits payloads to 4 MiB.
    static let maximumPayload = 4 * 1024 * 1024
    static func headerSize(_ channel: Int) throws -> Int {
        guard (1...7).contains(channel) else { throw HondaUSBError.invalid("usb_invalid_channel") }
        return channel == 1 || channel == 6 ? 8 : 12
    }
    static func u32(_ bytes: [UInt8], _ offset: Int) -> UInt32 {
        UInt32(bytes[offset]) << 24 | UInt32(bytes[offset + 1]) << 16 |
        UInt32(bytes[offset + 2]) << 8 | UInt32(bytes[offset + 3])
    }
    static func be(_ value: UInt32) -> Data {
        Data([UInt8(truncatingIfNeeded: value >> 24), UInt8(truncatingIfNeeded: value >> 16),
              UInt8(truncatingIfNeeded: value >> 8), UInt8(truncatingIfNeeded: value)])
    }
    private static func metadata(_ bytes: [UInt8], channel: Int) throws -> (Int, UInt32) {
        let size = try headerSize(channel)
        let count = size == 8 ? Int(bytes[0]) << 8 | Int(bytes[1]) : Int(u32(bytes, 0))
        guard count <= maximumPayload else { throw HondaUSBError.invalid("usb_payload_too_large") }
        return (count, u32(bytes, size - 4))
    }
    static func wrap(_ inner: Data, channel: Int) throws -> Data {
        let size = try headerSize(channel)
        guard inner.count >= size else { throw HondaUSBError.invalid("usb_inner_header_truncated") }
        let (count, _) = try metadata(Array(inner.prefix(size)), channel: channel)
        guard inner.count == size + count else { throw HondaUSBError.invalid("usb_inner_length_mismatch") }
        return be(UInt32(channel)) + be(UInt32(inner.count)) + inner
    }
    static func take(from buffer: inout Data) throws -> HondaUSBFrame? {
        guard buffer.count >= 8 else { return nil }
        let outer = Array(buffer.prefix(8))
        let channel = Int(u32(outer, 0)), total = Int(u32(outer, 4))
        let size = try headerSize(channel)
        guard total >= size, total <= maximumPayload + size else { throw HondaUSBError.invalid("usb_outer_length_invalid") }
        guard buffer.count >= 8 + size else { return nil }
        let innerHeader = Array(buffer.dropFirst(8).prefix(size))
        let (count, id) = try metadata(innerHeader, channel: channel)
        guard total == size + count else { throw HondaUSBError.invalid("usb_length_mismatch") }
        guard buffer.count >= 8 + total else { return nil }
        let inner = Data(buffer.dropFirst(8).prefix(total))
        buffer.removeFirst(8 + total)
        return HondaUSBFrame(channel: channel, id: id, inner: inner)
    }
}

/// Serial byte queue: preserves whole multiplexed frames across partial EA writes.
/// Callers own the run loop; no stream/USB dependency, so boundary behavior is testable.
struct HondaUSBWriteBuffer {
    let limit: Int
    private var chunks: [Data] = []
    private var head = 0
    private var offset = 0
    private(set) var pendingBytes = 0
    var isEmpty: Bool { head == chunks.count }
    init(limit: Int = 8 * 1024 * 1024) { self.limit = limit }
    mutating func append(_ data: Data) throws {
        guard !data.isEmpty, data.count <= limit - pendingBytes else {
            throw HondaUSBError.invalid("usb_write_backlog_limit")
        }
        chunks.append(data); pendingBytes += data.count
    }
    func next(maximum: Int = 16_384) -> Data? {
        guard !isEmpty else { return nil }
        return Data(chunks[head].dropFirst(offset).prefix(maximum))
    }
    /// Returns true when the current frame finished, allowing exactly one completion.
    mutating func consume(_ count: Int) throws -> Bool {
        guard !isEmpty, count > 0, count <= chunks[head].count - offset else {
            throw HondaUSBError.invalid("usb_invalid_write_progress")
        }
        pendingBytes -= count; offset += count
        guard offset == chunks[head].count else { return false }
        head += 1; offset = 0
        if head == chunks.count { chunks.removeAll(keepingCapacity: true); head = 0 }
        else if head > 32, head * 2 >= chunks.count { chunks.removeFirst(head); head = 0 }
        return true
    }
    mutating func removeAll() { chunks.removeAll(); head = 0; offset = 0; pendingBytes = 0 }
}
