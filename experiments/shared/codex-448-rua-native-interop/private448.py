"""Read-only organizer transformation. Do not execute a worker, step physics or actuate anything."""
from pathlib import Path
import json
import sys
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read448 as pub
from read448 import need, old, digest
from native446 import run, sha
import vla_diag_rua_native_codec as codec
import vla_diag_rua_native_window as window
from vla_diag_rua_open_control import observe


def typed(blob):
    header, pixels = blob.split(b'\n',1)
    state = json.loads(header)['state']
    obs = {k:np.asarray(state[k],np.float32) for k in codec.STATE}
    obs['instruction'] = state['instruction']
    for k,img in zip(codec.VIEWS,np.frombuffer(pixels,np.uint8).reshape(2,256,256,3),strict=True):
        obs[k] = img.copy()
    return obs


def body(msg):
    # Independent of the encoder. Decode the actual short-length RUA protocol.
    n = int.from_bytes(msg[:4],'little')
    need(0<n<=2048 and len(msg)==4+n+2*256*256*3+36,'invalid worker packet')
    obs = dict(instruction=msg[4:4+n].decode('utf8'))
    frames = np.frombuffer(msg[4+n:-36],np.uint8).reshape(2,256,256,3)
    obs.update(zip(codec.VIEWS,frames,strict=True))
    state = np.frombuffer(msg[-36:],'<f4')
    obs.update(zip(codec.STATE,(state[:3],state[3:7],state[7:]),strict=True))
    return obs


def identity(obs):
    return digest([obs['instruction'],*[sha(obs[k].tobytes()) for k in (*codec.VIEWS,*codec.STATE)]])


def contrast(x):
    # This artificial negative control is never issued to any actuator.
    z = np.where(x>=.5,1,np.where(x<=-.5,-1,0)).astype('<f4')
    changed = x!=z
    loss = {}
    for k, part in zip(pub.GROUPS,(changed[:,:3],changed[:,3:6],changed[:,6:]),strict=True):
        loss[k] = dict(ticks=int(part.any(axis=1).sum()),values=int(part.sum()))
    return dict(loss=loss,ticks=int(changed.any(axis=1).sum()),quantized=sha(z.tobytes()))


def inspect(store):
    u = pub.sealed()
    data = old.a.design()
    need(old.e.original(data,store)==u,'private source differs')
    folder = store/u['motion']['key']
    rows, commands, samples = [], [], []
    def capture(name):
        samples.append((tick,name))
        return converted[name+'_image']
    cache = window.Frames(capture,lambda t,c,p,img:img,version=pub.VERSION,permissions={'rgb':window.VIEWS})
    cache.bind()
    for q in u['stats']['queries']:
        tick = q['t']
        blob = (folder/f'q{tick:03}.spent').read_bytes()
        need(sha(blob)==q['packet'],'changed packet')
        native = typed(blob)
        converted = codec.convert(native,source=codec.NATIVE,target=codec.RUA)
        wires = []
        for _ in range(2):
            frame = {k:converted[k] for k in codec.STATE}
            for k in window.VIEWS:
                frame[k+'_image'] = cache.read(tick,k,'rgb')
            wires.append(window.runtime.wire(observe(converted['instruction'],frame)))
        need(wires[0]==wires[1],'nonidentical fan-out')
        inbound = body(wires[1])
        back = codec.convert(inbound,source=codec.RUA,target=codec.NATIVE)
        need(back['instruction']==native['instruction'] and all(back[k].tobytes()==native[k].tobytes()
              for k in (*codec.VIEWS,*codec.STATE)), 'typed roundtrip mismatch')
        omission = {side:inbound[k].tobytes()!=native[k].tobytes()
                    for side,k in zip(('front','wrist'),codec.VIEWS,strict=True)}
        x,_ = run.decode((folder/f'q{tick:03}.reply').read_bytes(),10)
        block = codec.actions(x,horizon=10)
        packet = window.validate(block,10)
        # Include the float32 -> Python list -> float32 boundary used on submission.
        actual = np.asarray(np.frombuffer(packet,'<f4').reshape(10,7).tolist(),'<f4').tobytes()
        need(x.tobytes()==actual==packet and sha(actual)==q['native'],'action loss')
        commands.append(actual)
        rows.append(dict(t=tick,packet=q['packet'],typed=identity(native),returned=identity(back),
                         continuous=sha(actual),omission=omission,wire=sha(wires[0]),reuse=sha(wires[1]),**contrast(x)))
    need(samples==[(t,k) for t in range(0,280,10) for k in window.VIEWS],'unexpected source read')
    need(b''.join(commands)==(folder/'applied.bin').read_bytes(),'different tape')
    need(not {'torch','robosuite','mujoco','libero'} & set(sys.modules),'unexpected simulator or model import')
    doc = dict(schema=pub.VERSION,source=old.SEAL,implementation=pub.scripts(),rows=rows,
               cache=dict(requests=cache.requests,captures=cache.captures,hits=cache.hits),actions=sha(b''.join(commands)))
    pub.check(doc)
    return doc
