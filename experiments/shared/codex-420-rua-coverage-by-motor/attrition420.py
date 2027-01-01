"""Read-only missing-outcome sensitivity audit. Never dispatch, resume or close the original batch."""
import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import suffix420 as s
from suffix420 import HERE, c, canonical, digest, h, need, read, save, source

BREAK = 'b71370441ef62c2f288680d437c4fdac1797ba8c22ed9655746aac2655716359'
TAIL = 'b843addb89c9fabd8bb2a29c1301fc26090dec2b84ba56690023fbd91fee3f94'
DATA = HERE/'attrition.json.gz'
CARD = HERE/'sensitivity.json'
SEAL = HERE/'attrition.seal.json'


def entered(cat,plans):
    """Validate the frozen partition, including the precise original jobs, before reading outcomes."""
    need(not (HERE/'rest.seal.json').exists() and not (HERE/'rest.json.gz').exists(),'not an interrupted batch')
    later = s.partition(cat,plans['rest'])
    snap = read(HERE/'interruption.json')
    ticket = read(HERE/'suffix.release.json')
    need(digest(snap)==BREAK and digest(ticket)==TAIL and s.release(snap)==ticket and
         snap['ledger']==s.classify(plans,later) and snap['script']==source(Path(s.__file__)) and
         snap['suffix']=={k:digest(v) for k,v in later.items()} and snap['fit']==c.FIT and
         snap['pilot']==read(HERE/'pilot.seal.json')['evidence'] and snap['original']==digest(c.permit(plans,'rest')),
         'changed interruption, ledger, code or tail')
    for phase in c.PHASES:
        need(read(HERE/(phase+'.release.json'))==c.permit(plans,phase),'changed original registration')
    return snap,later


def original(cat,plans):
    starts = {x['id']:x for x in cat['starts']}
    slots = {}
    for phase in c.PHASES:
        for name,plan in plans[phase].items():
            pool,mode = name.split('-')
            for j in s.jobs(plan):
                room = starts[j['pair']]['room']
                exposure = 'covered' if pool==room else 'substitute'
                pos = (j['pair'],j['side'],exposure+'_'+mode)
                need(pos not in slots,'duplicated plan position')
                slots[pos] = (j['key'],room,pool)
    need(len(slots)==len(set(v[0] for v in slots.values()))==192,'wrong original roster')
    return slots


def fragment(start,plan,j,item,fit):
    """Same signal, clock and transport checks, without fabricating a ledger for a missing mate."""
    r,t = item['record'],item['trace']
    need(set(item)=={'record','trace'} and set(r)=={'binding','signals','sim_us','wall_ns','wait_ns'} and
         canonical(r['binding'])==canonical(j) and start['id']==j['pair'] and start['code']=='400', 'bad individual')
    need(all(type(r[k]) is int for k in ('sim_us','wall_ns','wait_ns')) and r['sim_us']==start['ticks']*50000 and
         0<=r['wait_ns']<=r['wall_ns']<start['wall_limit_ns'],'incorrect individual clock')
    transport = h.audit(start,plan['actor'],r,t)
    blocks = t['blocks']
    transport['switch_to_direct'] = sum(a['writer']=='skill' and b['writer']=='direct' for a,b in zip(blocks,blocks[1:]))
    transport['wall_minus_sim_ns'] = r['wall_ns']-r['sim_us']*1000
    k = j['side']
    a,b = h.pairs.judge(start,k,r['signals'])
    mover,ref = start['meanings'][k]
    row = dict(pair=start['id'],side=k,surface=start['room'],mover=mover,reference=ref,
               strict=a['strict'],low_impact=a['low_impact'],nominal=a['nominal20'],opposite=b['strict'],
               touched=a['first_target'] is not None,protected=a['first_other'] is not None,
               released20=a['released20'],ever_lost=a['ever_lost'],lost_at_end=a['lost_at_end'],final_gap_um=a['final_gap_um'])
    c.annotate(start,row,t,fit)
    return row,transport


def position(row):
    return row['pair'],row['side'],row['exposure']+'_'+row['mode']


