import Foundation

public enum FusionProjectionCommand: String {
    case start, stop

    public init?(url: URL) {
        guard url.scheme?.lowercased() == "cardash", url.path.isEmpty,
              url.query == nil, url.fragment == nil, url.user == nil,
              url.password == nil, url.port == nil,
              let host = url.host?.lowercased(), let command = Self(rawValue: host) else { return nil }
        self = command
    }

    public var receiverURL: URL { URL(string: "carwithin://" + rawValue)! }
    public var fusionURL: URL { URL(string: "cardash://" + rawValue)! }
}

/// Preserves an intent arriving before the app's Scene/root controller exists.
@MainActor
public final class FusionProjectionRequestStore {
    public static let shared = FusionProjectionRequestStore()
    private var pending: FusionProjectionCommand?
    private var handler: ((FusionProjectionCommand) -> Bool)?
    public init() {}

    public func request(_ command: FusionProjectionCommand) {
        pending = handler?(command) == true ? nil : command
    }

    public func connect(_ handler: @escaping (FusionProjectionCommand) -> Bool) {
        self.handler = handler
        if let command = pending { pending = nil; request(command) }
    }
}
