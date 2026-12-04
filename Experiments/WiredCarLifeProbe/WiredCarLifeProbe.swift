// SPDX-License-Identifier: AGPL-3.0-only
// EA diagnostics and experimental iPhone CarPlay -> USB CarLife controls.
import SwiftUI
import UIKit
import ExternalAccessory
import AVFoundation
import AVKit

struct AccessoryRecord: Identifiable, Codable, Equatable {
    let id: Int
    let name: String
    let manufacturer: String
    let model: String
    let firmware: String
    let connected: Bool
    let protocols: [String]

    init(_ accessory: EAAccessory) {
        id = accessory.connectionID
        name = accessory.name
        manufacturer = accessory.manufacturer
        model = accessory.modelNumber
        firmware = accessory.firmwareRevision
        connected = accessory.isConnected
        protocols = accessory.protocolStrings.sorted()
        // Deliberately omit serial numbers and device identifiers.
    }
}

struct ProbeEvent: Codable, Identifiable {
    let id = UUID()
    let time: String
    let message: String
}

struct ShareDocument: Identifiable {
    let id = UUID()
    let url: URL
}

final class WiredProbe: NSObject, ObservableObject, StreamDelegate {
    @Published var accessories: [AccessoryRecord] = []
    @Published var events: [ProbeEvent] = []
    @Published var status = "等待插入数据线"
    @Published var receivedBytes = 0
    @Published var sessionActive = false
    @Published var wiredCarPlayRequested = false
    @Published var wiredCarPlayState = "尚未启动有线 CarPlay"
    @Published var exportDocument: ShareDocument?
    @Published var exportError: String?
    @Published var videoPreset: Int = {
        let saved = UserDefaults.standard.object(forKey: "hondaplay.wiredVideoPresetV2") as? Int
        return saved.flatMap(HondaWiredVideoPreset.init(rawValue:))?.rawValue ?? HondaWiredVideoPreset.defaultPreset.rawValue
    }() {
        didSet { UserDefaults.standard.set(videoPreset, forKey: "hondaplay.wiredVideoPresetV2") }
    }
    @Published private(set) var audioRoute = "正在读取"

    let declaredProtocols = Bundle.main.object(forInfoDictionaryKey:
        "UISupportedExternalAccessoryProtocols") as? [String] ?? []
    private var session: EASession?
    private var sessionID: Int?
    private var activeProtocol: String?
    private var inputOpened = false
    private var outputOpened = false
    private var timer: Timer?
    var onStartCarPlay: ((Int, Int) -> String?)?
    var onStopCarPlay: (() -> Void)?
    private var wiredAccessoryID: Int?
    private let formatter = ISO8601DateFormatter()

    override init() {
        super.init()
        NotificationCenter.default.addObserver(self, selector: #selector(accessoryChanged(_:)),
            name: .EAAccessoryDidConnect, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(accessoryChanged(_:)),
            name: .EAAccessoryDidDisconnect, object: nil)
        EAAccessoryManager.shared().registerForLocalNotifications()
        NotificationCenter.default.addObserver(self, selector: #selector(wiredLog(_:)),
            name: Notification.Name("hondaplay.wiredLog"), object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(wiredState(_:)),
            name: Notification.Name("hondaplay.wiredState"), object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(wiredFinished(_:)),
            name: Notification.Name("hondaplay.wiredFinished"), object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(audioRouteChanged(_:)),
            name: AVAudioSession.routeChangeNotification, object: nil)
        updateAudioRoute()
        log("probe_started iOS=\(UIDevice.current.systemVersion)")
        log("declared_protocols=\(declaredProtocols.joined(separator: ","))")
        log("EA 可见性受 iOS 和配件认证限制；未发现设备不能证明车机不支持 USB。")
        refresh(reason: "launch")
        timer = Timer.scheduledTimer(withTimeInterval: 2, repeats: true) { [weak self] _ in
            self?.refresh(reason: "poll")
        }
    }

    deinit {
        timer?.invalidate()
        NotificationCenter.default.removeObserver(self)
    }

