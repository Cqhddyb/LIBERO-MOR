"""Organizer-side projection from the 67 original Core shards. No inference or rollout.

`extract` accepts only the ten Gate files and the 67 accepted episode files as
{name: bytes}. The registered layout, not a folder scan, defines the inventory.
Only paired metadata is returned. Shard commitments were recorded in 030.
"""
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ORIGINAL = HERE.parent / 'codex-030-benchmark-execution'
sys.path.insert(0,str(ORIGINAL))
import archive_firsts as history
from archive_firsts import a, need

CLEAN, CHANGE = 's0','C2_rebind'
VIEWS = ('relaxed','other_run3','replans','sum_infer_us')
ITEMS = ('handover_equal','actions_equal','terminal_equal','old_strict_on_change','original','changed')
VERSION = 'core-request-proof-v1'


def unique(items):
    obj = dict(items)
    need(len(items)==len(obj),'duplicate JSON field')
    return obj


def decode(raw):
    return json.loads(raw,object_pairs_hook=unique)


def sources():
    episodes, ledger = history.sources()
    src = ORIGINAL/'core_firsts.json'
    need(a.sha(src)==history.PROJECTION_SHA,'changed event projection')
    firsts = decode(src.read_bytes())
    need(history.summarize(firsts)==a.read(ORIGINAL/'core_firsts_summary.json'),'unverified event history')
    return episodes,ledger,firsts['models']


def filenames(firsts):
    files = {}
    for mid in history.MODELS:
        count = firsts[mid]['shards']
        # UniVLA stored residues 0,1 mod 3, and split residue 2 across six files.
        slots = ([(0,3),(1,3)]+[(i,18) for i in range(2,18,3)] if mid=='univla' else
                 [(i,count) for i in range(count)])
        need(len(slots)==count,'unexpected shard count')
        files[mid] = [f'gate03_{mid}.json'] + [f'episodes_{mid}_shard{i}of{n}.jsonl' for i,n in slots]
    need(len({k for lst in files.values() for k in lst})==77,'wrong inventory')
    return files


def pin(x):
    return a.dc.canonical_json_sha256(x)


def verify_bytes(raw, files, ledger, firsts):
    need(set(raw)=={k for names in files.values() for k in names},'missing or extra file')
    def sha(name):
        return sha256(raw[name].replace(b'\r\n',b'\n')).hexdigest()
    for mid,(gate,*names) in files.items():
        need(sha(gate)==ledger[mid]['gate_sha256'],mid+': gate hash')
        need(pin({k:sha(k) for k in names})==firsts[mid]['shards_sha256'],mid+': shard contents changed')


def timing(row):
    if 'replan_latencies_ms' not in row:
        return [None,None]
    values = row['replan_latencies_ms']
    need(type(values) is list and values,'empty replan record')
    us = 0
    for value in values:
        need(type(value) in (int,float),'non-numeric replan')
        t = Decimal(str(value))*1000
        need(t.is_finite() and t>=0 and t==int(t),'invalid replan duration')
        us += int(t)
    return [len(values),us]


def extra(row):
    score = row['score']
    contacts = set(score['terminal_contact_steps'])
    relaxed = score['goal_maintained'] and not (contacts-set(row['allowed_receivers']))
    need(score['relaxed'] is relaxed and type(score['other_run3']) is bool,'side field conflict')
    return [relaxed,score['other_run3'],*timing(row)]


def identity(x,y,field):
    if field not in x and field not in y:
        return None
    need(all(re.fullmatch('[a-f0-9]{64}',r[field]) for r in (x,y)),'bad identity')
    return x[field]==y[field]


def project_pair(x,y):
    same = identity(x,y,'handover_state_sha256')
    need(same is True,'intervention did not start at the same physical state')
    cmd = identity(x,y,'executed_actions_sha256')
    end = identity(x,y,'terminal_state_sha256')
    score = y['score']
    old = score['shortcut_strict']
    need(type(old) is bool and old is (score['shortcut_goal_maintained'] and not score['terminal_contact_steps']),
         'old-goal mismatch')
    if cmd is True:
        need(end is True and x['score']['strict'] is old,'same actions at same start, inconsistent endpoint')
    return [same,cmd,end,old,extra(x),extra(y)]


def verify_files(raw, names, mid, core, ledger, previous):
    gate,*shards = names
    a.validate_gate(mid,decode(raw[gate]))
    expected = {e['episode_id']:(e,bit,packed) for e,bit,packed in
                zip(core,ledger['core'],previous['rows'],strict=True) if bit!='-'}
    result = {}
    for i,name in enumerate(shards):
        extension = mid in a.SHARDS
        if extension:
            waiting = {e['episode_id'] for e in core[i::len(shards)]}
        for line in raw[name].splitlines():
            row = decode(line)
            uid = row['episode_id']
            need(uid in expected,'duplicate, inapplicable or extra row')
            e,bit,packed = expected.pop(uid)
            a.validate_row(row,e,mid)
            if extension:
                b = row['run_binding']
                need(uid in waiting and b['gate_sha256']==ledger['gate_sha256'] and b['gpu_name']==a.GPU and
                     a.route_ok(b['device_route']) and (b['shard_id'],b['num_shards'],b['mode'])==(i,len(shards),'core560'),
                     'different extension shard or binding')
                waiting.remove(uid)
            need(row['score']['strict'] is (bit=='1') and pin(history.pack(row))==pin(packed) and
                 history.s.observe(row)==history.unpack(packed,e,bit)[0],'different score or event')
            result[uid] = dict(row,allowed_receivers=e['allowed_receivers'])
        if extension:
            need(not waiting,'missing extension receipts')
    need(not expected,'incomplete ledger')
    return result


def extract(raw):
    core,ledger,firsts = sources()
    files = filenames(firsts)
    verify_bytes(raw,files,ledger,firsts)  # all files before parsing any private row
    index = {(e['pair_group_id'],e['probe']):e['episode_id'] for e in core}
    groups = sorted(e['pair_group_id'] for e in core if e['probe']==CHANGE)
    need(len(groups)==len(set(groups))==80 and len(index)==560,'bad groups')
    actors = {}
    checked = 0
    for mid,record in ledger.items():
        rows = verify_files(raw,files[mid],mid,core,record,firsts[mid])
        checked += len(rows)
        card = history.card_for(mid,record)['probes'][CHANGE]
        if card['status']=='NC':
            need(all(index[g,CHANGE] not in rows for g in groups),'unexpected C2 for NC')
            actors[mid] = None
            continue
        pairs = [project_pair(rows[index[g,CLEAN]],rows[index[g,CHANGE]]) for g in groups]
        need(len(pairs)==card['n_episodes'] and sum(x[3] for x in pairs)==card['k_default_shortcut_G_old'],
             'original goal disagrees with archived card')
        flags = {(x[1] is None,x[2] is None,x[j][2] is None) for x in pairs for j in (4,5)}
        need(len(flags)==1,'partial action or timing coverage')
        actors[mid] = pairs
    need(checked==5255 and sum(v is not None for v in actors.values())==9,'policy coverage')
    return dict(version=VERSION,manifest=a.MANIFEST_HASH,events=history.PROJECTION_SHA,ledger=history.LEDGER,
                verified=checked,groups=groups,fields=list(ITEMS),entry=list(VIEWS),models=actors)
