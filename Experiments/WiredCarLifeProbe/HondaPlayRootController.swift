import UIKit
import SwiftUI
import Network
import NetworkExtension
import Darwin

@MainActor
final class HondaAutoConnectModel: NSObject, ObservableObject {
    @Published var enabled: Bool {
        didSet { UserDefaults.standard.set(enabled, forKey: "hondaplay.autoConnect"); policy.reset() }
    }
    @Published private(set) var binding: HondaWiFiBinding?
    @Published private(set) var status = "首次请手动连接成功，再记住车机 Wi-Fi"
    @Published private(set) var networkDescription = "正在检查 Wi-Fi"
    var wirelessTabActive = true
    var wiredTabActive = false
    private weak var receiver: ReceiverViewController?
    private let monitor = NWPathMonitor(requiredInterfaceType: .wifi)
    private var policy = HondaAutoConnectPolicy()
    private var timer: Timer?
    private var fetching = false
    private var lastRunning = false
    private var lastNetwork: HondaWiFiBinding?

    init(receiver: ReceiverViewController) {
        self.receiver = receiver
        enabled = UserDefaults.standard.bool(forKey: "hondaplay.autoConnect")
        if let data = UserDefaults.standard.data(forKey: "hondaplay.carWiFi") {
            binding = try? JSONDecoder().decode(HondaWiFiBinding.self, from: data)
        }
        super.init()
        monitor.pathUpdateHandler = { [weak self] _ in
            Task { @MainActor [weak self] in self?.refresh() }
        }
        monitor.start(queue: DispatchQueue(label: "hondaplay.wifi"))
        timer = Timer.scheduledTimer(withTimeInterval: 3, repeats: true) { [weak self] _ in
            Task { @MainActor [weak self] in self?.refresh() }
        }
        NotificationCenter.default.addObserver(self, selector: #selector(userStopped),
            name: Notification.Name("hondaplay.userStopped"), object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(foregrounded),
            name: UIApplication.didBecomeActiveNotification, object: nil)
    }

    deinit { timer?.invalidate(); monitor.cancel(); NotificationCenter.default.removeObserver(self) }

    @objc private func foregrounded() { refresh() }
    @objc private func userStopped() { policy.userStopped(); status = "已手动停止，本次 Wi-Fi 连接不再自动重启" }

    func pauseForWiredProbe() {
        receiver?.hondaStopCarLife()
        lastRunning = false
        policy.reset()
        status = "正在使用有线探测，自动连接已暂停"
    }

    func rememberCurrentNetwork() {
        guard Self.currentNetwork() != nil else { status = "请先在 iOS 设置中连接车机 Wi-Fi"; return }
        NEHotspotNetwork.fetchCurrent { [weak self] value in
            Task { @MainActor [weak self] in
                guard let self, var network = Self.currentNetwork() else { return }
                let configured = UserDefaults.standard.string(forKey: "wifiSSID")?.trimmingCharacters(in: .whitespacesAndNewlines)
                network.ssid = value?.ssid ?? (configured?.isEmpty == false ? configured : nil)
                self.binding = network
                if let data = try? JSONEncoder().encode(network) {
                    UserDefaults.standard.set(data, forKey: "hondaplay.carWiFi")
                }
                self.enabled = true
                self.status = "已记住车机网络，回到无线 CarPlay 页面后自动连接"
                self.refresh()
            }
        }
    }

    func forgetNetwork() {
        enabled = false; binding = nil; policy.reset()
        UserDefaults.standard.removeObject(forKey: "hondaplay.carWiFi")
        status = "已清除自动连接记录"
    }

