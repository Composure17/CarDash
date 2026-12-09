// Unofficial integration, modified 2026-12-02. Combined work: AGPL-3.0-only.
import UIKit
import SwiftUI

/// Switching tabs relinquishes the previous BLE/UDP session before enabling a new mode.
@MainActor
final class FusionRootController: UITabBarController, UITabBarControllerDelegate {
    private let receiver = ReceiverViewController()
    private var dashboard: DashboardController?
    private var dashboardHost: UIViewController?
    private var transitioning = false
    private var pendingProjectionURL: URL?
    var projectionURLHandler: ((URL) -> Void)?
    var carPlayReceiverForFusion: ReceiverViewController { receiver }

    // Upstream 1.1.0 AppIntents route through SceneDelegate. Keep the same
    // handoff and cold-launch behavior as CarDash's own projection intents.
    func handleProjectionCommand(_ command: ReceiverViewController.ProjectionCommand) {
        switch command {
        case .start: handleProjectionURL(FusionProjectionCommand.start.fusionURL)
        case .stop: handleProjectionURL(FusionProjectionCommand.stop.fusionURL)
        }
    }

    func handleProjectionURL(_ url: URL) {
        guard let command = FusionProjectionCommand(url: url) else { return }
        loadViewIfNeeded()
        if selectedIndex == 0 && receiver.fusionModeActive && !transitioning {
            projectionURLHandler?(command.receiverURL)
        } else {
            pendingProjectionURL = url
            if !transitioning, let carplay = viewControllers?.first {
                _ = tabBarController(self, shouldSelect: carplay)
            }
        }
    }
    #if targetEnvironment(simulator)
    private var appliedScreenshotTab = false
    #endif

    override func viewDidLoad() {
        super.viewDidLoad()
        delegate = self
        let carplay = UINavigationController(rootViewController: receiver)
        carplay.tabBarItem = UITabBarItem(title: "CarPlay", image: UIImage(systemName: "car.fill"), tag: 0)
        let themes = UIViewController()
        themes.tabBarItem = UITabBarItem(title: "主题导航", image: UIImage(systemName: "gauge.with.dots.needle.67percent"), tag: 1)
        let pairing = UIHostingController(rootView: FusionPairingScreen(session: .shared))
        pairing.tabBarItem = UITabBarItem(title: "连接车辆", image: UIImage(systemName: "antenna.radiowaves.left.and.right"), tag: 2)
        viewControllers = [carplay, themes, pairing]
        tabBar.tintColor = .systemBlue
        FusionProjectionRequestStore.shared.connect { [weak self] command in
            guard let self else { return false }
            self.handleProjectionURL(command.fusionURL)
            return true
        }
    }

    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        viewControllers?.first?.tabBarItem.title = "CarPlay"
        #if targetEnvironment(simulator)
        // Exercise the real UI on the simulator for screenshots, without seeding vehicle credentials.
        guard !appliedScreenshotTab else { return }
        appliedScreenshotTab = true
        let name = ProcessInfo.processInfo.environment["CARDASH_SCREENSHOT_TAB"] ?? "carplay"
        let index = name == "themes" ? 1 : name == "vehicle" ? 2 : 0
        if let destination = viewControllers?[index] {
            _ = tabBarController(self, shouldSelect: destination)
        }
        #endif
    }

    func tabBarController(_ tabBarController: UITabBarController, shouldSelect viewController: UIViewController) -> Bool {
        guard let index = viewControllers?.firstIndex(of: viewController) else { return false }
        let currentModeEnabled = (index == 0 && receiver.fusionModeActive)
            || (index == 1 && dashboard?.fusionModeActive == true) || index == 2
        if index == selectedIndex && currentModeEnabled { return !transitioning }
        guard !transitioning else { return false }
        transitioning = true
        tabBar.isUserInteractionEnabled = false
        Task { [weak self] in
            guard let self else { return }
            defer {
                self.transitioning = false
                self.tabBar.isUserInteractionEnabled = true
                if let url = self.pendingProjectionURL {
                    self.pendingProjectionURL = nil
                    DispatchQueue.main.async { [weak self] in self?.handleProjectionURL(url) }
                }
            }
            self.receiver.fusionModeActive = false
            self.dashboard?.fusionModeActive = false
            await self.receiver.stopForFusion()
            let dashReleased = await self.dashboard?.stopForFusion() ?? true
            let pairingReleased = await FusionSession.shared.releaseVehicle()
            guard dashReleased && pairingReleased else {
                self.showFailure("上一模式的蓝牙连接尚未释放，请稍后再切换。")
                return
            }
            if index == 1 {
                if self.dashboard == nil {
                    let controller = DashboardController()
                    self.dashboard = controller
                    let host = UIHostingController(rootView: ContentView(controller: controller))
                    host.tabBarItem = UITabBarItem(title: "主题导航", image: UIImage(systemName: "gauge.with.dots.needle.67percent"), tag: 1)
                    self.dashboardHost = host
                    var controllers = self.viewControllers ?? []
                    controllers[1] = host
                    self.setViewControllers(controllers, animated: false)
                }
                do {
                    // Replace in-memory credentials on EVERY entry: switching/forgetting a vehicle
                    // cannot accidentally reconnect a different vehicle's stale Dash credentials.
                    let credentials = try FusionSession.shared.selectedCredentials()
                    self.dashboard?.useFusionCredentials(credentials)
                    self.dashboard?.fusionModeActive = true
                    self.dashboard?.activateForFusion()
                } catch {
                    self.showFailure("无法读取车辆凭证，请先解锁手机再试。")
                    return
                }
            } else if index == 0 {
                self.receiver.fusionModeActive = true
            }
            FusionSession.shared.themeModeActive = index == 1
            let appearance = UserDefaults.standard.string(forKey: "nd_panel_appearance") ?? "dark"
            let themeStyle: UIUserInterfaceStyle = appearance == "dark" ? .dark : appearance == "light" ? .light : .unspecified
            self.view.window?.overrideUserInterfaceStyle = index == 1 ? themeStyle : .unspecified
            self.viewControllers?.first?.tabBarItem.title = "CarPlay"
            self.selectedIndex = index
        }
        return false
    }

    private func showFailure(_ message: String) {
        pendingProjectionURL = nil
        let alert = UIAlertController(title: "模式切换未完成", message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "好", style: .default))
        present(alert, animated: true)
    }
}

