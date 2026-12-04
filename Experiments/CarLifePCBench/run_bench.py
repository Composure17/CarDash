"""MeshHun HU state machine <-> actual hondaplay Swift session over local TCP.

Only the HU advertised major and requested frame rate are configured for the v2 case.
No simulated CarPlay source; CONNECTED means the HU asked to start video, not that
any real CarPlay picture was generated, decoded, or displayed.
"""
import argparse
import base64
import json
import socket
import subprocess
import sys
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent


def build_peer(source, output):
    code = (source / "App/CarLifeOutput.swift").read_text(encoding="utf-8")
    code = code[code.index("// MARK: - Transport link"):]
    code = code[:code.index("// USB adapter:")]
    prefix = '''import Foundation
import Network
import CryptoKit
import CommonCrypto
import Security
import Darwin
func CWL(_ text:String,_ values:[String]=[]) -> String { text }
struct TouchPoint { let id:Int; let x:Double; let y:Double }
enum CarPlayControl { case home,back,knobPrevious,knobNext,select,playPause,next,previous,siri }
enum VideoCodec { case h264; func nalType(_ data:Data) -> Int { Int((data.first ?? 0)&31) } }
'''
    output.mkdir(parents=True, exist_ok=True)
    path = output / "SwiftPeer.swift"
    path.write_text(prefix + code + (HERE / "SwiftPeer.swift.inc").read_text(encoding="utf-8"), encoding="utf-8")
    subprocess.run(["swiftc", "-parse-as-library", str(source / "App/HondaUSBFraming.swift"), str(path), "-o", str(output / "peer")], check=True)
    return output / "peer"


def bench(executable, major):
    from carlife_pc_tool.core.state_machine import CarLifeStateMachine, HandshakeState
    from carlife_pc_tool.protocol import constants, framing, proto_codec

    server = socket.socket()
    server.bind(("127.0.0.1", 0)); server.listen(1)
    hu_socket = socket.create_connection(server.getsockname())
    md_socket, _ = server.accept(); server.close()
    process = subprocess.Popen([str(executable)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
    trace, errors, states = [], [], []
    ready = threading.Event()
    dimensions = []

    class V2HeadUnit(CarLifeStateMachine):
        def send_protocol_version(self):
            self.set_state(HandshakeState.VERSION_NEGOTIATING)
            value = proto_codec.CarlifeProtocolVersion(majorVersion=2,minorVersion=0)
            return self.send_cmd(constants.MSG_CMD_HU_PROTOCOL_VERSION,value.SerializeToString())

    def to_swift():
        try:
            while True:
                message = framing.read_message(md_socket,1)
                if message is None: break
                service,payload = message
                trace.append({"direction":"HU->MD","id":service})
                raw = framing.pack_message(1,service,payload)
                process.stdin.write(json.dumps({"channel":1,"data":base64.b64encode(raw).decode()})+"\n")
                process.stdin.flush()
        except (OSError,BrokenPipeError,ValueError): pass

    def from_swift():
        try:
            for line in process.stdout:
                value=json.loads(line)
                if value['kind']=='error': errors.append(value['reason']);break
                raw=base64.b64decode(value['data'])
                if value['channel']==1: md_socket.sendall(raw)
        except (OSError,ValueError): pass
        finally:
            try: md_socket.shutdown(socket.SHUT_RDWR)
            except OSError: pass

    def video_ready(w,h,fps):
        dimensions.append([w,h,fps]);ready.set()

    cls = V2HeadUnit if major==2 else CarLifeStateMachine
    hu = cls(hu_socket,on_state_change=states.append,on_log=lambda text,service,payload:trace.append({"direction":"MD->HU" if text.startswith('<') else "HU-TX","id":service}),on_video_ready=video_ready)
    if major==2: hu.video_fps=30
    workers=[threading.Thread(target=to_swift,daemon=True),threading.Thread(target=from_swift,daemon=True)]
    for thread in workers: thread.start()
    hu.start()
    connected=ready.wait(4)
    result={"major":major,"connected":connected,"swift_errors":errors[:],"negotiated_video":dimensions,"states":states[:],"trace":trace[:],"physical_iphone_tested":False,"usb_ea_tested":False,"real_video_tested":False}
    hu.stop()
    try: process.stdin.close()
    except OSError: pass
    try: process.wait(timeout=2)
    except subprocess.TimeoutExpired: process.kill();process.wait()
    md_socket.close()
    for thread in workers: thread.join(timeout=1)
    return result


if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--source',type=Path,required=True)
    p.add_argument('--pc-root',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--require-v2',action='store_true')
    p.add_argument('--require-all',action='store_true')
    a=p.parse_args()
    sys.path.insert(0,str(a.pc_root.resolve().parent))
    peer=build_peer(a.source,a.output)
    results=[bench(peer,major) for major in [2,4]]
    (a.output/'result.json').write_text(json.dumps(results,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print(json.dumps(results,ensure_ascii=True))
    if a.require_v2 and not results[0]['connected']:sys.exit(1)
    if a.require_all and not all(r['connected'] and not r['swift_errors'] for r in results):sys.exit(1)
