
// USB adapter: same CarWithin Session, crypto, video and touch logic as Wi-Fi output.
extension CarLifeOutput {
    func startUSB(accessoryID: Int, width: Int, height: Int, fps: Int) {
        queue.async { [weak self] in
            guard let self else { return }
            self.stopOnQueue(); self.running = true
            self.videoWidth = width; self.videoHeight = height; self.maxFPS = fps
            let run = self.generation
            let transport = HondaUSBTransport()
            self.hondaUSB = transport
            let session = self.makeSession(peer: "Honda USB")
            self.session = session
            for channel in 1...7 {
                let link = Link(channel: channel, writer: { [weak self, weak transport] inner, completed in
                    guard let self, let transport, self.generation == run else {
                        completed(HondaUSBError.invalid("usb_stale_session")); return
                    }
                    do {
                        let wire = try HondaUSBFraming.wrap(inner, channel: channel)
                        DispatchQueue.main.async {
                            transport.write(wire) { [weak self] error in
                                self?.queue.async { completed(error) }
                            }
                        }
                    } catch { completed(error) }
                }, close: { [weak transport] in
                    guard let transport else { return }
                    DispatchQueue.main.async { transport.close(reason: "carlife_session_closed") }
                })
                session.attach(link)
            }
            transport.onLog = { [weak self] message in
                self?.queue.async { [weak self] in
                    guard let self, self.generation == run else { return }; self.log(message)
                }
            }
            transport.onData = { [weak self] data in
                self?.queue.async { [weak self] in
                    guard let self, self.generation == run, self.session === session else { return }
                    do {
                        guard self.hondaUSBBuffer.count + data.count <= HondaUSBFraming.maximumPayload + 32_768 else {
                            throw HondaUSBError.invalid("usb_receive_backlog_limit")
                        }
                        self.hondaUSBBuffer.append(data)
                        while let frame = try HondaUSBFraming.take(from: &self.hondaUSBBuffer) {
                            self.hondaUSBFrames += 1
                            if self.hondaUSBFrames <= 40 || self.hondaUSBFrames % 120 == 0 {
                                self.log("USB RX frame channel=\(frame.channel) id=\(frame.id) bytes=\(frame.inner.count); payload_not_logged")
                            }
                            var inner = frame.inner
                            guard let message = try CarLifeFraming.take(from: &inner, channel: frame.channel), inner.isEmpty else {
                                throw HondaUSBError.invalid("usb_inner_frame_invalid")
                            }
                            try session.receive(message)
                            guard self.session === session, session.active else { return }
                        }
                    } catch {
                        // Only the 8-byte mux header, never credentials, auth payloads or media.
                        let header = self.hondaUSBBuffer.prefix(8).map { String(format: "%02x", $0) }.joined()
                        self.log("USB protocol error=\(error.localizedDescription); outer_header=\(header)")
                        session.close(reason: error.localizedDescription); self.session = nil
                        self.state("有线 CarLife 协议未通过：\(error.localizedDescription)")
                    }
                }
            }
            transport.onClosed = { [weak self] reason in
                self?.queue.async { [weak self] in
                    guard let self, self.generation == run else { return }
                    self.session?.close(reason: reason); self.session = nil
                    self.hondaUSBBuffer.removeAll()
                    self.state("有线 CarLife 已断开：\(reason)，请停止后重新开始")
                }
            }
            let timer = DispatchSource.makeTimerSource(queue: self.queue)
            timer.schedule(deadline: .now() + 1, repeating: 1)
            timer.setEventHandler { [weak self] in
                guard let self, self.generation == run else { return }
                self.session?.tick(); self.checkSession()
            }
            timer.resume(); self.timer = timer
            self.log("USB CarLife adapter enabled; OpenXPlay mux channel:u32be + innerLength:u32be; no Wi-Fi discovery")
            self.state("正在通过 USB 等待车机 CarLife 握手")
            DispatchQueue.main.async { transport.start(accessoryID: accessoryID) }
        }
    }
}