    func refresh() {
        // Idle apps cannot promise an iOS background wake. Do not launch CarPlay while suspended.
        guard UIApplication.shared.applicationState == .active, !fetching else { return }
        guard !wiredTabActive else { return }
        guard let network = Self.currentNetwork(), monitor.currentPath.status == .satisfied else {
            _ = policy.shouldStart(binding: binding, current: nil, enabled: enabled,
                active: false, running: false, ready: false)
            if lastNetwork != nil, enabled, receiver?.hondaIsRunning == true { receiver?.hondaStopCarLife() }
            lastNetwork = nil; lastRunning = false
            networkDescription = "尚未连接 Wi-Fi"; status = "等待车机 Wi-Fi"
            return
        }
        fetching = true
        NEHotspotNetwork.fetchCurrent { [weak self] wifi in
            Task { @MainActor [weak self] in
                guard let self else { return }; self.fetching = false
                // Re-read after the asynchronous SSID request: a network transition may have occurred.
                guard var current = Self.currentNetwork(), current.networkKey == network.networkKey else { return }
                current.ssid = wifi?.ssid
                self.networkDescription = current.ssid ?? "Wi-Fi 已连接（系统未提供名称）"
                let running = self.receiver?.hondaIsRunning == true
                if self.lastRunning && !running { self.policy.userStopped() }
                self.lastRunning = running
                self.lastNetwork = current
                let matched = self.binding?.matches(current) == true
                if !matched, self.enabled, running { self.receiver?.hondaStopCarLife(); self.lastRunning = false }
                let start = self.policy.shouldStart(binding: self.binding, current: current,
                    enabled: self.enabled, active: self.wirelessTabActive && UIApplication.shared.applicationState == .active,
                    running: running, ready: self.receiver?.hondaAutoConnectReady == true)
                if start {
                    self.status = "已检测到车机网络，正在启动 CarPlay"
                    self.receiver?.hondaStartCarLife()
                    self.lastRunning = self.receiver?.hondaIsRunning == true
                } else if running {
                    self.status = "CarPlay 已启动，车机连接状态请看无线页面"
                } else if self.binding == nil {
                    self.status = "手动连接成功后，请记住当前车机 Wi-Fi"
                } else if !matched {
                    self.status = "当前 Wi-Fi 与记住的车机网络不匹配"
                } else if self.receiver?.hondaAutoConnectReady != true {
                    self.status = "请先在无线页面填写 Wi-Fi 名称、密码并检查认证资源"
                }
            }
        }
    }

    private static func currentNetwork() -> HondaWiFiBinding? {
        var head: UnsafeMutablePointer<ifaddrs>?
        guard getifaddrs(&head) == 0, let first = head else { return nil }
        defer { freeifaddrs(head) }
        var cursor: UnsafeMutablePointer<ifaddrs>? = first
        while let item = cursor {
            defer { cursor = item.pointee.ifa_next }
            guard String(cString: item.pointee.ifa_name) == "en0",
                  let address = item.pointee.ifa_addr, address.pointee.sa_family == UInt8(AF_INET),
                  let mask = item.pointee.ifa_netmask else { continue }
            func text(_ value: UnsafePointer<sockaddr>) -> String? {
                var buffer = [CChar](repeating: 0, count: Int(NI_MAXHOST))
                guard getnameinfo(value, socklen_t(value.pointee.sa_len), &buffer, socklen_t(buffer.count), nil, 0, NI_NUMERICHOST) == 0 else { return nil }
                return String(cString: buffer)
            }
            guard let ip = text(UnsafePointer(address)), let netmask = text(UnsafePointer(mask)),
                  let key = HondaWiFiBinding.networkKey(address: ip, mask: netmask) else { continue }
            return HondaWiFiBinding(ssid: nil, networkKey: key)
        }
        return nil
    }
}

