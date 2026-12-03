// Unofficial integration, modified 2026-12-02. AGPL-3.0-only.
import Foundation

/// A matched recent reply, rather than an unsolicited/replayed packet, authorizes JPEG output.
public struct FusionJPEGHeartbeatGate {
    private var latestMatchedSendTime: Double?
    public init() {}
    public mutating func reset() { latestMatchedSendTime = nil }

    @discardableResult
    public mutating func accept(sentAt: Double?, now: Double) -> Bool {
        guard let sentAt, sentAt.isFinite, now.isFinite,
              now >= sentAt, now - sentAt < 4,
              latestMatchedSendTime.map({ sentAt > $0 }) ?? true else { return false }
        latestMatchedSendTime = sentAt
        return true
    }

    public func canSend(at now: Double) -> Bool {
        guard let sentAt = latestMatchedSendTime else { return false }
        return now.isFinite && now >= sentAt && now - sentAt < 4
    }
}
