// SPDX-License-Identifier: AGPL-3.0-only
// First-stage investigation of iPhone -> USB CarLife. Not a CarPlay sender.
import SwiftUI
import UIKit
import ExternalAccessory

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
    @Published var status = "�ȴ�����������"
    @Published var receivedBytes = 0
    @Published var sessionActive = false
    @Published var exportDocument: ShareDocument?
    @Published var exportError: String?

    let declaredProtocols = Bundle.main.object(forInfoDictionaryKey:
        "UISupportedExternalAccessoryProtocols") as? [String] ?? []
    private var session: EASession?
    private var sessionID: Int?
    private var activeProtocol: String?
    private var inputOpened = false
    private var outputOpened = false
    private var timer: Timer?
    private let formatter = ISO8601DateFormatter()

    override init() {
        super.init()
        NotificationCenter.default.addObserver(self, selector: #selector(accessoryChanged(_:)),
            name: .EAAccessoryDidConnect, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(accessoryChanged(_:)),
            name: .EAAccessoryDidDisconnect, object: nil)
        EAAccessoryManager.shared().registerForLocalNotifications()
        log("probe_started iOS=\(UIDevice.current.systemVersion)")
        log("declared_protocols=\(declaredProtocols.joined(separator: ","))")
        log("EA �ɼ����� iOS �������֤���ƣ�δ�����豸����֤��������֧�� USB��")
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
        if session == nil {
            status = records.isEmpty ? "��ǰ App δ���ֿ������" : "�����������δ�����Ự"
        }
    }

    func mark(_ text: String) {
        log("test_marker \(text)")
        refresh(reason: "marker")
    }

    func openSession(id: Int, protocolName: String) {
        closeSession(reason: "new_attempt")
        guard declaredProtocols.contains(protocolName) else {
            status = "��Ҫ��ʵ��Э�������밲װ�������±���"
            log("protocol_not_declared name=\(protocolName)")
            return
        }
        guard let accessory = EAAccessoryManager.shared().connectedAccessories.first(where: {
            $0.connectionID == id && $0.isConnected && $0.protocolStrings.contains(protocolName)
        }) else {
            status = "�����Э���Ѳ����ã���ˢ��"
            log("accessory_or_protocol_unavailable")
            return
        }
        log("session_attempt id=\(id) protocol=\(protocolName)")
        guard let candidate = EASession(accessory: accessory, forProtocol: protocolName),
              let input = candidate.inputStream, let output = candidate.outputStream else {
            status = "iOS δ��������������Ự"
            log("session_creation_failed; δ���� CarLife ���ݣ����ܾݴ��ж�������֧�����ߡ�")
            return
        }
        session = candidate
        sessionID = id
        activeProtocol = protocolName
        receivedBytes = 0
        status = "���ڴ����ͨ��"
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
        status = "����Ự�ѹر�"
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
                status = "���ͨ���Ѵ򿪣���δ��֤ CarLife"
                log("ea_streams_open; CarLife ���ֺ� CarPlay Ͷ����δʵ�֡�")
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
            let schema = 1
            let stage = "EA transport probe only; no CarLife handshake or CarPlay video"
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
            let events: [ProbeEvent]
        }
        log("report_exported")
        let report = Report(generatedAt: formatter.string(from: Date()),
            ios: UIDevice.current.systemVersion,
            appVersion: Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "unknown",
            declaredProtocols: declaredProtocols, accessories: accessories, status: status,
            activeProtocol: activeProtocol, receivedBytes: receivedBytes, events: events)
        do {
            let encoder = JSONEncoder()
            encoder.outputFormatting = [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]
            let url = FileManager.default.temporaryDirectory
                .appendingPathComponent("WiredCarLife-\(UUID().uuidString).json")
            try encoder.encode(report).write(to: url, options: .atomic)
            exportError = nil
            exportDocument = ShareDocument(url: url)
        } catch {
            exportError = "����ʧ�ܣ�\(error.localizedDescription)"
        }
    }

    private func log(_ message: String) {
        events.append(ProbeEvent(time: formatter.string(from: Date()), message: message))
        if events.count > 300 { events.removeFirst(events.count - 300) }
    }
}

