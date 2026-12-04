import Foundation

@main
struct HondaPolicySmoke {
    static func main() {
        func require(_ value: Bool, _ message: String) { if !value { fatalError(message) } }
        let saved = HondaWiFiBinding(ssid: "Honda-Test", networkKey: "192.168.10.0/255.255.255.0")
        let other = HondaWiFiBinding(ssid: "Other", networkKey: saved.networkKey)
        require(!saved.matches(other), "Different SSID on same subnet must not match")
        require(saved.matches(HondaWiFiBinding(ssid: nil, networkKey: saved.networkKey)), "Subnet fallback")
        require(!saved.matches(HondaWiFiBinding(ssid: nil, networkKey: "192.168.11.0/255.255.255.0")), "Wrong subnet")
        require(saved.matches(HondaWiFiBinding(ssid: saved.ssid, networkKey: "10.1.0.0/255.255.0.0")), "SSID match after DHCP subnet change")
        require(HondaWiFiBinding.networkKey(address: "192.168.10.42", mask: "255.255.255.0") == saved.networkKey, "Network mask")
        require(HondaWiFiBinding.networkKey(address: "10.42.1.7", mask: "255.255.0.0") == "10.42.0.0/255.255.0.0", "Non-/24 network")
        require(HondaWiFiBinding.networkKey(address: "999.1.1.1", mask: "255.255.255.0") == nil, "Malformed IP")
        require(HondaWiFiBinding.networkKey(address: "1.2.3", mask: "255.255.255.0") == nil, "Incomplete IP")
        var p = HondaAutoConnectPolicy()
        func next(_ current: HondaWiFiBinding? = saved, enabled: Bool = true, active: Bool = true,
                  running: Bool = false, ready: Bool = true) -> Bool {
            p.shouldStart(binding: saved, current: current, enabled: enabled, active: active, running: running, ready: ready)
        }
        require(!next(active: false), "Background must not consume first attempt")
        require(!next(ready: false), "Incomplete settings must not consume first attempt")
        require(next(), "First matching network starts")
        require(!next(), "Failed start must not loop")
        require(!next(running: true), "No duplicate start")
        _ = next(nil)
        require(next(), "Reconnect may try again")
        _ = next(nil)
        _ = next(active: false)
        p.userStopped()
        require(!next(), "User stop must suppress restart")
        _ = next(nil)
        require(next(), "Disconnect clears manual stop")
        p.reset()
        require(!next(enabled: false), "Disabled")
        require(next(), "Enabling allows first attempt")
        p.reset()
        require(!next(other), "Unrelated Wi-Fi")
        require(!p.shouldStart(binding: nil, current: saved, enabled: true, active: true, running: false, ready: true), "No binding")
        print("Honda Wi-Fi auto-connect policy: 20 checks passed")
    }
}
