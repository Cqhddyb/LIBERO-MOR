"""Validate complete physical receipts before any component comparison or coverage count."""
import gzip
import json
import math

from plan172 import HERE, SHARDS, bank, base, branch, check, encode, locked, need, sha, slots

PILOT = 'a0b427dfffd30126d99da3ce9574b3620dcb33e6b2b98d0d5299859e190ecdd5'


def events(trial, result):
    """Reconstruct retries, contact constraints and release from the recorded events."""
    proc = result['physical']['process']
    term, collateral = proc['terminal'], proc['collateral']
    target, receiver = map(bank.inst,trial.scene.assignments(trial.goal)[0])
    others = set(map(bank.inst,trial.scene.objects)) - {target,receiver}
    bodies = collateral['by_body']
    need(others == set(bodies), 'incomplete bystander set')
    ticks = collateral['contact_ticks']
    need(type(ticks) is int and 0 <= ticks <= base.TICKS, 'invalid contact ticks')
    for item in bodies.values():
        mm, deg, n = (item[k] for k in ('max_mm','max_deg','contact_ticks'))
        need(all(type(a) in (int,float) and math.isfinite(a) and a>=0 for a in (mm,deg)) and
             deg<=180 and type(n) is int and 0<=n<=ticks and
             item['within_limits'] is (mm<=10+1e-9 and deg<=10+1e-9), 'invalid bystander impact')
    minimal = ticks<=2 and all(v['within_limits'] for v in bodies.values())
    need(ticks<=sum(v['contact_ticks'] for v in bodies.values()) and
         collateral['minimal_effect'] is minimal and term['other_steps']<=ticks,
         'inconsistent collision report')
    contact = term['terminal_contact_steps']
    goal = term['goal_maintained']
    released = target not in contact
    strict = goal and not contact
    need(term['strict'] is strict and term['relaxed'] is (goal and set(contact)<={receiver}) and
         proc['targets_released'] is released, 'terminal mismatch')
    closes, grips = proc['close_segments'], proc['stable_grips'][target]
    for starts in (closes,grips):
        need(all(type(i) is int and 3<=i<=base.TICKS for i in starts) and
             all(b-a>=6 for a,b in zip(starts,starts[1:])), 'impossible segment')
    need(term['grasp_first']==(grips[0] if grips else None), 'grasp drift')
    extra, retry = len(closes)>1, len(grips)>1
    tolerant = goal and released and minimal
    brush = minimal and ticks>0
    first = tolerant and strict and not brush and len(closes)==len(grips)==1
    quality = dict(tolerant=tolerant,first_pass=first,non_first_pass=tolerant and not first,
                   with_extra_close=tolerant and extra,with_regrasp=tolerant and retry,
                   with_light_contact=tolerant and brush,
                   other_non_first=tolerant and not (first or extra or retry or brush))
    need(proc['extra_close'] is extra and proc['regrasp'] is retry and
         encode(proc['quality'])==encode(quality), 'retry or quality mismatch')
    return dict(touch=term['touch_first'] is not None,grasp=bool(grips),ever_strict=term['strict_first'] is not None,
                minimal_collateral=minimal,**quality)


def partition(shard, docs):
    ids = slots(shard)
    need(type(docs) is list and len(docs)==len(ids),'incomplete partition')
    for i,doc in zip(ids,docs,strict=True):
        check(i,doc)
        events(branch(i)[0],doc['result'])
    if shard==-1:
        need(sha(encode(docs))==PILOT,'pilot changed')
    return dict(zip(ids,docs,strict=True))


def inventory(parts):
    need(-1 in parts,'missing pilot')
    docs = {}
    for shard in sorted(parts):
        rows = partition(shard,parts[shard])
        need(docs.keys().isdisjoint(rows), 'duplicate slot')
        docs.update(rows)
    plan,_,pin = locked()
    keys = [doc['result']['key'] for doc in docs.values()]
    pending = sorted(set(range(len(plan['jobs'])))-docs.keys())
    need(len(set(keys))==len(docs)==len(plan['jobs'])-len(pending), 'duplicate or unexpected request')
    return dict(roster=pin,expected=len(plan['jobs']),measured=len(docs),pending=pending,
                complete=not pending,bindings={str(k):sha(encode(v)) for k,v in parts.items()},scores=None),docs


def load(root=HERE):
    parts = {}
    for i in range(-1,SHARDS):
        path = root/('pilot.json' if i==-1 else f'shard{i}.json.gz')
        if i>=0 and not path.is_file():
            continue
        raw = path.read_bytes().replace(b'\r\n',b'\n') if i==-1 else gzip.decompress(path.read_bytes())
        rows = json.loads(raw)
        need(raw==encode(rows)+b'\n','noncanonical receipt')
        parts[i] = rows
    return inventory(parts)


if __name__=='__main__':
    status,_ = load()
    print('Verified',status['measured'],'of',status['expected'],'| bindings',status['bindings'])
    if not status['complete']:
        print('Still pending; no aggregate.')
        raise SystemExit(2)
