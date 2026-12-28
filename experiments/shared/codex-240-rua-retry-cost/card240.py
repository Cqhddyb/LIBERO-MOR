"""Join only published six-order cards to the original 46 complete sets of alternatives."""
import argparse
from pathlib import Path
import sys

from independent240 import verify
HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-235-rua-tool-order-balance'))
import card235 as old
from card235 import need,encode,save,read,pin,reference
import vla_diag_rua_retry_cost as costs


def audit(model,write=False,export=None):
    need(model in old.SEALED,'worker still missing a complete choice ledger')
    summary = old.check(model=model)
    choices = old.decisions.check(model)['actions']['decisions']
    parent,(plan,evidence) = reference.physical.collect(reference.physical.load())
    need(pin(parent)==summary['physical']==reference.PHYSICAL and parent['excluded_returns']==[42,43] and
         summary['full_48_score'] is None and summary['pairs']==23 and summary['starts']==22 and
         set(choices)==set(old.score.NAMES),'wrong common panel')
    result = costs.score(plan,choices,costs.freeze(plan,choices),evidence)
    need(verify(plan,choices,evidence,result)==pin(result) and result['returns']==46,'unverified output')
    for metric in costs.forks.METRICS:
        previous = parent['paired']['scores']['all'][metric]['policies']
        for rule,row in result[metric]['fixed'].items():
            need((row['wins'],row['calls'])==(previous[rule]['successes'],previous[rule]['skill_calls']),
                 'baseline changed')
        for label,row in result[metric]['menus'].items():
            observed = summary['conditional']['per_menu'][label]
            need((row is None and observed is None) or (row is not None and observed is not None and
                 (row['wins'],row['calls'])==(observed[metric],observed['calls'])),'changed six-order measurement')
    doc = dict(worker=model,physical=pin(parent),menu_card=pin(summary),decisions=summary['decisions'],
               starts=22,paired_requests=23,full_48_score=None,new_episodes=0,report=result)
    path = HERE/(model+'.json')
    if write:
        save(path,doc)
    need(encode(doc)==encode(read(path)),'changed attribution')
    if export:
        export.mkdir(parents=True)
        for key,payload in [('plan',plan),('choices',choices),('branches',evidence),('expected',result)]:
            save(export/(key+'.json'),payload)
    return doc


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('model',choices=('2b','8b'))
    p.add_argument('--write',action='store_true')
    p.add_argument('--export',type=Path)
    doc = audit(**vars(p.parse_args()))
    print('240',doc['worker'],pin(doc),doc['report']['pin'])
    table = doc['report']['strict']
    print(table['oracle_minimum_calls'])
    for label,row in {**table['fixed'],**table['menus']}.items():
        print(label,None if row is None else [row['wins'],row['calls'],row['oracle_calls_preserve_wins'],
              row['oracle_calls_match_count'],row['oracle_wins_at_spent_calls'],row['vs_hold']])
