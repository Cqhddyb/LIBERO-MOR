"""Validate a single ordered, in-memory relay between an Atlas host and the standard policy worker.

Never start a worker, open a network listener or publish raw packets here. The evaluator must supply
isolated authenticated binary pipes and enforce one attempt per physical key and deployment.
"""
from hashlib import sha256
import math
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import optical302 as o
from optical302 import digest, pin, encode, need, load, SCRIPTS, FIELDS
import vla_diag_atlas_receipts as audit

CALIBRATION = ('warm','direct','next')
OPTICAL = '7b12a071c3c7db5497c3128959c19cecbb0d45e490c72b386801ada950b8a09f'
N, H = 560, 5
SIZE = 256*256*3
RESET = b'{"op":"reset"}\n'


def file(name):
    return load((HERE/name).read_bytes())


def prepare(roster, phase):
    need(phase in ('pair','rest'), 'unexpected split')
    entry = file('entry.json')
    camera = file('optical.json')
    need(pin(camera)==OPTICAL and o.report(roster,camera)['policy_calls']==0, 'unqualified start')
    gate = file('gate.json')
    need(pin(gate)==entry['gate'] and [r['case'] for r in gate['records'][:3]]==list(CALIBRATION), 'warm-up anchor')
    jobs = []
    for slot,(q,j,c) in enumerate(zip(roster.values(),entry['jobs'],camera,strict=True)):
        t = q['task']
        need(t['request_id']==c['request']==j['request'] and audit.trial_key(t,entry['identity'])==j['key'],
             'wrong policy or slot')
        if (slot<2)==(phase=='pair'):
            jobs.append(dict(slot=slot,key=j['key'],request=j['request'],kit=entry['pilot']))
    files = [HERE/v for v in ('gate302.py','optical302.py','paired302.py','host302.py')]
    files += [SCRIPTS/v for v in ('vla_diag.py','vla_diag_worker.py','vla_diag_pi05_chunk.py','vla_diag_atlas_receipts.py')]
    sources = {p.name:digest(p.read_bytes().replace(b'\r\n',b'\n')) for p in files}
    return dict(protocol='dual-host-ordered-pi05-v1',phase=phase,identity=entry['identity'],sources=sources,
                optics=OPTICAL,gate=entry['gate'],tickets=jobs,hz=20,ticks=N,horizon=H,calibration=list(CALIBRATION))


