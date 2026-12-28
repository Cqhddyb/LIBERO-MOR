"""Does the planner act conditionally, or does a host rule supply the conditional logic?"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/d) for d in ('codex-181-rua-tray-held-object','codex-170-rua-name-to-action')]
from exam181 import cli, encode, need, panel, session, sha, tree
import rule170 as rule
from rule170 import fraction

VERSION = 'rua-tray-action-routing-184-v1'


def reversals(records,pairs,mode):
    # Marks are target 1 in both orders, then target 2 in both orders.
    keys = [r[mode] for r in records]
    requests = [a[j]==a[j+2]=='+' for a in keys for j in (0,1)]
    images = [keys[i][j]==keys[k][j]=='+' for i,k in pairs for j in range(4)]
    return dict(both_requests=fraction(sum(requests),len(requests)),
                both_images=fraction(sum(images),len(images)),
                all_four=fraction(keys.count('++++'),len(keys)))


def evaluate(rows,answers,blank,reference):
    # Keep layout keys room-specific, including the breakdown in the pooled transfer view.
    scoped = [dict(r,layout=r['split']+'/'+str(r['layout'])) for r in rows]
    data = rule.panel(scoped,answers,blank,reference)
    pairs = panel.base.pairs(scoped)
    for m in rule.MODES:
        data['overall'][m].update(reversals(data['cases'],pairs,m))
    actual = data['overall']['worker']
    need(actual['both_requests']==reference['both_requests'] and
         actual['both_images']==reference['action']['both_images'],'disagrees with reference action counts')
    return data


def score(doc):
    baseline = cli.score(doc,session)
    spec = panel.frozen()[0]
    def group(k,ref):
        rows = [r for r in spec['rows'] if r['split']==k or (k=='transfer' and r['split'].endswith('_transfer'))]
        result = {v:evaluate(rows,doc['answers'],g,ref[v]) for v,g in [('rgb',None),('gray',spec['gray'])]}
        need(len(rows)==ref['states'] and len(panel.base.pairs(rows))==ref['pairs'],'changed opportunities')
        return result
    return dict(version=VERSION,roster=session.pin,transcript=sha(encode(doc)),new_calls=0,new_episodes=0,
                supplied_rgb=baseline['rgb_questions'],gray_controls=baseline['gray_questions'],
                splits={k:group(k,v) for k,v in baseline['splits'].items()},transfer=group('transfer',baseline['transfer']))


def display(doc):
    t = doc['transfer']['rgb']
    names = t['by_name']['right']
    print('184 | stable correct names',names['states'],'| originally chose to place correctly',
          tree.fmt(names['release']['correct']),'| keep',tree.fmt(names['keep']['correct']))
    for k in rule.MODES:
        row = t['overall'][k]
        print(k,'| correct',tree.fmt(row['correct']),'| answered',tree.fmt(row['coverage']),
              '| both requests',tree.fmt(row['both_requests']),'| full pairs',tree.fmt(row['full_pairs']))