    @objc private func accessoryChanged(_ note: Notification) {
        refresh(reason: note.name == .EAAccessoryDidConnect ? "attached" : "detached")
    }

    @objc private func wiredLog(_ note: Notification) {
        guard let message = note.object as? String else { return }
        log("wired: " + message)
    }
    @objc private func wiredState(_ note: Notification) {
        guard let message = note.object as? String else { return }
        wiredCarPlayState = message; log("wired_state: " + message)
    }
    @objc private func wiredFinished(_ note: Notification) {
        wiredCarPlayRequested = false; wiredAccessoryID = nil
        wiredCarPlayState = note.object as? String ?? "有线画面源已停止"
        log("wired_finished: " + wiredCarPlayState)
    }
    @objc private func audioRouteChanged(_ note: Notification) {
        DispatchQueue.main.async { [weak self] in self?.updateAudioRoute() }
    }
    private func updateAudioRoute() {
        audioRoute = AVAudioSession.sharedInstance().currentRoute.outputs
            .map { "\($0.portName)（\($0.portType.rawValue)）" }.joined(separator: "、")
        if wiredCarPlayRequested { log("audio_route: " + audioRoute) }
    }
    func startCarPlay(id: Int) {
        guard !wiredCarPlayRequested else {
            log("wired_start_ignored reason=already_requested")
            return
        }
        guard let start = onStartCarPlay else { return }
        closeSession(reason: "switch_to_wired_carlife")
        wiredAccessoryID = id; wiredCarPlayRequested = true
        wiredCarPlayState = "正在启动有线 CarPlay 实验"
        log("wired_start accessory_id=\(id); OpenXPlay USB mux; runtime_unverified")
        updateAudioRoute()
        log("wired_video_preset=\((HondaWiredVideoPreset(rawValue: videoPreset) ?? .defaultPreset).title)")
        if let error = start(id, videoPreset) {
            wiredCarPlayRequested = false; wiredAccessoryID = nil
            wiredCarPlayState = error; log("wired_start_failed: " + error)
        }
    }
    func stopCarPlay(reason: String = "manual") {
        guard wiredCarPlayRequested else { return }
        onStopCarPlay?()
        wiredCarPlayRequested = false; wiredAccessoryID = nil
        wiredCarPlayState = "有线 CarPlay 已停止"
        log("wired_stopped reason=\(reason)")
    }

    func refresh(reason: String = "manual") {
        // Never cache live EAAccessory objects: a reconnect changes the session lifetime.
        let live = EAAccessoryManager.shared().connectedAccessories
        let records = live.map(AccessoryRecord.init).sorted { $0.id < $1.id }
        let changed = records != accessories
        if changed || reason != "poll" {
            accessories = records
            log("inventory reason=\(reason) visible_count=\(records.count)")
            if changed {
                for item in records {
                    log("accessory id=\(item.id) model=\(item.model) protocols=\(item.protocols.joined(separator: ","))")
                }
            }
        }
        if let id = sessionID, !records.contains(where: { $0.id == id && $0.connected }) {
            closeSession(reason: "accessory_disconnected")
        }
        if let id = wiredAccessoryID, !records.contains(where: { $0.id == id && $0.connected }) {
            stopCarPlay(reason: "accessory_disconnected")
        }
        if session == nil {
            status = records.isEmpty ? "当前 App 未发现可用配件" : "发现配件，尚未建立会话"
        }
    }

    func mark(_ text: String) {
        log("test_marker \(text)")
        refresh(reason: "marker")
    }

