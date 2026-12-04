
@main struct PCBenchPeer {
    static func emit(_ object: [String: Any]) {
        let data = try! JSONSerialization.data(withJSONObject: object)
        FileHandle.standardOutput.write(data + Data([10]))
    }
    static func main() {
        // Same session implementation as the iPhone build; no iAP2/EA or video-source emulation.
        let session = Session(peer: "Honda USB", width: 1280, height: 720, maxFPS: 30)
        for channel in 1...7 {
            session.attach(Link(channel:channel,writer:{ data, done in
                emit(["kind":"frame","channel":channel,"data":data.base64EncodedString()]);done(nil)
            },close:{}))
        }
        while let line = readLine() {
            do {
                guard let data = line.data(using:.utf8),
                      let value = try JSONSerialization.jsonObject(with:data) as? [String:Any],
                      let channel = value["channel"] as? Int,
                      let encoded = value["data"] as? String,
                      var bytes = Data(base64Encoded:encoded) else { break }
                while let message = try CarLifeFraming.take(from:&bytes,channel:channel) { try session.receive(message) }
            } catch {
                emit(["kind":"error","reason":error.localizedDescription]);break
            }
        }
        session.close(reason:"PC bench finished")
    }
}
