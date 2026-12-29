"""Recount directly from four scores using position-specific input hashes and ordered bins."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import exam287 as e


def audit(refs,logs,summary):
    votes = {}
    for log in logs:
        for item in log['calls']:
            key,v = item['question'],item['logits']
            top = [i for i,x in enumerate(v) if x==max(v)]
            e.require(key not in votes,'duplicate model input')
            votes[key] = top[0] if len(top)==1 else None
    used = set()
    gray = sha256(b'\x7f'*(3*256*256)).hexdigest()
    for menu,targets in [('forward',('pp','pr','rp','rr')),('reversed',('rr','rp','pr','pp'))]:
        for view,allow in [('both',(True,True)),('front',(True,False)),('wrist',(False,True)),('neither',(False,False))]:
            c = summary[menu][view]
            stats,totals = Counter(),Counter()
            for r in refs:
                correct = r['goal'][1::3]
                t = 'split' if correct[0]!=correct[1] else 'shared'
                prefix = sha256(e.api.text(r['instruction'],menu).encode()).digest()
                now,old = [],[]
                for images,expected in zip(r['rgb'],(correct,correct[::-1]),strict=True):
                    def vote(digests):
                        h = sha256(prefix+bytes.fromhex(''.join(digests))).hexdigest()
                        used.add(h)
                        return votes[h]
                    before = vote(images)
                    after = vote([a if keep else gray for a,keep in zip(images,allow,strict=True)])
                    now.append(after==targets.index(expected))
                    old.append(before==targets.index(expected))
                    stats['invalid'] += after is None
                    stats['gain'] += now[-1] and not old[-1]
                    stats['loss'] += old[-1] and not now[-1]
                    stats['changed'] += before!=after and None not in (before,after)
                stats[t] += all(now)
                stats['correct'] += sum(now)
                totals[r['slot']] += sum(now)
                stats[t+'+'] += all(now) and not all(old)
                stats[t+'-'] += all(old) and not all(now)
            delta = c['vs_both']['single']
            e.require(c['selected_correct']==stats['correct'] and c['all_eight']==sum(v==8 for v in totals.values()) and
                      sum(v['invalid'] for v in c['by_goal'].values())==stats['invalid'] and
                      (delta['gains'],delta['losses'],delta['changed_valid'])==
                      (stats['gain'],stats['loss'],stats['changed']),'different single-call evidence')
            for t in ('shared','split'):
                changes = c['vs_both']['pairs'][t]
                e.require(c['by_goal'][t]['both']==stats[t] and stats[t+'+']==changes['current_only'] and
                          stats[t+'-']==changes['baseline_only'],'different matched evidence')
    e.require(used==set(votes),'unused scores')


def verify():
    result = e.evaluate()
    for k,(_,refs) in e.panels().items():
        logs = [e.read(path/(k+'.json.gz')) for path in (e.base.HERE,e.HERE)]
        audit(refs,logs,result[k]['menus'])
    return result


if __name__=='__main__':
    result = verify()
    e.require(e.pin(result)==e.pin(e.read(e.HERE/'card.json')),'different record')
    print(e.pin(result))
