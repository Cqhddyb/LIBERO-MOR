"""Select the paired tasks on reset evidence alone, before reading demonstrations."""
import argparse
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = Path.cwd().resolve()
SHARED = ROOT/'experiments/shared'
DATA = SHARED/'codex-031-atlas'
sys.path.insert(0, str(SHARED/'codex-337-rua-placement-takeover'))
import primitive337 as base
from primitive337 import atlas, oc, paths, reset, require, read, pin, save, encode, valid

SOURCES = {'reset':'6d9d6b51264002b179254cc3bde173d09d5efa55fca2300091295a59f56917ce',
           'census':'1d4af58a4fcbd39fd8b0ccdbea632b5d31a65231259dd887b62312a55523042b',
           'sightlines':'11df41c2eb6cf99d16225da8e29eeaa61a6c4bc6cbd6579fce5fabf9f63da41d'}
DEMOS = {'witnesses':'d1eb80a8f2fd325cf76ae2c641c745aca5034d9ba7d5c31a8417309a47b1fa40',
         'dual_census':base.HISTORY}
TAGS = ('0p','0r','2p','2r')
SCHEMA = 'paired-solid-handover-v1'


def digest(f):
    return sha256(f.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def load(name, stamp):
    f = DATA/(name+'.json')
    require(digest(f) == stamp, 'changed source: '+name)
    return read(f)


def scene(a,b):
    return atlas.Scene('living', atlas.TARGETS[a], atlas.TARGETS[b])


def eligible(pair):
    return (len(pair) == 2 and encode(pair[0]) == encode(pair[1]) and
            all(not pair[0][f] for f in ('contact','off_surface','moving','true_predicates'))
            and all(0 <= pair[0][k] <= 5 for k in ('mm','degrees')))


@lru_cache(maxsize=1)
def screen():
    evidence = {k:load(k,v) for k,v in SOURCES.items()}
    resets = {row['start_id']:row['branches'] for row in evidence['reset']['rows']+evidence['census']['new_pairs']}
    kept = evidence['sightlines']['summary']['screened_indices']
    require(len(resets) == 900 and len(kept) == 180, 'incomplete screen')
    triples = []
    for a in range(7):
        for b in range(a+1,7):
            for c in range(a+1,7):
                if b == c:
                    continue
                exclude = []
                for obj, i, label in ((b,0,'donor0'), (c,0,'test0'), (c,2,'test2')):
                    s = scene(a, obj)
                    if not eligible(resets[s.start(i)['start_id']]):
                        exclude.append(label+':reset')
                    if i not in kept[s.id]:
                        exclude.append(label+':geometry')
                triples.append(dict(triple=[a,b,c], excluded=exclude))
    good = [r['triple'] for r in triples if not r['excluded']]
    require(len(triples) == 70 and good and good == sorted(good), 'no registered choice')
    a,b,c = good[0]
    donor, test = scene(a,b),scene(a,c)
    baseline = {k:resets[s.start(i)['start_id']][0] for k,s,i in
                [('donor',donor,0),('0',test,0),('2',test,2)]}
    jobs = {t:test.compile(int(t[0]), 'a'+t[1])[0] for t in TAGS}
    return dict(schema=SCHEMA, sources=SOURCES, candidates=triples, eligible=len(good), first=good[0],
                donor=donor.id, test=test.id, baselines=baseline, requests=jobs)


def donors():
    plan = screen()
    donor = atlas.SCENES[plan['donor']]
    start = plan['baselines']['donor']
    archives = {k:load(k,v)['rows'] for k,v in DEMOS.items()}
    examples = {}
    for goal in ('ap-br', 'ar-bp'):
        req = donor.compile(0, goal)[0]['request_id']
        key = pin(['atlas-dual-pick-geometry-v1','atlas-exam-pose-v1',req,start['trace'],start['end'],560])
        (name,row), = [(k,v) for k,rows in archives.items() for v in rows if v['key'] == key]
        require(pin(row['physical']) == row['replay'], 'unpaired historical receipt')
        examples[goal[:2]] = dict(goal=goal, key=key, archive=name, commands=row['physical']['commands'])
    return examples


def parameters(folder):
    models, receipts = {}, {}
    for goal, sample in donors().items():
        src = folder/sample['key']
        receipt = read(src/'receipt.json')
        lock = read(src/'lock.json')
        raw = np.load(src/'actions.npy', allow_pickle=False)
        require(lock['init'] == 0 and lock['scene'] == screen()['donor'] and lock['goal'] == sample['goal'] and
                lock['key'] == sample['key'] == receipt['key'] and raw.dtype.str == '<f4' and raw.shape == (560,7)
                and receipt['physical']['commands'] == sha256(raw.tobytes()).hexdigest() == sample['commands'],
                'incorrect demonstration')
        model = models[goal] = base.fit(raw[:280])
        u = np.vstack([base.propose(model,t) for t in range(0,280,10)]).clip(-1,1).astype('<f4')
        receipts[goal] = dict(**sample, sign=base.sign(model), fitted=sha256(u.tobytes()).hexdigest(),
                              weights=sha256(b''.join(v.astype('<f8').tobytes() for v in model)).hexdigest(),
                              ticks_changed=int(np.any(u != raw[:280],axis=1).sum()),
                              prefix=sha256(raw[:140].tobytes()).hexdigest())
    a,b = receipts.values()
    require(a['sign'] == -b['sign'] and a['prefix'] == b['prefix'] and min(a['ticks_changed'],b['ticks_changed'])>0
            and all(np.array_equal(base.propose(models['ap'], t), base.propose(models['ar'], t))
                    for t in range(0,140,10)), 'not matched')
    return models, receipts


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--write', type=Path)
    cli.add_argument('--verify', type=Path)
    cli.add_argument('--fit', type=Path, help='private donor directory, not needed for verification')
    args = cli.parse_args()
    roster = screen()
    print('screen', pin(roster), roster['eligible'], roster['first'], roster['donor'], roster['test'])
    if args.write:
        save(args.write,roster)
    if args.verify:
        require(encode(roster) == encode(read(args.verify)), 'wrong selection')
    if args.fit:
        _,fit = parameters(args.fit)
        print('fit',pin(fit),fit)
