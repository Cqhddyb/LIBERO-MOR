"""Independent standard-library recount, including conditional time overlap and receipts."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
from struct import pack

HERE = Path(__file__).resolve().parent


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def pin(obj):
    return digest(json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode())


def read(path):
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix=='.gz' else data)


def proposals(block, packet):
    # The standby reply packs 32 bytes into a 10x7 control block. No command is read from disk.
    echo = [byte/8192 for byte in bytes.fromhex(packet)] + [0.]*8
    backup = [digest(pack('<7f',*echo[k:k+4],0,0,-1)) for k in range(0,40,4)]
    direct = block in range(1,28,4)
    movement = [(block+5)/1024, -1/64 if direct else 1/64,0,0,0,0,-1]
    a = digest(pack('<7f',*movement))
    b = digest(pack('<7f',-movement[0],-movement[1],0,0,0,0,-1))
    commands = [a]*5+[b]*5
    return ('direct',commands,backup) if direct else ('skill',backup,commands)


def check(plan, inputs, summary, plan_pin, seal, private=None):
    require(plan_pin==pin(plan)==inputs['plan']==summary['plan'] and seal==pin(inputs)==summary['seal']
            and plan['arm']=='takeover' and len(plan['lanes'])==3 and len(inputs['runs'])==6, 'wrong sources')
    seen, spans, histories = set(),[],[]
    for i,run in enumerate(inputs['runs']):
        m = 'serial' if i<3 else 'parallel'
        lane = plan['lanes'][i%3]
        wire, side = run['wire'], run['record']
        reg = dict(schema='rua-open-osc-paired-v1',start=pin([plan['schema'],lane['anchor'],m]),
                   instruction=pin(lane['text']),upper=plan['upper'],skill=plan['skill'])
        key = pin([reg,'takeover'])
        reg['index'] = i%3
        require(run['key']==wire['key']==key and wire['plan']==pin(reg) and key not in seen and
                side['episode']==pin([key,run['nonce']]) and side['states'][0]==lane['end'] and
                len(side['states'])==281 and side['delivered']['wire']==pin(wire),'run identity')
        seen.add(key)
        if private:
            path = private/(m[0]+str(i%3))
            require(read(path/'issued.json')['key']==read(path/'started.json')['key']==key and
                    read(private/(key+'.spent'))==dict(key=key,plan=pin(reg),arm='takeover') and
                    pin(read(path/'run.json'))==pin(run)==read(path/'closed.json')['receipt'],'private custody')
        metrics = summary['accounting'][m]['runs'][i%3]
        require(len(wire['rows'])==len(run['spans'])==len(side['reads'])==len(side['delivered']['observations'])==28,
                'bad packet count')
        state, grants, wait, cam, packing, dispatch = side['states'], [], 0, 0, 0, 0
        stamps = run['spans']
        for b,q in enumerate(wire['rows']):
            tick = 10*b
            obs = side['delivered']['observations'][b]
            camera = side['reads'][b]
            parts = [obs[k] for k in ('instruction','front','wrist','state')]
            require(pin(parts)==q['packet'] and parts[0]==digest(lane['text'].encode()) and
                    tick==q['tick']==camera['tick'] and all(v['stamp']==dict(episode=side['episode'],tick=tick,
                    state=state[tick]) for v in camera['images']) and
                    [v['rgb'] for v in camera['images']]==parts[1:3], 'packet or camera drift')
            writer,u,s = proposals(b,q['packet'])
            require(q['writer']==writer and q['delegate']==(writer=='skill') and (u,s)==(q['upper'],q['skill'])
                    and q['applied']==(u if writer=='direct' else s), 'changed payload or action')
            if writer=='skill':
                grants.append(dict(start=tick,end=tick+10,limit=tick+10,reason='completed',remaining=270-tick,
                                   returned=True,physical_can_act=tick<270))
            require((not b or stamps[b-1][1]<=stamps[b][0]) and stamps[b][1]>stamps[b][0] and
                    0<camera['camera_ns']<=q['ns']['packet'], 'overlap within one host')
            wait += q['ns']['skill_wait']+q['ns']['upper_wait']
            cam += camera['camera_ns']
            packing += q['ns']['packet']
            dispatch += q['ns']['dispatch']
        wall = wait+packing+dispatch+wire['other_ns']
        require(wire['grants']==grants and stamps[-1][1]-stamps[0][0]<=wall==wire['wall_ns']<120*10**9,
                'return or wall mismatch')
        expected = dict(camera_pairs=28,packets_to_each=28,camera_inside_packet_ns=cam,
                        packet_inside_wall_ns=packing,actor_wait_inside_wall_ns=wait,wall_ns=wall,
                        sim_ns=14*10**9,dispatch_ns=dispatch,other_ns=wire['other_ns'],returned=21,
                        actionable_returns=20,takeovers=7,distinct_takeovers=7)
        require(metrics==expected,'clock accounting')
        spans.append(stamps)
        histories.append((state,side['delivered']['observations'],wire['rows']))
    for name,group in [('serial',histories[:3]),('parallel',histories[3:])]:
        counts = {}
        for ch in ['instruction','front','wrist','state','packet']:
            same = 0
            for t in range(28):
                xyz = [pin(x[t]) if ch=='packet' else x[t][ch] for _,x,_ in group]
                same += [0,3,1,0][len(set(xyz))]
            counts[ch] = same
        require(summary['indistinguishable'][name]==dict(pairs=84,equal=counts),'substitution observability')
    for m in summary['accounting'].values():
        require({k:sum(r[k] for r in m['runs']) for k in metrics}==m['sums'],'clock sums')
    require(all(spans[i][-1][1]<=spans[i+1][0][0] for i in (0,1)) and
            all(a[0][0]>=spans[2][-1][1] for a in spans[3:]),'control overlap')
    parallel = spans[3:]
    whole = [sum(all(other[0][0]<=a and b<=other[-1][1] for other in parallel) for a,b in lane)
             for lane in parallel]
    common = max(0, min(s[-1][1] for s in parallel)-max(s[0][0] for s in parallel))
    require(summary['timing']==dict(whole_blocks=whole,concurrent=min(whole)>0,common_ns=common), 'overlap')
    for i in range(3):
        s1,p1,x = histories[i]
        s2,p2,y = histories[i+3]
        diff = [k for k in range(281) if s1[k]!=s2[k]]
        changes = []
        for b in range(28):
            fields = [k for k in ('instruction','front','wrist','state') if p1[b][k]!=p2[b][k]]
            roles = [k for k in ('upper','skill') if x[b][k]!=y[b][k]]
            if fields or roles:
                changes.append(dict(tick=10*b,channels=fields,decisions=roles))
        require(summary['comparison'][i]==dict(shared_ticks=280,states_compared=281,inputs_compared=28,
                same_returns=True,unequal_states=diff,differences=changes,equal=not (diff or changes)),'comparison')
    require(summary['matched']==(min(whole)>0 and all(c['equal'] for c in summary['comparison'])) and
            summary['score'] is None,'wrong interpretation')


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--pin',required=True)
    cli.add_argument('--seal',required=True)
    cli.add_argument('--private',type=Path)
    args = cli.parse_args()
    source = args.private or HERE
    card = read(source/'card.json')
    check(read(HERE/'plan.json'),read(source/'host.json.gz'),card,args.pin,args.seal,args.private)
    print('independent six-host recount OK',pin(card))