private struct FusionPairingScreen: View {
    @ObservedObject var session: FusionSession
    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                Text("连接并绑定一次车辆，CarPlay 与主题仪表自动共用离线蓝牙凭证。首次绑定请按车上的 P 键确认。")
                    .font(.footnote).foregroundStyle(.secondary).padding()
                FusionBoundVehicleSummary(connection: session.vehicle)
                NinebotVehiclePairingView(connection: session.vehicle, locked: false)
            }
            .navigationTitle("连接车辆")
            .toolbar {
                ToolbarItem(placement: .navigationBarTrailing) {
                    NavigationLink("关于", destination: FusionAboutView())
                }
            }
        }
    }
}

private struct FusionBoundVehicleSummary: View {
    @ObservedObject var connection: NinebotVehicleConnection
    var body: some View {
        HStack(spacing: 8) {
            Image(systemName: connection.garage.selected == nil ? "link" : "checkmark.shield.fill")
                .foregroundColor(connection.garage.selected == nil ? .secondary : .green)
            VStack(alignment: .leading, spacing: 3) {
                Text(connection.garage.selected.map { "已绑定：\($0.name)" } ?? "尚未绑定车辆")
                    .font(.subheadline.weight(.semibold))
                Text("CarPlay · 主题仪表，共用同一辆车和同一份凭证")
                    .font(.caption).foregroundStyle(.secondary)
            }
            Spacer()
        }.padding(.horizontal).padding(.bottom, 8)
    }
}

private struct FusionAboutView: View {
    var body: some View {
        List {
            Section("CarDash · 非官方测试版") {
                Text("CarPlay、主题仪表与导航，来自下列开源项目。融合修改：2026-12-02。")
                Link("CarWithin · xmz28", destination: URL(string: "https://github.com/xmz28/CarWithin")!)
                Link("NinebotDash · Fancy (zyfzsi)", destination: URL(string: "https://github.com/zyfzsi/NinebotDash")!)
                Link("本融合版源码", destination: URL(string: "https://github.com/Composure17/CarDash")!)
                Text("本版本独立修改，与两位原作者及车辆厂商无隶属或背书关系。保留所有主题作者署名。")
            }
            Section("开源许可") {
                Text("组合程序：AGPL-3.0-only。NinebotDash 部分：GPL-3.0-only，含 NOTICE 第 7 条附加声明。")
                ForEach(["Fusion-CarWithin-LICENSE", "Fusion-Dash-LICENSE", "Fusion-Dash-NOTICE"], id: \.self) { name in
                    NavigationLink(name) {
                        ScrollView {
                            Text((Bundle.main.url(forResource: name, withExtension: "txt")
                                .flatMap { try? String(contentsOf: $0, encoding: .utf8) }) ?? "请参阅源码中的许可文件")
                                .font(.caption).textSelection(.enabled).padding()
                        }
                    }
                }
            }
        }.navigationTitle("关于融合版")
    }
}