struct HondaAutoConnectView: View {
    @ObservedObject var model: HondaAutoConnectModel
    var body: some View {
        NavigationStack {
            Form {
                Section {
                    HStack(spacing: 14) {
                        Image("hondaplay-logo").resizable().scaledToFit().frame(width: 64, height: 64)
                        VStack(alignment: .leading) {
                            Text("hondaplay").font(.title2.bold())
                            Text("本田 · CarPlay 连接测试").font(.footnote).foregroundStyle(.secondary)
                        }
                    }
                }
                Section("连接到车机 Wi-Fi 后自动启动") {
                    Toggle("自动连接 CarPlay", isOn: $model.enabled)
                    Text(model.status)
                    LabeledContent("当前网络", value: model.networkDescription)
                    if let saved = model.binding {
                        LabeledContent("已记住", value: saved.ssid ?? "当前车机网络")
                    }
                    Button("记住当前车机 Wi-Fi 并开启自动连接") { model.rememberCurrentNetwork() }
                    Button("清除网络记录", role: .destructive) { model.forgetNetwork() }
                }
                Section("首次设置") {
                    Text("1. 在 iOS 设置连接车机 Wi-Fi。\n2. 在“无线 CarPlay”页面的 Wi-Fi 设置中填好同一网络的名称与密码，再手动启动一次。\n3. 回到这里记住当前网络，再返回无线页面。")
                    Text("保持车机 CarLife 打开。声音由 iPhone 蓝牙连接车机播放。")
                }
                Section("自动连接说明") {
                    Text("App 在前台检测网络；已启动的会话沿用 CarWithin 的后台保持。被强制退出后无法自行启动。")
                    Text("iOS 能提供 Wi-Fi 名称时按名称匹配；否则按记住的网段匹配。不同 Wi-Fi 使用同一网段时可能被误认，可关闭自动连接后手动启动。")
                    Text("手动停止后，本次网络连接不会立即重启；Wi-Fi 断开重连或重新开启开关后可再次启动。")
                }
                Section("关于") {
                    Text("基于 CarWithin 的 CarPlay 接收、CarLife 输出和后台保持；保留源项目的署名和许可证。")
                    Link("CarWithin 源项目", destination: URL(string: "https://github.com/xmz28/CarWithin")!)
                    Text("Powered by OpenXPlay.")
                    Link("OpenXPlay-Stream", destination: URL(string: "https://github.com/OpenXPlay/OpenXPlay-Stream")!)
                    Text("非本田或 Apple 官方应用。无线兼容性和有线通道均需实车验证。")
                }
            }.navigationTitle("自动连接")
        }
    }
}

final class HondaPlayRootController: UITabBarController, UITabBarControllerDelegate {
    private let receiver = ReceiverViewController()
    private let wiredProbe = WiredProbe()
    private var autoConnect: HondaAutoConnectModel!
    override func viewDidLoad() {
        super.viewDidLoad()
        delegate = self
        autoConnect = HondaAutoConnectModel(receiver: receiver)
        receiver.loadViewIfNeeded()
        receiver.title = "hondaplay"
        let wireless = UINavigationController(rootViewController: receiver)
        wireless.tabBarItem = UITabBarItem(title: "无线 CarPlay", image: UIImage(systemName: "wifi"), tag: 0)
        wiredProbe.onStartCarPlay = { [weak self] id, preset in
            guard let self else { return "页面已关闭" }
            return self.receiver.hondaStartWiredCarPlay(accessoryID: id, videoPreset: preset)
        }
        wiredProbe.onStopCarPlay = { [weak self] in self?.receiver.hondaStopWiredCarPlay() }
        let wired = UIHostingController(rootView: ProbeView(probe: wiredProbe))
        wired.tabBarItem = UITabBarItem(title: "有线 CarPlay", image: UIImage(systemName: "cable.connector"), tag: 1)
        let settings = UIHostingController(rootView: HondaAutoConnectView(model: autoConnect))
        settings.tabBarItem = UITabBarItem(title: "自动连接", image: UIImage(systemName: "arrow.triangle.2.circlepath"), tag: 2)
        viewControllers = [wireless, wired, settings]
    }
    func tabBarController(_ tabBarController: UITabBarController, didSelect viewController: UIViewController) {
        autoConnect.wirelessTabActive = selectedIndex == 0
        if selectedIndex == 1, !autoConnect.wiredTabActive { autoConnect.pauseForWiredProbe() }
        autoConnect.wiredTabActive = selectedIndex == 1
        if selectedIndex != 1 {
            wiredProbe.stopCarPlay(reason: "tab_changed")
            wiredProbe.closeSession(reason: "tab_changed")
        }
        if selectedIndex == 0 { autoConnect.refresh() }
    }
}