    func openSession(id: Int, protocolName: String) {
        // UI disablement alone is insufficient: a stale/coalesced List action may still fire.
        guard !wiredCarPlayRequested else {
            log("probe_open_ignored reason=wired_carlife_active; stop_projection_first")
            return
        }
        closeSession(reason: "new_attempt")
        guard declaredProtocols.contains(protocolName) else {
            status = "需要把实际协议名加入安装包后重新编译"
            log("protocol_not_declared name=\(protocolName)")
            return
        }
        guard let accessory = EAAccessoryManager.shared().connectedAccessories.first(where: {
            $0.connectionID == id && $0.isConnected && $0.protocolStrings.contains(protocolName)
        }) else {
            status = "配件或协议已不可用，请刷新"
            log("accessory_or_protocol_unavailable")
            return
        }
        log("session_attempt id=\(id) protocol=\(protocolName)")
        guard let candidate = EASession(accessory: accessory, forProtocol: protocolName),
              let input = candidate.inputStream, let output = candidate.outputStream else {
            status = "iOS 未允许建立此配件会话"
            log("session_creation_failed; 未发送 CarLife 数据，不能据此判定车机不支持有线。")
            return
        }
        session = candidate
        sessionID = id
        activeProtocol = protocolName
        receivedBytes = 0
        status = "正在打开配件通道"
        for stream in [input as Stream, output as Stream] {
            stream.delegate = self
            stream.schedule(in: .main, forMode: .common)
            stream.open()
        }
    }

    func closeSession(reason: String = "manual") {
        guard let previous = session else { return }
        session = nil
        sessionID = nil
        activeProtocol = nil
        sessionActive = false
        inputOpened = false
        outputOpened = false
        for stream in [previous.inputStream as Stream?, previous.outputStream as Stream?].compactMap({ $0 }) {
            stream.delegate = nil
            stream.close()
            stream.remove(from: .main, forMode: .common)
        }
        status = "配件会话已关闭"
        log("session_closed reason=\(reason)")
    }

    func stream(_ aStream: Stream, handle eventCode: Stream.Event) {
        guard let active = session,
              aStream === active.inputStream || aStream === active.outputStream else { return }
        let direction = aStream === active.inputStream ? "input" : "output"
        switch eventCode {
        case .openCompleted:
            if direction == "input" { inputOpened = true } else { outputOpened = true }
            log("stream_open direction=\(direction)")
            if inputOpened && outputOpened {
                sessionActive = true
                status = "配件通道已打开；尚未验证 CarLife"
                log("ea_streams_open; probe_mode_only; 此探测模式不进行 CarLife 握手或投屏。")
            }
        case .hasBytesAvailable:
            guard let input = aStream as? InputStream else { return }
            var buffer = [UInt8](repeating: 0, count: 4096)
            var countThisEvent = 0
            while input.hasBytesAvailable && countThisEvent < 65536 {
                let count = input.read(&buffer, maxLength: buffer.count)
                if count < 0 {
                    log("read_error code=\((input.streamError as NSError?)?.code ?? -1)")
                    closeSession(reason: "read_error")
                    return
                }
                if count == 0 { break }
                receivedBytes += count
                countThisEvent += count
            }
            if countThisEvent > 0 { log("received bytes=\(countThisEvent) total=\(receivedBytes); payload_not_logged") }
        case .errorOccurred:
            let error = aStream.streamError as NSError?
            log("stream_error direction=\(direction) domain=\(error?.domain ?? "unknown") code=\(error?.code ?? -1)")
            closeSession(reason: "stream_error")
        case .endEncountered:
            closeSession(reason: "stream_end_\(direction)")
        default:
            break
        }
    }

    func export() {
        struct Report: Encodable {
            let schema = 2
            let stage = "Experimental USB CarLife + same-device CarPlay; vehicle video success must be verified from logs and screen"
            let transport = "ExternalAccessory does not establish whether the physical link is USB or Bluetooth"
            let limitations = "An empty inventory or failed EASession is inconclusive. Native transport, protocol declarations, authentication, app matching and OS behavior require separate checks."
            let generatedAt: String
            let ios: String
            let appVersion: String
            let declaredProtocols: [String]
            let accessories: [AccessoryRecord]
            let status: String
            let activeProtocol: String?
            let receivedBytes: Int
            let wiredCarPlayRequested: Bool
            let wiredCarPlayState: String
            let events: [ProbeEvent]
        }
        log("report_exported")
        let report = Report(generatedAt: formatter.string(from: Date()),
            ios: UIDevice.current.systemVersion,
            appVersion: Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "unknown",
            declaredProtocols: declaredProtocols, accessories: accessories, status: status,
            activeProtocol: activeProtocol, receivedBytes: receivedBytes,
            wiredCarPlayRequested: wiredCarPlayRequested, wiredCarPlayState: wiredCarPlayState, events: events)
        do {
            let encoder = JSONEncoder()
            encoder.outputFormatting = [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]
            let url = FileManager.default.temporaryDirectory
                .appendingPathComponent("hondaplay-\(UUID().uuidString).json")
            try encoder.encode(report).write(to: url, options: .atomic)
            exportError = nil
            exportDocument = ShareDocument(url: url)
        } catch {
            exportError = "导出失败：\(error.localizedDescription)"
        }
    }

