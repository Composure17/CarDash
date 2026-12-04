// SPDX-License-Identifier: AGPL-3.0-only
import Foundation
import ExternalAccessory

/// Every member is used on the main run loop. CarLife callbacks hop to its serial queue.
final class HondaUSBTransport: NSObject, StreamDelegate {
    var onData: ((Data) -> Void)?
    var onLog: ((String) -> Void)?
    var onClosed: ((String) -> Void)?
    private var session: EASession?
    private var accessoryID: Int?
    private var writes = HondaUSBWriteBuffer()
    private var completions: [(Error?) -> Void] = []
    private var completionHead = 0
    private var openedInput = false, openedOutput = false, stopped = false
    private var received = 0, sent = 0
    private var lastStats = Date.distantPast
    private var openTimeout: DispatchWorkItem?

    override init() {
        super.init()
        NotificationCenter.default.addObserver(self, selector: #selector(detached(_:)),
            name: .EAAccessoryDidDisconnect, object: nil)
    }
    deinit { NotificationCenter.default.removeObserver(self) }

    func start(accessoryID: Int) {
        dispatchPrecondition(condition: .onQueue(.main))
        guard !stopped, session == nil else { return }
        let name = "com.baidu.CarLifeVehicleProtocol"
        guard let accessory = EAAccessoryManager.shared().connectedAccessories.first(where: {
            $0.connectionID == accessoryID && $0.isConnected && $0.protocolStrings.contains(name)
        }), let candidate = EASession(accessory: accessory, forProtocol: name),
           let input = candidate.inputStream, let output = candidate.outputStream else {
            close(reason: "usb_session_unavailable"); return
        }
        self.accessoryID = accessoryID; session = candidate
        onLog?("USB EA session opening; model=\(accessory.modelNumber); protocol=\(name)")
        for stream in [input as Stream, output as Stream] {
            stream.delegate = self; stream.schedule(in: .main, forMode: .common); stream.open()
        }
        let timeout = DispatchWorkItem { [weak self] in
            guard let self, !self.stopped, !self.openedInput || !self.openedOutput else { return }
            self.close(reason: "usb_stream_open_timeout")
        }
        openTimeout = timeout; DispatchQueue.main.asyncAfter(deadline: .now() + 8, execute: timeout)
    }
    @objc private func detached(_ note: Notification) {
        guard let id = accessoryID,
              !EAAccessoryManager.shared().connectedAccessories.contains(where: { $0.connectionID == id && $0.isConnected }) else { return }
        close(reason: "usb_accessory_disconnected")
    }
    func write(_ data: Data, completion: @escaping (Error?) -> Void) {
        dispatchPrecondition(condition: .onQueue(.main))
        guard !stopped else { completion(HondaUSBError.invalid("usb_closed")); return }
        do { try writes.append(data) }
        catch { completion(error); close(reason: error.localizedDescription); return }
        completions.append(completion); flush()
    }
    private func flush() {
        guard !stopped, openedOutput, let output = session?.outputStream else { return }
        // Bound each run-loop turn. Another turn is scheduled when it remains writable.
        var turnBytes = 0
        while output.hasSpaceAvailable, let chunk = writes.next(), turnBytes < 256 * 1024 {
            let count = chunk.withUnsafeBytes { bytes -> Int in
                guard let base = bytes.bindMemory(to: UInt8.self).baseAddress else { return 0 }
                return output.write(base, maxLength: bytes.count)
            }
            if count < 0 { close(reason: "usb_write_error_\((output.streamError as NSError?)?.code ?? -1)"); return }
            if count == 0 { return }
            sent += count; turnBytes += count
            do {
                if try writes.consume(count) {
                    let completed = completions[completionHead]; completionHead += 1
                    if completionHead == completions.count {
                        completions.removeAll(keepingCapacity: true); completionHead = 0
                    } else if completionHead > 32, completionHead * 2 >= completions.count {
                        completions.removeFirst(completionHead); completionHead = 0
                    }
                    completed(nil)
                }
            } catch { close(reason: error.localizedDescription); return }
        }
        stats()
        if !writes.isEmpty, output.hasSpaceAvailable {
            DispatchQueue.main.async { [weak self] in self?.flush() }
        }
    }
    func close(reason: String) {
        dispatchPrecondition(condition: .onQueue(.main))
        guard !stopped else { return }; stopped = true
        openTimeout?.cancel(); openTimeout = nil
        let previous = session; session = nil; accessoryID = nil
        for stream in [previous?.inputStream as Stream?, previous?.outputStream as Stream?].compactMap({ $0 }) {
            stream.delegate = nil; stream.close(); stream.remove(from: .main, forMode: .common)
        }
        let pending = Array(completions.dropFirst(completionHead))
        completions.removeAll(); completionHead = 0; writes.removeAll()
        for completed in pending { completed(HondaUSBError.invalid(reason)) }
        onLog?("USB closed reason=\(reason); received=\(received); sent=\(sent)")
        onClosed?(reason)
    }
    private func stats() {
        guard Date().timeIntervalSince(lastStats) >= 1 else { return }; lastStats = Date()
        onLog?("USB bytes received=\(received); sent=\(sent); pending=\(writes.pendingBytes)")
    }
    func stream(_ aStream: Stream, handle eventCode: Stream.Event) {
        guard !stopped, let active = session,
              aStream === active.inputStream || aStream === active.outputStream else { return }
        switch eventCode {
        case .openCompleted:
            if aStream === active.inputStream { openedInput = true } else { openedOutput = true }
            if openedInput && openedOutput {
                openTimeout?.cancel(); openTimeout = nil
                onLog?("USB EA streams open; waiting for CarLife protocol frames")
            }
            flush()
        case .hasSpaceAvailable: flush()
        case .hasBytesAvailable:
            guard let input = active.inputStream else { return }
            var buffer = [UInt8](repeating: 0, count: 16_384), turnBytes = 0
            while input.hasBytesAvailable, turnBytes < 256 * 1024 {
                let count = input.read(&buffer, maxLength: buffer.count)
                if count < 0 { close(reason: "usb_read_error_\((input.streamError as NSError?)?.code ?? -1)"); return }
                if count == 0 { break }
                received += count; turnBytes += count; onData?(Data(buffer.prefix(count)))
            }
            stats()
        case .errorOccurred: close(reason: "usb_stream_error_\((aStream.streamError as NSError?)?.code ?? -1)")
        case .endEncountered: close(reason: "usb_stream_end")
        default: break
        }
    }
}
