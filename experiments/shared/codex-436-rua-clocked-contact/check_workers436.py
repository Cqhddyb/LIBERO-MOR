"""Synthetic packets only; exercise the two isolated known workers without touching an environment."""
from pathlib import Path
import sys
from time import perf_counter_ns
sys.path.insert(0,str(Path(__file__).resolve().parent))
from study436 import gate, contact, locked, runtime, sha, need
from vla_diag_pair_runtime import peer


def check(folder):
    plan,defs,_ = locked(contact.catalog())
    actor = plan['native']['actor']
    up,sk = folder/'upper.py',folder/'skill.py'
    runtime.files_ok(plan,up,sk,folder/'motor.bin')
    seen = []
    for j,name in enumerate(('butter','chocolate pudding')):
        for z,n in enumerate(('once','twice')):
            text = f'touch only the {name} with a finger {n} artificial sentinel'.encode()
            with peer(up,actor['upper'],10) as upper,peer(sk,actor['skill'],10) as skill:
                row = []
                for i,expected in enumerate(defs['blocks'][j*2+z]):
                    packet = len(text).to_bytes(4,'little')+text+bytes([i])*(256*256*6+36)
                    deadline = perf_counter_ns()+5_000_000_000
                    a,_ = upper(packet,deadline)
                    need((a is None)==(i<(12,23)[z]), 'wrong delegate')
                    if a is None:
                        a,_ = skill(packet,deadline)
                    need(sha(a.tobytes())==expected,'proposal mismatch')
                    row.append(expected)
                seen.append(len(row))
    print('synthetic only',seen)


if __name__=='__main__':
    check(Path(sys.argv[1]).resolve(strict=True))
