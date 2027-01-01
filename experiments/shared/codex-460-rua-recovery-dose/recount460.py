"""Independent final-window and action-choice recount. Standard library only; no host imports."""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
PREVIOUS = {404:'crossed-reference-parity',406:'contact-retry',413:'live-takeover',416:'translation-gain'}
ARCHIVE = '1c971ee0251940ed9b0808fcbf609be060449008877dcd3d270a55bc14e66dfb'
NATIVE = '3ab3e918a72552487a0baf406544f6a03783964f4f4b4821bec0aa3bc68c0bb9'


def require(ok):
    if not ok:
        raise ValueError('inconsistent closed recovery evidence')


def read(path):
    return json.loads(path.read_bytes())


def pin(obj):
    return sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def folder(number):
    return HERE.parent/f'codex-{number}-rua-{PREVIOUS[number]}'


def receipt(path, phase):
    raw = gzip.decompress((path/(phase+'.json.gz')).read_bytes())
    value = json.loads(raw)
    require(pin(value)==read(path/(phase+'.seal.json'))['evidence'])
    return value


def judge(rows,side,delta):
    """Physical order: first two objects protected, third is pushed. No role permutation."""
    require(len(rows)==280 and side in (0,1) and 70_000<=abs(delta)<=130_000)
    last = rows[-20:]
    nominal = all(r[15]==1<<side for r in last)
    relation = all(abs(r[8]-r[4*side]-delta)<=20_000 for r in last)
    release = relation and all(abs(r[8]-delta)<=20_000 and abs(r[9])<=20_000
                               and r[14]==7 and r[12]==0 for r in last)
    safe = all(abs(r[10])<=5000 and max(r[3],r[7],r[11])<=10_000 and
               all(sum(x*x for x in r[i:i+3])<=10_000**2 for i in (0,4)) for r in rows)
    touch = sum(r[8]-(rows[i-1][8] if i else 0) for i,r in enumerate(rows) if r[12]&4)
    observed = safe and release and (touch if delta>0 else -touch)>=1000
    contacts = sum(bool(r[12]&3) for r in rows)
    return dict(strict=observed and contacts==0,low_impact=observed and contacts<=2,
                relation20=relation,released20=release,nominal20=nominal,protected=contacts>0,
                final_gap_um=delta+rows[-1][4*side]-rows[-1][8])


def recount(archive, report):
    raw = archive.read_bytes()
    require(sha256(raw).hexdigest()==ARCHIVE and pin(report)==NATIVE)
    with ZipFile(BytesIO(raw)) as f:
        starts = {s['id']:s for s in json.loads(f.read('catalog.json'))['starts']}
    frozen = read(HERE/'live.json')
    prior = read(folder(413)/'plan.json')
    control = read(HERE/'plan.json')
    require(pin(frozen)==report['design'] and pin(prior)==frozen['prior'] and pin(control)==frozen['control'])
    seen, spent, counts, timing = set(), set(), Counter(), {}
    for phase,indices in (('pilot',[52,56]),('rest',[53,54,55,57,58,59])):
        before = {k:receipt(folder(k),phase) for k in PREVIOUS}
        fixed = receipt(HERE,phase)
        live = receipt(HERE,'live-'+phase)
        registration = read(HERE/('live-'+phase+'.release.json'))
        permit = read(HERE/(phase+'.release.json'))
        calls = frozen['calls'][phase]
        keys = control['phases'][phase]['new']
        require(registration['plan']==pin(frozen) and registration['calls']==[c['key'] for c in calls]
                and [c['control'] for c in calls]==keys['A1'] and permit['plan']==pin(control)
                and permit['keys']==keys['S0']+keys['S1']+keys['L1'])
        initial = before[413]['clean']
        roster = [(f'400-{k}',s) for k in indices for s in (0,1)]
        for mode,source,book,branches in (
                ('clean',initial,prior['batches'][phase]['clean']['calls'],
                 (before[404]['hybrid'],fixed['S0'],before[406]['branches']['clean_retry'])),
                ('half',live,calls,(before[416]['hybrid'],fixed['S1'],fixed['L1']))):
            data = dict(zip('KSLA',(*branches,source['evidence']),strict=True))
            for letter,ev in data.items():
                label = letter+'_'+mode
                times = timing.setdefault(label,Counter())
                units = list(zip(ev['ledger']['records'],ev['traces'],strict=True))
                for i,((pair,side),(r,t)) in enumerate(zip(roster,units,strict=True)):
                    j = r['binding']
                    require((j['pair'],j['side'])==(pair,side) and j['request']==starts[pair]['requests'][side]
                            and j['key'] not in spent and len(t['blocks'])==14 and bool(t['replayed']))
                    spent.add(j['key'])
                    if (mode=='half' and letter!='K') or (mode=='clean' and letter=='S'):
                        require(keys[letter+str(int(mode=='half'))][i]==j['key'])
                    pos = i+(4 if phase=='rest' else 0)
                    saved = report['live_rows'][pos] if letter=='A' else report['fixed_rows'][pos]
                    require((saved['pair'],saved['side'])==(pair,side))
                    target = saved[mode]['outcome'] if letter=='A' else saved[mode][letter]
                    gaps = starts[pair]['screen']['start']['gaps_um']
                    own = judge(r['signals'],side,-gaps[side])
                    require(all(target[k]==v for k,v in own.items()))
                    require(judge(r['signals'],1-side,-gaps[1-side])['strict']==target['opposite'])
                    counts[label] += own['strict']
                    grants = t['grants']
                    require(len(grants)==sum(b['writer']=='skill' for b in t['blocks']))
                    times.update(returned=sum(g['returned'] for g in grants),delegated=len(grants),
                                 captures=t['camera']['captures'],hits=t['camera']['hits'],wall_ns=r['wall_ns'],
                                 sim_ns=r['sim_us']*1000,wait_ns=sum(b['upper_ns']+b['skill_ns'] for b in t['blocks']))
                    if letter!='A':
                        continue
                    call = book[i]
                    turn = source['turns'][i]
                    require(call['control']==j['key'] and call['packet']==turn['packet'] and call['header']==turn['header']
                            and call['decision']==t['blocks'][8]['packet'] and type(turn['value']) is bool)
                    times.update(roundtrip_ns=turn['wait_ns'],generation_ns=turn['ns'])
                    rescue = call['stalled']==turn['value']
                    pick = 'L' if rescue else 'K'
                    ref = data[pick]
                    require(saved['request']==j['request'] and (saved[mode]['branch']['selected']=='long')==rescue
                            and len(grants)==(8 if rescue else 10) and r['signals']==ref['ledger']['records'][i]['signals']
                            and all(t[k]==ref['traces'][i][k] for k in ('states','commands','raw','grants')))
                    seen.add((j['request'],mode))
    require(len(spent)==128 and len(seen)==32)
    for label,t in timing.items():
        require(all(report['transport'][label][k]==v for k,v in t.items()))
    return dict(executions=len(spent),adaptive=len(seen),strict=dict(counts))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('pairs_zip',type=Path)
    cli.add_argument('native_report',type=Path)
    options = cli.parse_args()
    print(json.dumps(recount(options.pairs_zip,read(options.native_report)),sort_keys=True))
