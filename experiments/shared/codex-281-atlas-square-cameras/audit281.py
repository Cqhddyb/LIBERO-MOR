"""Independently verify software camera evidence and check third-party handovers.

No simulation code, NumPy, models, raw frames or network. The optional event
reader is the unchanged 272 checker; its ledger is not a certified submission.
"""
import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import math
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent/'codex-264-atlas-tabletop-sorting'
ROSTER = 'bdb2958aea5bd3bdb75fb5acb19f04ce9ae3b0c5e7ee67b5927bba858511b2da'
MANIFEST = '3d8068232d615e36648b14184a6123173b0fe4217d7232229b933d290410a281'
OLD_PLAN = '2ffc5e122053b7ecbdd0842469f885de10cfbad9a45663f90fc13702922103ae'
PILOT = 'bdeb791228f062d35823bdf258aa3356324f4e696e59992f1efb22d0ad0f8f61'
REST = 'bd63e5d3c84aed15b2f2d757bbc6ec93fd62158cd9be0fd968c663358d040da4'
SCORER = '42ced183cad093fe65643edae5fa9bb86e4ba9ee7571dfa47925c6d994ec2a23'
FRONT,WRIST = 'agentview','robot0_eye_in_hand'
ROOMS = ('main','kitchen','living','study')
FLOOR = math.ceil(12*(256/96)**2)


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj)==len(pairs),'duplicate JSON field')
    return obj


def dump(value):
    return json.dumps(value,separators=(',',':'),sort_keys=True,allow_nan=False).encode()


def pin(value):
    return sha256(dump(value)).hexdigest()


def read(path):
    require(path.is_file() and not path.is_symlink(),'not a regular input: '+path.name)
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix=='.gz' else raw,object_pairs_hook=unique)


def valid(digest):
    return type(digest) is str and re.fullmatch('[0-9a-f]{64}',digest) and int(digest,16)>0


def inputs():
    plan = read(HERE/'plan.json.gz')
    jobs = read(PARENT/'plan.json')
    evidence = read(PARENT/'cpu.json.gz')
    require(pin(plan)==ROSTER and pin(plan['manifest'])==MANIFEST and pin(jobs)==OLD_PLAN and
            pin(evidence)==plan['physical'] and evidence['plan']==OLD_PLAN and plan['threshold']==FLOOR,
            'wrong roster or reset evidence')
    entries = plan['manifest']['entries']
    jobs = jobs['jobs']
    expected = []
    for e in entries:
        slot = e['slot']
        job,record = jobs[slot],evidence['rows'][slot]
        scene = job['scene']
        room = scene.split('--')[1]
        first,second = record['branches']
        require(slot in evidence['passed'] and room in ROOMS and job['start_id']==e['start']==record['ticket']['start']
                and slot==record['ticket']['slot'] and pin(first)==pin(second)==e['reset'],'wrong reset evidence')
        frame = first['state']
        full = dict(e,scene=scene,room=room,seed=job['seed'],end=frame['end'],trace=frame['trace'])
        key = pin([ROSTER,'square-mesa-visual-v1',full])
        ticket = dict(plan=ROSTER,key=key,slot=slot,request=e['request'],goal=e['goal'])
        expected.append((ticket,full))
    require(len(expected)==604 and len({t['key'] for t,j in expected})==604,'incomplete identities')
    return plan,expected


def capture(row,ticket,job):
    fixed = dict(ticket=ticket,reset=job['reset'],end=job['end'],after=job['end'],trace=job['trace'],
                 samples=0,engine='mesa-llvmpipe')
    sample = row['first']
    require(dump(row)==dump(dict(fixed,first=sample,second=sample)),'order, state, profile or repeat mismatch')
    require(set(sample)=={'mask','views','pixels'} and valid(sample['mask']),'wrong receipt')
    counts = sample['pixels']
    require(type(counts) is list and len(counts)==5 and sum(counts)<=256**2 and
            all(type(n) is int and n>=0 for n in counts),'invalid segmentation')
    cams = sample['views']
    require(set(cams)=={FRONT,WRIST},'missing or unexpected camera')
    for v in cams.values():
        require(set(v)=={'fields','valid_depth','roundtrip_px'} and type(v['valid_depth']) is int and
                v['valid_depth']==256**2 and type(v['roundtrip_px']) is float and 0<=v['roundtrip_px']<1e-5 and
                set(v['fields'])=={'color','depth','K','T','eef_xyzw','fingers'} and
                all(map(valid,v['fields'].values())),'invalid sensor evidence')
    a,b = cams[FRONT]['fields'],cams[WRIST]['fields']
    require(a['eef_xyzw']==b['eef_xyzw'] and a['fingers']==b['fingers'] and a['color']!=b['color'] and
            a['T']!=b['T'] and a['depth']!=b['depth'],'reused camera or different robot')
    return sample


