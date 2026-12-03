import Foundation

final class Peer {
    var disconnected = false
}

var barrier = FusionDisconnectBarrier<Peer>()
var active: Peer? = Peer()
let retired = active!
barrier.retain(retired, isDisconnected: { $0.disconnected })
active = nil
precondition(!barrier.isReady(active: [], isDisconnected: { $0.disconnected }))
retired.disconnected = true
precondition(barrier.isReady(active: [], isDisconnected: { $0.disconnected }))
let accessory = Peer()
precondition(!barrier.isReady(active: [accessory], isDisconnected: { $0.disconnected }))
accessory.disconnected = true
precondition(barrier.isReady(active: [accessory], isDisconnected: { $0.disconnected }))
print("Fusion disconnect barrier: 4 checks passed")
