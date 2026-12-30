"""Rebuild the two evaluator ledgers from public, already closed trials. No policy calls."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import roster334 as rs
from roster334 import pin, require, load, save, HERE, SHARED
from crossed334 import FIELDS, score
from audit334 import verify

PLANS = {'native':'c7b3b64df24ed2e283447bb364fddcee4b9fe2cb1d8318deb8932c6760501999','rua':'5e43b594e473f9f9e6f946f3e2e3c109d983b42767e34fc268b6e37a042e379f'}
PANEL = '34b865a29b442a2c5ea99ea5c4ac373f60f4ea9a7c3c2707beefcd9d5eae7590'


def native(plan):
    sys.path.insert(0,str(rs.BASE))
    import audit278
    audit278.verify()
    base,events = load(rs.BASE/'plan.json.gz'),load(rs.BASE/'events.json.gz')
    require(pin(events)==PANEL and pin(rs.native.score(base,rs.ATLAS,events))==audit278.LOCKS['card.json'],
            'archived outcomes changed')
    _,data = rs.native.bind(base,rs.ATLAS,events)
    peers, sources = {},{}
    for who in plan['peers']:
        values = peers[who] = {}
        sources[who] = pin([PANEL,base['peers'][who]])
        for r in plan['rows']:
            require(len({data[who][k]['reset'] for k in r['ids']})==1,'different measured starts')
            for k in r['ids']:
                e = data[who][k]
                values[k] = dict(strict=e['strict'],ever=e['first'] is not None,low_impact=e['tolerant'],
                                 first_pass=e['quality']['first_pass'],low_regrasp=e['quality']['with_regrasp'])
    return dict(plan=pin(plan),peers=peers,sources=sources,required=None)


def rua(plan):
    sys.path.insert(0,str(SHARED/'codex-313-rua-required-switch'))
    import audit313 as old
    prior = old.audit()
    require(pin(prior)==pin(load(old.HERE/'transfer.json')) and prior['prior']==old.PRIOR,'old pair audit changed')
    left,_,ctrl = old.raw.inputs('transfer')
    right = old.paired.named.read('transfer.json.gz')['submission']['records']
    q = rs.questions.public()[16:]
    peers, sources, reference = {},{},{}
    for who,stream in zip(plan['peers'],(left,right),strict=True):
        values = peers[who] = {}
        sources[who] = pin(stream)
        require(sources[who]==prior['participants'][who]['ledger'],'live ledger changed')
        for i,(ask,row) in enumerate(zip(q,stream,strict=True)):
            key = ask['question']  # evaluator join key; the two interfaces have distinct worker questions
            ds,z = old.sw.readout(row)
            end = row['receipt']['outcome']
            values[key] = dict(valid=end is not None,route_ok=z['second_ok'],
                               retry={'true':True,'false':False,'INVALID':None}[ds[0]],
                               **{m:z[m] for m in FIELDS['rua']})
            if who=='boolean':
                start = (i//2)*4
                tab = {v['ticket']['arm']:old.raw.physical(v,ask['goal']) for v in ctrl[start:start+4]}
                reference[key] = old.sw.reference(ask,tab)
    # Derive opportunities without referring to any participant answer or final score.
    required = []
    for row in plan['rows']:
        x,y = [reference[k] for k in row['ids']]
        require(x['slot']==y['slot'] and x['goal']==y['goal']==row['task'] and
                (x['initial'],y['initial'])==rs.BRANCHES,'unmatched returns')
        required.append({m:int(y['start']=='ready') if old.sw.category(x,y,m)=='must_switch' else None
                         for m in FIELDS['rua']})
    return dict(plan=pin(plan),peers=peers,sources=sources,required=required)


def margins(plan,report):
    # Check the intersection and the unique row denominator, not the reuse-weighted total.
    if plan['track']=='native':
        older = load(SHARED/'codex-298-atlas-partner-triangle'/'card.json')
        fields = dict(strict='strict',ever='ever_strict',low_impact='tolerant',first_pass='first_pass')
        for who,prev in zip(plan['peers'],older['policies'],strict=True):
            for m,old in fields.items():
                u,v = report['metrics'][m]['by_peer'][who],prev['metrics'][old]
                require((u['original']['yes'],u['complete_rows']['yes'])==
                        (v['passed'],v['directions_per_edge'][2]),'changed native margin')
    else:
        older = load(SHARED/'codex-313-rua-required-switch'/'transfer.json')
        for who in plan['peers']:
            for m,prev in older['participants'][who]['outcomes'].items():
                metric = report['metrics'][m]
                z = metric['by_peer'][who]
                pair = prev['fixed_instruction']
                require(z['original']['yes']==prev['finished'] and z['complete_rows']['yes']==pair['both_finished']
                        and metric['switch']['required_rows']==pair['required']['n'],'changed delegation margin')


if __name__=='__main__':
    require(sys.argv[1:] in (['--write'],['--verify']),'use --write or --verify')
    outputs = {}
    for plan in rs.build():
        name = plan['track']
        require(pin(plan)==PLANS[name]==pin(load(HERE/(name+'-plan.json.gz'))),'unregistered design')
        e = (rua if name=='rua' else native)(plan)
        result = score(plan,e,PLANS[name],pin(e))
        margins(plan,result)
        verify(plan,e,result)
        outputs[name+'-events.json.gz'] = e
        outputs[name+'-card.json'] = result
    for suffix,obj in outputs.items():
        dest = HERE/suffix
        if sys.argv[1:]==['--write']:
            save(dest,obj)
        require(pin(load(dest))==pin(obj),'output mismatch')
        print(suffix,pin(obj))
