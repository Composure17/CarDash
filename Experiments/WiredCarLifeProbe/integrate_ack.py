"""Integrate the independently tested ACK/state order into isolated hondaplay build sources."""
from pathlib import Path
import argparse

def patch(source):
    p=source/'App/CarLifeOutput.swift'
    s=p.read_text(encoding='utf-8')
    def once(old,new):
        nonlocal s
        if s.count(old)!=1:raise ValueError('Bench patch anchor changed: '+old[:80])
        s=s.replace(old,new,1)
    once('if profile == .hondaV2, message.id == 98343, !hondaStatisticReplied {',
         'if (profile == .hondaV2 || profile == .current), message.id == 98343, !hondaStatisticReplied {')
    once('if profile == .hondaV2 { authAccepted = false; authenticated = false }',
         'if profile == .hondaV2 || profile == .current { authAccepted = false; authenticated = false }')
    once('''        case 98380:
            try require(authAccepted, "unexpected_phase")
            established(reason: CWL("认证通过"))''','''        case 98380:
            if profile == .hondaV2 || profile == .current {
                try require(hondaStatisticReplied || authAccepted, "unexpected_phase")
                if authAnswered && !authAccepted {
                    log?("HU ACK received; phone verification still pending")
                    return
                }
                established(reason: authAnswered ? "phone verification accepted; HU ACK received" : "HU ACK received; no phone challenge observed")
            } else {
                try require(authAccepted, "unexpected_phase")
                established(reason: CWL("认证通过"))
            }''')
    p.write_text(s,encoding='utf-8')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True)
    patch(p.parse_args().source)