def validate(slots,items):
    obs = {}
    requests,visual,groups = defaultdict(set),defaultdict(set),defaultdict(set)
    for key,r in items:
        pos = position(r)
        pair,side,cell = pos
        need(pos not in obs and pos in slots and type(side) is int and side in (0,1) and
             slots[pos]==(key,r['surface'],r['pool']) and key!=s.REJECTED and cell in c.CELLS and
             type(r['right_head']) is bool and type(r['strict']) is bool,'unexpected, repeated or invalid observation')
        obs[pos] = r
        requests[pair,side].add((r['packet'],r['surface'],r['mover'],r['reference']))
        visual[pair,side,r['pool']].add(r['right_head'])
        if r['mode']=='routed':
            groups[pair,r['pool']].add(r['group'])
    need(all(len(v)==1 for d in (requests,visual,groups) for v in d.values()),'inconsistent packet or visual selection')
    need(len(slots)==len(obs)+1 and [slots[k][0] for k in slots if k not in obs]==[s.REJECTED], 'wrong missing position')
    return obs


def endpoints(table):
    """At most one unknown. Compute paired differences *before* taking their ordered bounds."""
    ids = {k[0] for k in table}
    need(ids and set(table)=={(i,j,m) for i in ids for j in (0,1) for m in c.CELLS} and
         sum(v is None for v in table.values())<=1 and all(v is None or type(v) is bool for v in table.values()),
         'wrong panel, nonbinary or more than one missing value')
    def count(unknown):
        out = {}
        for cell in c.CELLS:
            bit = {(i,j):(unknown if v is None else v) for (i,j,m),v in table.items() if m==cell}
            out[cell] = dict(strict=sum(bit.values()),both=sum(bit[i,0] and bit[i,1] for i in ids))
        for metric in ('strict','both'):
            a,b,d,e = (out[k][metric] for k in c.CELLS)
            for name,x in dict(coverage_pooled=d-a,coverage_routed=e-b,routing_substitute=b-a,
                               routing_covered=e-d,interaction=(e-d)-(b-a)).items():
                out.setdefault(name,{})[metric] = x
        return out
    lo,hi = count(False),count(True)
    return {k:{j:sorted((v,hi[k][j])) for j,v in obj.items()} for k,obj in lo.items()}


def panel(slots,obs):
    planned = {k:(obs[k]['strict'] if k in obs else None) for k in slots}
    ids = {k[0] for k in planned}
    complete = ids-{k[0] for k,v in planned.items() if v is None}
    subset = [obs[k] for k in planned if k[0] in complete]
    fields = ('strict','nominal','low_impact','opposite','protected','released20','ever_lost','lost_at_end','touched','right_head')
    observed = {}
    for cell in c.CELLS:
        rr = [obs[k] for k in planned if k in obs and k[2]==cell]
        right = [r for r in rr if r['right_head']]
        observed[cell] = dict(known=len(rr),unknown=2*len(ids)-len(rr),right_no_touch=sum(not r['touched'] for r in right),
                              right_touch_failed=sum(r['touched'] and not r['strict'] for r in right),
                              wrong_but_strict=sum(not r['right_head'] and r['strict'] for r in rr),
                              **{k:sum(r[k] for r in rr) for k in fields})
    return dict(planned_per_cell=dict(strict=2*len(ids),both=len(ids)),observed=observed,bounds=endpoints(planned),
                complete_starts=len(complete),descriptive_only=c.summarize(subset) if subset else None)