struct ProbeView: View {
    @StateObject private var probe = WiredProbe()
    @Environment(\.scenePhase) private var phase

    var body: some View {
        NavigationStack {
            List {
                Section("�������Ӽ��") {
                    Text(probe.status).font(.headline)
                    Text("��һ�׶μ�� iPhone �ܷ���ʳ������ͨ�������治����ʾ CarPlay��")
                        .font(.footnote).foregroundStyle(.secondary)
                    Button("ˢ�����") { probe.refresh() }
                    Button("��ǣ���δ����") { probe.mark("cable_unplugged") }
                    Button("��ǣ��Ѳ��߲��򿪳��� CarLife") { probe.mark("cable_plugged_carlife_open") }
                }
                Section("���β���") {
                    Text("ͣ������ԡ���ȷ�Ϲٷ� CarLife ���߿��ã����˳��ٷ� App�����ߣ��򿪱� App �����²��ߡ�")
                    Text("Ϊ���� USB ���������������ϵͳ��������ʱ�ر������� Wi-Fi���� App �޷�ֱ��ʶ������������ӿڡ�")
                        .font(.footnote).foregroundStyle(.secondary)
                }
                ForEach(probe.accessories) { accessory in
                    Section(accessory.name.isEmpty ? "��� \(accessory.id)" : accessory.name) {
                        LabeledContent("������", value: accessory.manufacturer)
                        LabeledContent("�ͺ�", value: accessory.model)
                        LabeledContent("�̼�", value: accessory.firmware)
                        if accessory.protocols.isEmpty {
                            Text("iOS ��δ�ṩ����Э�飬���ܾݴ��ж�������֧�֡�")
                        }
                        ForEach(accessory.protocols, id: \.self) { name in
                            VStack(alignment: .leading, spacing: 8) {
                                Text(name).font(.caption).textSelection(.enabled)
                                if probe.declaredProtocols.contains(name) {
                                    Button("���Դ򿪴�Э��ͨ��") { probe.openSession(id: accessory.id, protocolName: name) }
                                } else {
                                    Text("������һ�氲װ��������Э����ٲ��ԡ�")
                                        .font(.footnote).foregroundStyle(.secondary)
                                }
                            }
                        }
                    }
                }
                Section("�Ự") {
                    LabeledContent("�ѽ�������", value: "\(probe.receivedBytes) �ֽ�")
                    if probe.sessionActive { Text("ͨ���򿪲����� CarLife �� CarPlay �����ӡ�") }
                    Button("�رջỰ") { probe.closeSession() }
                }
                Section("��װ��������Э��") {
                    ForEach(probe.declaredProtocols, id: \.self) { Text($0).font(.caption).textSelection(.enabled) }
                    Text("Э�������Թ����������������ã���δȷ�������ڱ��")
                        .font(.footnote).foregroundStyle(.secondary)
                }
                Section("��־") {
                    Button("�������ӱ���") { probe.export() }
                    if let error = probe.exportError { Text(error).foregroundStyle(.red) }
                    ForEach(probe.events.reversed()) { event in
                        VStack(alignment: .leading) {
                            Text(event.time).foregroundStyle(.secondary)
                            Text(event.message)
                        }.font(.caption).textSelection(.enabled)
                    }
                }
            }
            .navigationTitle("���� CarLife ̽��")
            .sheet(item: $probe.exportDocument) { ShareView(url: $0.url) }
            .onChange(of: phase) { value in
                if value == .active { probe.refresh(reason: "foreground") }
            }
        }
    }
}

struct ShareView: UIViewControllerRepresentable {
    let url: URL
    func makeUIViewController(context: Context) -> UIActivityViewController {
        UIActivityViewController(activityItems: [url], applicationActivities: nil)
    }
    func updateUIViewController(_ controller: UIActivityViewController, context: Context) {}
}

@main
struct WiredCarLifeProbeApp: App {
    var body: some Scene { WindowGroup { ProbeView() } }
}
