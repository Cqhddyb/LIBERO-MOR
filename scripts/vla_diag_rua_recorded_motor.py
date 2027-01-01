"""Fixed native episode -> real RUA lookup processes -> exact control bytes. Never issue a policy call.

For the trusted organizer, not an autonomous policy. The source must already have a pinned
identity, packet/response commitments and an independent action tape. Only decisions, not
intermediate sensor frames, are replayed. No rendering, physics step or timing claim here.
"""
from contextlib import ExitStack
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory

import numpy as np

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0,str(SCRIPTS))
import vla_diag_rua_motor_parity as fixed
import vla_diag_rua_native_codec as codec
import vla_diag_lift_native as native
from vla_diag_rua_motor_parity import window as w, need, digest, canonical, sha, save, source

VERSION = 'rua-recorded-native-stream-v1'


def unpack(blob,text,screen=None):
    native.validate_packet(blob,text,screen)
    header,pixels = blob.split(b'\n',1)
    fields = json.loads(header)['state']
    front,wrist = np.frombuffer(pixels,np.uint8).reshape(2,256,256,3)
    obs = {name:np.asarray(fields[name],np.float32) for name in codec.STATE}
    obs.update(instruction=text,agentview_image=front,robot0_eye_in_hand_image=wrist)
    converted = codec.convert(obs,source=codec.NATIVE,target=codec.RUA)
    # Compute the lookup key from the original worker input, NOT the result of the conversion.
    utf = text.encode('utf8')
    key = sha(struct.pack('<I',len(utf))+utf+pixels+struct.pack('<9f',*(x for k in codec.STATE for x in fields[k])))
    return key,converted


def inputs(folder,text,screen,width,stats,reference):
    w.horizons(width,width)
    need(len(reference)==w.N*28 and sha(reference)==stats['commands'],'wrong physical reference')
    obs,lookup,blocks = {},{},[]
    for i,((t,n),q) in enumerate(zip(native.schedule(width),stats['queries'],strict=True)):
        blob = (folder/f'q{t:03}.spent').read_bytes()
        key,obs[t] = unpack(blob,text,None if t else screen)
        need(q['packet']==sha(blob) and q['t']==t and q['used']==n and key not in lookup,
             'wrong packet, duplicate input or order')
        x,ns = native.decode((folder/f'q{t:03}.reply').read_bytes(),width)
        raw = w.validate(x,width)
        need(q['model_ns']==ns and q['native']==sha(raw) and raw[:n*28]==reference[t*28:(t+n)*28],
             'changed native proposal or application')
        blocks.append(raw)
        lookup[key] = [i,x.tolist()]
    need(all(stats[k]==v for k,v in native.transport(blocks,reference,width).items()),'native tape drift')
    return obs,lookup,b''.join(blocks)


def path(name,width,obs,expected,upper,skill):
    """Collect the bytes actually received by the writer. Never just return the expected tape."""
    need(name in fixed.ROUTES and (name=='direct')==(skill is None),'wrong role set')
    shots,actual,proposals,grants,writers = [],[],[],[],[]
    text = obs[0]['instruction']
    current = obs[0]

    def capture(camera):
        shots.append((len(actual),camera))
        return current[camera+'_image']

    def accept(command):
        k = len(actual)
        received = command.astype('<f4',copy=False).tobytes()
        need(received==expected[k*28:(k+1)*28],'delivered bytes differ')
        actual.append(received)
        # No observations are requested at intermediate ticks. This is only a byte sink.
        return obs.get(k+1,current)

    def packet(t):
        frame = {k:current[k] for k in codec.STATE}
        for camera in w.VIEWS:
            frame[camera+'_image'] = host.read(camera,frame=t,profile='rgb')
        return w.runtime.wire(w.observe(text,frame))

    frames = w.Frames(capture,lambda t,c,p,x:x,version=VERSION,permissions={'rgb':w.VIEWS})
    deadline = w.now()+w.LIMIT
    host = w.CommandWindow(text,current,accept,budget=w.N,wall_ns=w.LIMIT,frames=frames,clock=w.now)
    for index,(t,n) in enumerate(native.schedule(width)):
        current = obs[t]
        need(current['instruction']==text and host.tick==t,'changed instruction or tick')
        wire = packet(t)
        block,_ = upper(wire,deadline)
        delegated = name=='delegate' or name=='alternate' and index%2==0
        need((block is None)==delegated,'unexpected writer')
        writer = 'skill' if delegated else 'direct'
        if delegated:
            other = packet(t)
            need(wire==other,'same frame changed on delegation')
            block,_ = skill(other,deadline)
            grants.append(dict(start=t,end=t+n,limit=t+n,remaining=w.N-t-n,reason='completed',
                               returned=True,physical_can_act=t+n<w.N))
        proposal = w.validate(block,width)
        need(proposal==expected[t*28:(t+width)*28],'changed proposal including unused tail')
        token = host.issue(writer,n,frame=t)
        reply = host.submit(token,block[:n].tolist())
        need(host.status(token)==reply and reply['status']=='completed' and not reply['wall_reached'] and
             reply['executed']==reply['acknowledged']==n and host.tick==len(actual)==t+n,'incomplete handover')
        writers.append(writer)
        proposals.append(proposal)
    tape = b''.join(actual)
    report = fixed.expected(width,name,expected)
    need(tape==expected[:w.N*28] and b''.join(proposals)==expected and host.grants==grants and
         len(grants)==report['returns'] and shots==[(t,k) for t in range(0,w.N,width) for k in w.VIEWS] and
         report['camera']==dict(requests=frames.requests,hits=frames.hits,captures=frames.captures) and
         sum(a=='skill' and b=='direct' for a,b in zip(writers,writers[1:]))==report['next_direct'],
         'wrong grant/capture schedule or applied tape')
    return report,tape


def replay(folder,text,screen,width,stats,reference):
    obs,lookup,expected = inputs(folder,text,screen,width,stats,reference)
    reports = {}
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        save(root/'motor.json',lookup)
        for src,names in ((fixed.CODEC,[fixed.CODEC.name]),(fixed.HELPER,[f'{x}.py' for x in (*fixed.ROUTES,'skill')])):
            raw = src.read_bytes().replace(b'\r\n',b'\n')
            need(sha(raw)==source(src),'lookup changed')
            for name in names:
                with (root/name).open('xb') as f:
                    f.write(raw)
        def peer(role):
            return w.runtime.peer(root/(role+'.py'),source(fixed.HELPER),width)
        for route in fixed.ROUTES:
            with ExitStack() as stack:
                upper = stack.enter_context(peer(route))
                lower = None if route=='direct' else stack.enter_context(peer('skill'))
                reports[route],tape = path(route,width,obs,expected,upper,lower)
                need(tape==reference,'different application')
                if route=='alternate':
                    alternating = tape
    return dict(version=VERSION,typed_sequence=digest(list(lookup)),routes=reports),alternating