def report(cat,fit,plans,ev):
    snap,later = entered(cat,plans)
    need(set(ev)=={'closed','suffix','fragments'} and digest(ev['fragments'])==snap['fragments'] and
         {k:digest(v) for k,v in ev['closed'].items()}==snap['closed'] and set(ev['suffix'])==set(later),
         'changed interrupted evidence')
    starts = {r['id']:r for r in cat['starts']}
    pilot = c.check(cat,fit,plans,'pilot')
    totals = Counter(pilot['transport'])
    pilot_keys = [j['key'] for name in c.ARMS for j in s.jobs(plans['pilot'][name])]
    items = list(zip(pilot_keys,pilot['rows'],strict=True))
    for kind,book in (('closed',plans['rest']),('suffix',later)):
        for name,part in ev[kind].items():
            plan = book[name]
            measured = c.surf.verified(cat,plan,digest(plan),part,digest(part))
            totals.update(measured['transport'])
            for j,r,t in zip(s.jobs(plan),measured['rows'],part['traces'],strict=True):
                c.annotate(starts[j['pair']],r,t,fit[name])
                items.append((j['key'],r))
    broken = plans['rest'][s.BROKEN]
    for j,item in zip(s.jobs(broken)[:3],ev['fragments'],strict=True):
        row,stats = fragment(starts[j['pair']],broken,j,item,fit[s.BROKEN])
        totals.update(stats)
        items.append((j['key'],row))
    slots = original(cat,plans)
    obs = validate(slots,items)
    missing, = slots.keys()-obs.keys()
    need(len(items)==totals['episodes']==totals['replays']==totals['switch_to_direct']==191 and
         totals['returned']==totals['delegated']==1910 and totals['ticks']==191*280 and totals['captures']==191*28,
         'wrong transport totals')
    by_room = {room:panel({k:v for k,v in slots.items() if v[1]==room},obs) for room in c.ROOMS[:3]}
    overall = panel(slots,obs)
    need(overall['complete_starts']==23 and all(t['planned_per_cell']==dict(strict=16,both=8) for t in by_room.values()),
         'wrong complete subset or individual surface totals')
    return dict(scope='interrupted-sensitivity-only',complete=False,certified=False,archive=h.ARCHIVE,
                snapshot=BREAK,suffix=TAIL,fit=c.FIT,planned=192,measured=191,unknown=1,missing=list(missing),
                evidence=digest(ev),original_pilot=snap['pilot'],transport=dict(totals),overall=overall,surfaces=by_room)


def collect(cat,fit,plans,root,store):
    snap,later = entered(cat,plans)
    need(digest(read(root/'fit.json'))==c.FIT and digest(read(root/'design.json'))==c.DESIGN and
         all(read(root/(phase+'.spent'))==read(HERE/(phase+'.release.json')) for phase in (*c.PHASES,'suffix')),
         'incorrect private fit or issuance')
    for name in c.ARMS:
        c.validate_actor(root,fit,name)
    need(digest({k:s.sealed(cat,v,store) for k,v in plans['pilot'].items()})==snap['pilot'],'different pilot')
    ev = dict(closed={k:s.sealed(cat,plans['rest'][k],store) for k in s.CLOSED},
              suffix={k:s.sealed(cat,v,store) for k,v in later.items()},
              fragments=s.partial(cat,plans['rest'][s.BROKEN],store))
    card = report(cat,fit,plans,ev)
    raw = (canonical(ev)+'\n').encode('ascii')
    need(not any(x in raw for x in (b'@',b'D:/',b'/data/',b'GPU-',b'.bin',b'\\\\')),'private data')
    need(not any(x.exists() for x in (DATA,CARD,SEAL)),'audit already exported')
    with DATA.open('xb') as out:
        out.write(gzip.compress(raw,mtime=0))
    save(CARD,card)
    save(SEAL,dict(evidence=digest(ev),report=digest(card),reader=source(Path(__file__))))


def verify(cat,fit,plans):
    raw = gzip.decompress(DATA.read_bytes())
    ev = json.loads(raw)
    need(raw==(canonical(ev)+'\n').encode('ascii'),'noncanonical evidence')
    seal = read(SEAL)
    need(seal['evidence']==digest(ev),'wrong evidence seal')
    card = report(cat,fit,plans,ev)
    need(seal==dict(evidence=digest(ev),report=digest(card),reader=source(Path(__file__))) and
         canonical(read(CARD))==canonical(card),'changed reader, report or evidence')
    return card


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path,nargs='?',help='optional 402 ZIP, otherwise rebuild from Git')
    cli.add_argument('--collect',nargs=2,type=Path,metavar=('PRIVATE','STORE'))
    args = cli.parse_args()
    import vla_diag_rua as rua
    cat = rua.catalog('pairs',args.archive)
    fit,plans = c.prepare(cat)
    if args.collect:
        collect(cat,fit,plans,*args.collect)
    card = verify(cat,fit,plans)
    print(digest(card),canonical(dict(missing=card['missing'],bounds=card['overall']['bounds'],transport=card['transport'])))
