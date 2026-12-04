
@main struct HondaV2SessionSmoke {
    static var count = 0
    static func check(_ ok: Bool, _ reason: String) {
        count += 1; if !ok { fatalError(reason) }
    }
    static func main() throws {
        var sent: [CarLifeMessage] = []
        func newSession() -> Session {
            let session = Session(peer: "Honda USB", width: 1280, height: 720, maxFPS: 30)
            for channel in 1...7 {
                session.attach(Link(channel: channel, writer: { bytes, done in
                    do {
                        var bytes = bytes
                        if let message = try CarLifeFraming.take(from: &bytes, channel: channel) { sent.append(message) }
                        done(nil)
                    } catch { done(error) }
                }, close: {}))
            }
            return session
        }
        func message(_ id: Int, _ body: Data = Data()) -> CarLifeMessage { CarLifeMessage(channel: 1, id: id, payload: body) }
        let version = Data([8,2,16,0]) // synthetic v2.0; report logged major=2, not the raw body/minor
        let s = newSession()
        try s.receive(message(98305, version))
        check(sent.map(\.id) == [65538,65563,65560,65540], "v2 MATCH/startup/MD_INFO order")
        check(sent[0].payload == Data([8,1]), "v2 match status golden bytes")
        let info = try CarLifeProto(parsing: sent.last!.payload)
        check(info.text(1) == "iOS" && info.text(4) == "OpenXPlay" && info.text(14) == "Relay" && info.text(20) == "1", "exact transmitted identity")
        try s.receive(message(98305, version)); check(sent.count == 4, "duplicate version retains handshake")
        try s.receive(message(98307)); check(sent.count == 4, "HU_INFO does not duplicate MD_INFO")
        try s.receive(message(98343))
        check(sent[4].id == 65611 && sent[4].payload == Data([8,1]), "statistic accepts HU independently")
        check(sent[5].id == 65574, "idle module state")
        try s.receive(message(98343)); check(sent.count == 6, "duplicate statistic is idempotent")
        try s.receive(message(98380))
        check(s.authenticated, "pure HU ACK advances no-challenge v2 handshake")
        let initVideo = CarLifeProtoWriter().number(1,1280).number(2,720).number(3,0).data
        try s.receive(message(98311, initVideo))
        check(s.authenticated && sent.last?.id == 65544, "v2 no-challenge video negotiation")
        check(try CarLifeProto(parsing: sent.last!.payload).number(3) == 30, "zero FPS defaults to 30")
        try s.receive(message(98313))
        s.video(picture:[Data([0x65,1])], keyframe:true, parameterSets:[Data([0x67,1]),Data([0x68,1])])
        check(sent.last?.channel == 2 && sent.last?.id == 131073, "video sent on multiplexed channel2")
        check(sent.last?.payload == Data([0,0,0,1,0x67,1,0,0,0,1,0x68,1,0,0,0,1,0x65,1]), "Annex B SPS/PPS/IDR golden")
        let a = newSession(); sent.removeAll()
        try a.receive(message(98305, version))
        try a.receive(message(98343))
        try a.receive(message(98376, CarLifeProtoWriter().text(1,"2.0;nonce;ignored").data))
        check(sent.last?.id == 65609, "phone challenge response")
        let hash = Insecure.MD5.hash(data: Data("CARLIFEOpenXPlayRelay1nonce".utf8)).map { String(format:"%02x",$0) }.joined()
        check(try CarLifeProto(parsing: sent.last!.payload).text(1) == hash, "nonce stops at second semicolon")
        try a.receive(message(98380))
        check(!a.authenticated, "HU ACK cannot bypass pending phone verification")
        do { try a.receive(message(98311,initVideo)); check(false,"pending challenge must block video") } catch { check(true,"pending challenge rejected") }
        try a.receive(message(98378,Data([8,1]))); check(a.authenticated,"positive HU verification")
        try a.receive(message(98376,CarLifeProtoWriter().text(1,"2.0;new-challenge").data))
        check(!a.authenticated,"new challenge invalidates previous acceptance")
        do { try a.receive(message(98311,initVideo)); check(false,"stale acceptance must not unlock video") } catch { check(true,"new challenge blocks video until new result") }
        try a.receive(message(98378,Data([8,1])));check(a.authenticated,"new challenge accepted independently")
        let bad = newSession(); try bad.receive(message(98305,version))
        do { try bad.receive(message(98378,Data([8,0]))); check(false,"negative verification accepted") } catch { check(true,"negative result rejected") }
        check(!bad.authenticated,"negative result leaves session unauthenticated")
        check(try CarLifeCrypto.authenticate(brand:"qti",model:"TBox Ultra 1",sdk:"35",challenge:"2.0;2026-10-14-12-01-33") == "e330041700aabf8c288c329b01bd6beb", "independent reference checksum vector")
        check(try CarLifeCrypto.authenticate(brand:"品牌",model:"盒子😀",sdk:"35",challenge:"2.0;n\u{0}x") == "2c14a1c1c1f182d7dcd61333667bdb22", "independent JNI modified UTF8 vector")
        for major in [1,3,4] {
            let previous = newSession();sent.removeAll()
            try previous.receive(message(98305,CarLifeProtoWriter().number(1,Int64(major)).number(2,0).data))
            check(sent.count == 1 && sent[0].id == 65538, "existing profile version response preserved")
            if major != 1 {
                try previous.receive(message(98343))
                check(sent.contains(where: { $0.id == 65611 }), "current profile acknowledges statistics")
                try previous.receive(message(98380))
                check(previous.authenticated, "current profile handles pure HU ACK without a challenge")
                try previous.receive(message(98376,CarLifeProtoWriter().text(1,"2.0;reauth").data))
                check(!previous.authenticated,"current profile new challenge invalidates readiness")
                try previous.receive(message(98380))
                check(!previous.authenticated,"current profile ACK cannot unlock pending challenge")
                do { try previous.receive(message(98311,initVideo));check(false,"current pending verification unlocked video") } catch { check(true,"current pending verification blocks video") }
                do { try previous.receive(message(98378,Data([8,0])));check(false,"current negative verification accepted") } catch { check(true,"current negative verification rejected") }
            }
        }
        for challenge in ["1.0;rsa", "2.0;", "2.0;;nonce"] {
            do { _ = try CarLifeCrypto.authenticate(brand:"OpenXPlay",model:"Relay",sdk:"1",challenge:challenge);check(false,"unsupported challenge") } catch { check(true,"unsupported challenge rejected") }
        }
        print("Honda actual v2 session checks passed: \(count)")
    }
}