    private func log(_ message: String) {
        events.append(ProbeEvent(time: formatter.string(from: Date()), message: message))
        if events.count > 500 { events.removeFirst(events.count - 500) }
    }
}

struct ProbeView: View {
    @StateObject private var probe: WiredProbe
    @Environment(\.scenePhase) private var phase

    init(probe: WiredProbe = WiredProbe()) { _probe = StateObject(wrappedValue: probe) }

    var body: some View {
        NavigationStack {
            List {
                Section {
                    HStack(spacing: 14) {
                        Image("hondaplay-logo").resizable().scaledToFit()
                            .frame(width: 60, height: 60)
                            .accessibilityHidden(true)
                        VStack(alignment: .leading, spacing: 5) {
                            Text("hondaplay").font(.title2.bold())
                            Text("有线 CarPlay · 实验连接")
                                .font(.footnote).foregroundStyle(.secondary)
                        }
                    }.padding(.vertical, 6)
                }
                Section("有线连接检查") {
                    Text(probe.wiredCarPlayRequested ? probe.wiredCarPlayState : probe.status).font(.headline)
                    Text("先插线并打开车机 CarLife，再点击配件下方的“开始有线 CarPlay”。当前是实车验证版，尚未确认雅阁能显示画面。")
                        .font(.footnote).foregroundStyle(.secondary)
                    Button("刷新配件") { probe.refresh() }
                    Button("标记：尚未插线") { probe.mark("cable_unplugged") }
                    Button("标记：已插线并打开车机 CarLife") { probe.mark("cable_plugged_carlife_open") }
                }
                Section("本次测试") {
                    Text("停车后测试。先确认官方 CarLife 有线可用，再退出官方 App，拔线，打开本 App 后重新插线。")
                    Text("保持手机连接已填写的 Wi-Fi，内部 CarPlay 使用这份网络配置；投屏数据通过 USB 发给车机。要使用原车蓝牙声音，请保持蓝牙开启。")
                        .font(.footnote).foregroundStyle(.secondary)
                }
                Section("画面与声音") {
                    Picker("有线分辨率", selection: $probe.videoPreset) {
                        ForEach(HondaWiredVideoPreset.allCases) { preset in Text(preset.title).tag(preset.rawValue) }
                    }.disabled(probe.wiredCarPlayRequested)
                    Text("默认 1920×720，与上一轮车机上报尺寸一致。停止后可切换 1080P 或 720P，均使用 H.264、30 FPS。")
                        .font(.footnote).foregroundStyle(.secondary)
                    LabeledContent("当前声音路由", value: probe.audioRoute)
                    HStack {
                        Text("选择原车蓝牙输出")
                        Spacer()
                        HondaAudioRoutePicker().frame(width: 44, height: 36)
                    }
                    Text("先配对原车蓝牙，在系统声音输出中选择车辆，并把车机音源切到蓝牙音乐。若显示 USBAudio，声音当前走的是 USB。能否切换取决于 iOS 和车机；本版未实现 USB CarLife 音频转发。")
                        .font(.footnote).foregroundStyle(.secondary)
                }
                ForEach(probe.accessories) { accessory in
                    Section(accessory.name.isEmpty ? "配件 \(accessory.id)" : accessory.name) {
                        LabeledContent("制造商", value: accessory.manufacturer)
                        LabeledContent("型号", value: accessory.model)
                        LabeledContent("固件", value: accessory.firmware)
                        if accessory.protocols.isEmpty {
                            Text("iOS 尚未提供可用协议，不能据此判定车机不支持。")
                        }
                        ForEach(accessory.protocols, id: \.self) { name in
                            Group {
                                Text(name).font(.caption).textSelection(.enabled)
                                if probe.declaredProtocols.contains(name) {
                                    if probe.onStartCarPlay != nil {
                                        Button("开始有线 CarPlay（实验）") { probe.startCarPlay(id: accessory.id) }
                                            .buttonStyle(.borderless)
                                            .accessibilityIdentifier("honda.wired.start")
                                            .disabled(probe.wiredCarPlayRequested)
                                    }
                                    DisclosureGroup("高级诊断（不投屏）") {
                                        Button("仅探测配件通道") { probe.openSession(id: accessory.id, protocolName: name) }
                                            .buttonStyle(.borderless)
                                            .accessibilityIdentifier("honda.wired.probe")
                                            .disabled(probe.wiredCarPlayRequested)
                                        Text("仅在停止有线 CarPlay 后使用。探测模式只检查通道，不发送投屏画面。")
                                            .font(.footnote).foregroundStyle(.secondary)
                                    }
                                } else {
                                    Text("需在下一版安装包声明此协议后再测试。")
                                        .font(.footnote).foregroundStyle(.secondary)
                                }
                            }
                        }
                    }
                }
                Section("会话") {
                    Text(probe.wiredCarPlayState)
                    Button("停止有线 CarPlay") { probe.stopCarPlay() }
                        .buttonStyle(.borderless)
                        .accessibilityIdentifier("honda.wired.stop")
                        .disabled(!probe.wiredCarPlayRequested)
                    if !probe.wiredCarPlayRequested {
                        LabeledContent("仅探测模式接收", value: "\(probe.receivedBytes) 字节")
                    }
                    Text("CarPlay 画面在本机生成，经 USB CarLife 发送到车机。内部画面源沿用「无线 CarPlay」页已保存的 Wi-Fi 配置；实际声音去向见上方路由。USB 收发字节见下方日志。")
                        .font(.footnote).foregroundStyle(.secondary)
                    if probe.sessionActive { Text("通道打开不等于 CarLife 或 CarPlay 已连接。") }
                    if probe.sessionActive {
                        Button("关闭探测通道") { probe.closeSession() }.buttonStyle(.borderless)
                    }
                }
                Section("安装包声明的协议") {
                    ForEach(probe.declaredProtocols, id: \.self) { Text($0).font(.caption).textSelection(.enabled) }
                    Text("上一版雅阁实测已发现此协议并打开双向通道；本版继续验证 CarLife 握手和视频。")
                        .font(.footnote).foregroundStyle(.secondary)
                }
                Section("日志") {
                    Button("导出连接报告") { probe.export() }
                    if let error = probe.exportError { Text(error).foregroundStyle(.red) }
                    ForEach(probe.events.reversed()) { event in
                        VStack(alignment: .leading) {
                            Text(event.time).foregroundStyle(.secondary)
                            Text(event.message)
                        }.font(.caption).textSelection(.enabled)
                    }
                }
            }
            .navigationTitle("hondaplay")
            .sheet(item: $probe.exportDocument) { ShareView(url: $0.url) }
            .onChange(of: phase) { value in
                if value == .active { probe.refresh(reason: "foreground") }
            }
        }
    }
}

struct HondaAudioRoutePicker: UIViewRepresentable {
    func makeUIView(context: Context) -> AVRoutePickerView {
        let picker = AVRoutePickerView()
        picker.prioritizesVideoDevices = false
        return picker
    }
    func updateUIView(_ view: AVRoutePickerView, context: Context) {}
}

struct ShareView: UIViewControllerRepresentable {
    let url: URL
    func makeUIViewController(context: Context) -> UIActivityViewController {
        UIActivityViewController(activityItems: [url], applicationActivities: nil)
    }
    func updateUIViewController(_ controller: UIActivityViewController, context: Context) {}
}

@main
struct HondaPlayApp: App {
    var body: some Scene { WindowGroup { ProbeView() } }
}
