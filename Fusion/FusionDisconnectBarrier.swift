import Foundation

/// Retains retiring connections until their transport reports a physical disconnect.
public struct FusionDisconnectBarrier<Peer: AnyObject> {
    private var retiring: [ObjectIdentifier: Peer] = [:]
    public init() {}

    public mutating func retain(_ peer: Peer, isDisconnected: (Peer) -> Bool) {
        if !isDisconnected(peer) {
            retiring[ObjectIdentifier(peer)] = peer
        }
    }

    public mutating func isReady(active: [Peer], isDisconnected: (Peer) -> Bool) -> Bool {
        retiring = retiring.filter { !isDisconnected($0.value) }
        return retiring.isEmpty && active.allSatisfy(isDisconnected)
    }
}
