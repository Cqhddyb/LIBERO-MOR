"""Join the pinned design to its historical native receipts; never start a worker."""
import argparse
import gzip
from math import isclose
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from plan278 import HERE,ROOT,MODELS,census,locked,require,pin,encode
import vla_diag_atlas_outcomes as scorer
sys.path.insert(0,str(ROOT/'codex-233-atlas-native-joint-coverage'))
import source233 as source

PLAN = '4c572ffe7338d5bd293e898eade8fc927115579da34744743e27577789dd9f54'


def window(c,stop):
    if stop is None:
        require(c is None,'invented completion clock')
        return None
    sim,wall,blocked = c['sim_s'],c['wall_s'],c['blocked_s']
    require(c['ticks']==stop and abs(sim-stop/20)<1e-6 and 0<blocked<=wall and
            c['request_sum_s']==c['request_union_s']==blocked and
            c['inflight_calls']==c['nonblocking_inflight_s']==0 and
            isclose(c['wall_minus_sim_s'],wall-sim,abs_tol=1e-9),'not a clean lockstep clock')
    return dict(ticks=stop,calls=c['complete_calls'],wall_ns=round(wall*1e9),blocked_ns=round(blocked*1e9))


def event(rid,proof,row,first,flags,n):
    clock = row['online']['clock']
    require(flags['followed']==(first is not None and first+20<=n) and pin(row['physical'])==row['replay'],
            'follow-up or physical evidence drift')
    return dict(request=rid,key=row.get('ticket',row)['key'],raw=pin(row),replay=row['replay'],
                reset=pin(source.observation(proof)),strict=flags['strict'],tolerant=flags['tolerant'],
                other_run3=flags['other_run3'],strict20=flags['strict20'] if flags['followed'] else None,
                quality={k:flags[k] for k in scorer.TAGS} if n==280 else None,
                full=window(clock['full'],n),first=window(clock['first_strict'],first))


def placed(t,proof,row,flags):
    meta = t.scene.compile(t.init,t.goal)[0]
    term = row['physical']['process']['terminal']
    require(all(flags[k]==term[k] for k in ('strict','strict20','followed','other_run3')) and
            flags['tolerant']==row['physical']['process']['quality']['tolerant'],'altered archived verdict')
    return event(meta['request_id'],proof,row,term['strict_first'],flags,term['horizon'])


def high(panels,peer):
    for source_id,(plan,stamp,doc) in zip(('172/174','177/182'),panels,strict=True):
        require(plan['identity']==peer['identity'] and plan['horizon']==peer['block'] and
                source.components.score(plan,stamp,doc)['complete'],'unverified upper workspace panel')
        tasks = source.components.index(plan,stamp)
        for item in doc['rows']:
            result = item['result']
            t,n,proof = tasks[result['key']]
            require(item['proof']==proof,'different reset')
            flags = source.components.validate(t,n,proof,result,plan)
            yield source_id if n==280 else '244',placed(t,proof,result,flags)


def lower(name,peer):
    low = source.pack.previous
    mod = source.p.first if name=='molmo' else source.p.second
    card,items = (low.original.recount() if name=='molmo' else low.original.recount(low.p,low.PLAN,low.PILOT))
    spec,stamp = mod.locked()
    require(not card['missing'] and card['plan']==stamp and spec['identity']==peer['identity'] and
            spec['horizon']==peer['block'] and len(items)==240,'changed low controls')
    for i in range(len(spec['keys'])):
        trial,proof,ticket = source.p.first.branch((spec,stamp),i)
        flags,result = items[trial]
        require(ticket['key']==result['key'],'wrong low request')
        yield '190/191' if trial.budget==280 else '244',placed(trial,proof,result,flags)


def packing(name):
    pack = census.closed.pack
    for i,(row,details) in census.closed.shared_rows(name,'full').items():
        job = next(j for j in pack.roster()['jobs'] if j['index']==i)
        yield '244',event(job['request'],job['proof'],row,details['first'],details['flags'],560)


def complement(name,records):
    extra = census.extra
    spec = extra.roster()
    for i,ref in enumerate(spec['rows']):
        row = records[i]
        flags = extra.check(spec,name,i,row)
        yield '245',event(ref['request'],ref['expected'],row,flags['first_strict'],flags,560)


def collect(plan):
    roster = scorer.index(plan,PLAN)
    earlier = source.original
    left,first,_ = earlier.sources()
    report,_,second,_ = earlier.collect(earlier.first.load(earlier.HERE))
    require(report['complete'] and report['bindings']==source.read(earlier.HERE/'card.json')['bindings'],
            'changed upper workspace evidence')
    extra = census.extra
    n,chain,parts = extra.inventory.accepted(extra.HERE,extra.CHAIN)
    require(n==16 and chain==extra.CHAIN,'incomplete complement')
    # The historical projection applies to 410 split requests, not to the 74 later shared receipts.
    previous = census.closed.native
    archive = previous.select(previous.source(),'full')
    taskset = census.closed.selected('full')
    results = {}
    for name in MODELS:
        peer = plan['peers'][name]
        panels = left if name=='tbd' else (first,second)
        records = {}
        old,_ = census.closed.measured(taskset,'full',name)
        for part in (high(panels,peer),lower(name,peer),packing(name),complement(name,parts[name])):
            for origin,item in part:
                k = item['request']
                require(k not in records and k in roster and roster[k]['source']==origin,'wrong slot or duplicate')
                if origin=='244':
                    group,ref = archive[name][k]
                    require(all(item[m]==old[k][m] for m in ('strict','tolerant')) and item['key']==ref['key'],
                            '244 outcome drift')
                    if group!='shared':
                        require(item['raw']==ref['raw'] and item['replay']==ref['replay'],'changed split trial')
                scorer.check(roster[k],peer,item)
                records[k] = item
        require(records.keys()==roster.keys(),'changed paired coverage')
        results[name] = [records[k] for k in sorted(records)]
    return dict(plan=PLAN,observations=results)


def verify(save=False):
    plan = locked()
    log = collect(plan)
    out = scorer.score(plan,PLAN,log)
    for path,doc in [(HERE/'events.json.gz',log),(HERE/'card.json',out)]:
        if save:
            raw = encode(doc)+b'\n'
            with path.open('xb') as f:
                f.write(gzip.compress(raw,mtime=0) if path.suffix=='.gz' else raw)
        require(encode(scorer.read(path))==encode(doc),'different '+path.name)
    scorer.display(out)
    print('events',pin(log),'card',pin(out))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    verify(ap.parse_args().write)