def sequence(roster, assignment):
    for r in file('gate.json')['records'][:3]:
        if r['case']!='next':
            yield None
        yield dict(warm=r, text='Move the toy to the tray.')
    camera = file('optical.json')
    for ticket in assignment['tickets']:
        yield None
        text = roster[ticket['request']]['task']['instruction']
        for query in range(N//H):
            yield dict(text=text,first=camera[ticket['slot']]['first']['packet'] if not query else None)


def read_line(stream):
    raw = stream.readline(8193)
    need(raw.endswith(b'\n') and len(raw)<=8192, 'truncated or unexpected line')
    return raw


def forward(stream, data):
    need(stream.write(data)==len(data), 'short write')
    stream.flush()


def packet(stream, request):
    head = read_line(stream)
    if request is None:
        need(head==RESET,'expected plain reset')
        return head
    need(head==o.header(request['text']), 'wrong text, field, camera order or hidden state')
    pixels = stream.read(2*SIZE)
    need(len(pixels)==2*SIZE,'short RGB pair')
    data = head+pixels
    if 'warm' in request:
        anchor = request['warm']
        need(digest(request['text'].encode())==anchor['prompt'] and
             [digest(pixels[:SIZE]),digest(pixels[SIZE:])]==anchor['rgb'],'calibration input changed')
    elif request['first'] is not None:
        need(digest(data)==request['first'],'first observation mismatch')
    return data


def block(reply):
    need(set(reply)=={'chunk','ms'} and type(reply['ms']) is float and math.isfinite(reply['ms']) and reply['ms']>0,
         'invalid response or elapsed time')
    actions = reply['chunk']
    need(type(actions) is list and len(actions)==H and all(type(row) is list and len(row)==7 for row in actions),
         'expected exactly five actions')
    values = [x for row in actions for x in row]
    need(all(type(v) in (int,float) and -1<=v<=1 for v in values), 'invalid command component')
    return struct.pack('<35f',*values)


def bridge(roster, assignment, host, worker):
    """The two Popen-like endpoints expose binary .stdin and .stdout. One outstanding request only."""
    need(pin(prepare(roster,assignment['phase']))==pin(assignment),'different plan')
    hello = read_line(worker.stdout)
    meta = load(hello)
    expected = dict(name='pi05-libero-JAX',wrist=True,uses_language=True,uses_proprio=False,horizon=H,
                    revision=assignment['identity']['policy'])
    need(pin(meta)==pin(dict(interface=expected,file_sha256=assignment['identity']['adapter'])), 'worker identity')
    forward(host.stdin,hello)
    measurements = []
    warm = []
    for request in sequence(roster,assignment):
        data = packet(host.stdout,request)
        forward(worker.stdin,data)
        answer = read_line(worker.stdout)
        reply = load(answer)
        if request is None:
            need(pin(reply)==pin({'reset':True}),'reset failed')
        else:
            raw = block(reply)
            if 'warm' in request:
                need(digest(raw)==request['warm']['commands'],'different warm-up result')
                warm.append(digest(raw))
            else:
                if request['first'] is not None:
                    measurements.append(dict(packets=[],worker_ms=[]))
                    tape = sha256()
                tape.update(raw)
                m = measurements[-1]
                m['packets'].append(digest(data))
                m['worker_ms'].append(reply['ms'])
                if len(m['packets'])==N//H:
                    m['actions'] = tape.hexdigest()
        forward(host.stdin,answer)
    need(len(measurements)==len(assignment['tickets']) and all('actions' in m for m in measurements), 'missing tail')
    worker.stdin.close()
    host.stdin.close()
    need(worker.stdout.read(1)==host.stdout.read(1)==b'', 'unscheduled request or reply')
    return dict(plan=pin(assignment),warm=warm,trials=measurements)


def verify(roster, phase, results, link):
    assignment = prepare(roster,phase)
    need(set(link)=={'plan','warm','trials'} and link['plan']==pin(assignment) and
         link['warm']==[r['commands'] for r in file('gate.json')['records'][:3]],'wrong service')
    optical = file('optical.json')
    clocks = []
    for row,m,ticket in zip(results,link['trials'],assignment['tickets'],strict=True):
        clocks.append(audit.check(roster[ticket['request']],row,ticket,H))
        ms = m['worker_ms']
        need(set(m)=={'packets','actions','worker_ms'} and m['packets']==row['transport']['packets'] and
             m['packets'][0]==optical[ticket['slot']]['first']['packet'] and m['actions']==row['transport']['actions']
             and len(ms)==N//H and all(type(x) is float and math.isfinite(x) and x>0 for x in ms), 'link mismatch')
        values = sorted(ms)
        for p,observed in zip((.50,.95),row['result']['online']['worker_ms_p50_p95'],strict=True):
            pos = p*(len(values)-1)
            lo = int(pos)
            expected = values[lo]+(pos-lo)*(values[lo+1]-values[lo])
            need(math.isclose(observed,expected,rel_tol=1e-10,abs_tol=1e-9),'different worker timer')
        need(sum(ms)/1000<=clocks[-1]['blocked_s']+1e-6, 'unbilled blocking')
    n = len(results)
    return dict(plan=pin(assignment),receipts=pin(results),link=pin(link),episodes=n,replayed=n,ticks=n*N,
                policy_calls=n*(N//H),warm_calls=len(CALIBRATION),wall_s=sum(c['wall_s'] for c in clocks),
                sim_s=sum(c['sim_s'] for c in clocks),blocked_s=sum(c['blocked_s'] for c in clocks),
                worker_s=sum(sum(m['worker_ms']) for m in link['trials'])/1000,score=None)


if __name__=='__main__':
    import vla_diag_atlas_entry as entries
    panel = entries.inventory('pilot')
    phase, action = sys.argv[1:]
    assignment = prepare(panel,phase)
    if action=='plan':
        print(pin(assignment))
    else:
        need(action=='read','expected plan or read')
        print(encode(verify(panel,phase,file(phase+'-receipts.json'),file(phase+'-link.json'))).decode())