def breakdown(jobs,unseen):
    def census(items):
        rooms = defaultdict(set)
        for x in items:
            rooms[x['semantic']].add(x['room'])
        hist = Counter(map(len,rooms.values()))
        return dict(starts=len(items)//4,requests=len(items),semantics=len(rooms),not_in_262=len(rooms.keys()&unseen),
                    not_in_262_requests=sum(x['semantic'] in unseen for x in items),
                    surfaces_by_meaning={str(i):hist[i] for i in range(1,5)})
    return dict(all=census(jobs),by_room={room:census([j for j in jobs if j['room']==room]) for room in ROOMS})


def recount(plan,expected,rows):
    require(len(rows)==604 and len(expected)==604,'cannot shorten the roster')
    jobs,accepted,denied,frames = [],[],{},{}
    starts,images = [],set()
    for i in range(0,604,4):
        square = expected[i:i+4]
        slot = square[0][0]['slot']
        require([t['goal'] for t,j in square]==['ap-bp','ap-br','ar-bp','ar-br'] and
                all(t['slot']==slot for t,j in square) and slot not in starts,'not one complete start')
        starts.append(slot)
        samples = [capture(rows[i+k],t,j) for k,(t,j) in enumerate(square)]
        require(len(set(map(dump,samples)))==1,'instruction changed a view, mask or reading')
        cams = samples[0]['views']
        front,wrist = (cams[cam]['fields']['color'] for cam in (FRONT,WRIST))
        images.add(front)
        misses = [k for k,v in enumerate(samples[0]['pixels'][:4]) if v<FLOOR]
        if misses:
            denied[str(slot)] = misses
        for t,j in square:
            jobs.append(j)
            if not misses:
                accepted.append(j)
            frames[t['request']] = dict(request=t['request'],reset=j['reset'],front=front,wrist=wrist)
    require(len(frames)==604 and len(images)==151 and starts==sorted(starts),'duplicate starts or photographs')
    new = set(plan['unmeasured'])
    report = dict(schema='square-two-camera-audit-v1',plan=ROSTER,receipts=pin(rows),backend='mesa-llvmpipe',
                  starts=len(starts),requests=len(frames),repeated_view_pairs=len(frames)*2,
                  max_error_px=max(r['second']['views'][c]['roundtrip_px'] for r in rows for c in (FRONT,WRIST)),
                  minimum_front_pixels=FLOOR,minima=list(map(min,zip(*(r['first']['pixels'] for r in rows)))),
                  before=breakdown(jobs,new),admitted=breakdown(accepted,new),below_threshold=denied,
                  accepted_slots=[s for s in starts if str(s) not in denied],native_hardware_gate=None,
                  policy_calls=0,score=None)
    return report,frames


def verified():
    plan,expected = inputs()
    lead,tail = map(read,(HERE/'pilot.json.gz',HERE/'rest.json.gz'))
    require(len(lead)==16 and len(tail)==588 and pin(lead)==PILOT and pin(tail)==REST,'unsealed input')
    report,frames = recount(plan,expected,lead+tail)
    require(dump(report)==dump(read(HERE/'summary.json')),'different camera summary')
    return report,frames


def match(frames,observed,complete):
    require(type(observed) is list and len(observed) in ((604,) if complete else (4,604)),
            'provide one complete square or every request')
    seen,counts = set(),Counter()
    for row in observed:
        q = row['request']
        require(q in frames and q not in seen,'unknown or repeated observation')
        if not complete:
            require(set(row)==set(frames[q]),'unexpected observation fields')
        seen.add(q)
        counts[q.rsplit('--',1)[0]] += 1
        for k,v in frames[q].items():
            require(row[k]==v,'different '+k+' at '+q)
    require(set(counts.values())=={4},'need all four goals at one start')
    return len(counts)


def evaluator():
    path = HERE.parents[2]/'scripts'/'vla_diag_destination_square_audit.py'
    require(not path.is_symlink() and sha256(path.read_bytes().replace(b'\r\n',b'\n')).hexdigest()==SCORER,
            'different 272 event evaluator')
    spec = spec_from_file_location('square272',path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--kit',type=Path,help='unmodified 272 kit directory')
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--probe',type=Path,help='4 or 604 independently measured handovers')
    mode.add_argument('--ledger',type=Path,help='full event log; requires --protocol and --kit')
    p.add_argument('--protocol')
    args = p.parse_args()
    require(bool(args.ledger)==bool(args.protocol) and (not args.ledger or args.kit),'incomplete scoring options')
    report,frames = verified()
    if args.kit:
        api = evaluator()
        manifest = api.verify(args.kit,MANIFEST)
    if args.probe:
        print('Matched full starts:',match(frames,read(args.probe),False),'| boundary only, no score')
    elif args.ledger:
        require(not report['below_threshold'],'ineligible starts: no full score, do not subset')
        ledger = read(args.ledger)
        match(frames,ledger,True)
        result = api.score(manifest,MANIFEST,ledger,args.protocol)
        print(dump(dict(software_receipts=report['receipts'],event_audit=result)).decode())
    else:
        print(dump(report).decode())


if __name__=='__main__':
    main()
