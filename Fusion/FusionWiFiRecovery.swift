import Foundation

/// Keeps a recorded Wi-Fi loss until foreground code can recover the session.
/// A connected sample alone never cancels the user's stop in the current session.
public struct FusionWiFiRecovery {
    private var pendingLoss = false
    public init() {}

    public mutating func observePath(available: Bool) {
        if !available { pendingLoss = true }
    }

    public mutating func consumeIfReady(available: Bool, foreground: Bool,
                                       autoStartEnabled: Bool) -> Bool {
        guard autoStartEnabled else { pendingLoss = false; return false }
        guard pendingLoss, available, foreground else { return false }
        pendingLoss = false
        return true
    }
}
