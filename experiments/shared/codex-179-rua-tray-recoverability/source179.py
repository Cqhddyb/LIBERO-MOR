"""Bind a tray hand-back to actual requested and applied commands, not to a task label."""
from __future__ import annotations

from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-176-rua-tray-hybrid'))
import physics176 as room
from physics176 import PLAN, encode, live, need, pc, sha, skill, sim
from peer116 import Hybrid, command_hash, control

PROTOCOL = 'tray-recoverability-179-v1'
SOURCE = '484047cf38f977ec9d2142ec43a8d6538c6e44daad15eba8d182fc265fdadedd'
PINS = '68650595439cf5592170f94121b5fd2c890c2ba40aaeeb6c8388c7b2ef26ac4c'
ACTIONS = ('RETRY','RETRACT')
OPEN = command_hash([control.OPEN]*20)


def stream(physical):
    return [physical[n] for n in ('requested','commands','states')]


def opportunity(source):
    c = PLAN[source['index']]
    need(source['key']==c.key and type(source['fault']) is bool and source['fault']==c.fault and
         len(source['tools'])==2 and all(a in live.wire.OPTIONS[i] for i,a in enumerate(source['tools'])),
         'unavailable route')
    return sha(encode([PROTOCOL,sim.PROFILE,pc.VERSION,room.CONTROLS,c.trial.scene.start(c.init)['start_id'],
                       source['tools'],source['fault'],source['prefixes'],source['requested_prefix']]))


def motion_key(source,action):
    need(action in ACTIONS,'illegal branch')
    return sha(encode([opportunity(source),action,40]))


def checked_tape(path):
    x = np.load(path,allow_pickle=False)
    need(x.dtype==np.float32 and x.shape==(280,7) and np.isfinite(x).all() and np.abs(x).max()<=1,'invalid tape')
    return x


def folder(roots,key):
    locations = [r/key for r in roots if (r/key/'receipt.json').is_file()]
    need(len(locations)==1,'missing or ambiguous tape')
    return locations[0]


def scan(roots):
    """Rebuild the manifest of private tape commitments; no simulation or inference."""
    result = {}
    for c in PLAN:
        src = folder(roots,c.key)
        item = skill.read(src/'receipt.json')
        sim.validate_route(c,item)
        row = item['row']
        physical = row['physical']
        u,v = (checked_tape(src/(n+'.npy')) for n in ('requested','actions'))
        applied = np.stack([live.actuate(x,i,c.fault) for i,x in enumerate(u,1)])
        need(row['key']==c.key and row['replay']==sha(encode(physical)) and np.array_equal(v,applied) and
             command_hash(u)==physical['requested'] and command_hash(v)==physical['commands'] and
             all(command_hash(v[:t])==physical['prefixes'][str(t)][0] for t in (140,220,240)),'unbound source')
        result[c.key] = dict(requested=command_hash(u),prefix=command_hash(u[:240]),first_tail=command_hash(u[240:260]),
                             applied=command_hash(v),replay=row['replay'])
    need(sha(encode(result)+b'\n')==PINS,'command source drift')
    return result
