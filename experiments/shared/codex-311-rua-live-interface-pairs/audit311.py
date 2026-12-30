"""Offline join of two separately replayed live panels; no checkpoint or simulator."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/'codex-309-rua-named-skills'),str(HERE.parents[2]/'scripts')]
import read309 as named
import recount309
import recount300
import score300 as boolean
import vla_diag_rua_interface_pair as pair
from vla_diag_rua_interface_pair import pin,need


def margins(card,score,side):
    for metric in pair.METRICS:
        row = card['total'][metric]
        need(row['both']+row[side+'_only']==score['total'][metric] and row['n']==score['total']['n'],
             'different marginal '+metric)
    for metric in pair.OUTCOMES:
        for name,key in [('by_instruction','same_instruction_both_starts'),
                         ('by_dispatch','same_prefix_both_instructions'),('all_four','all_four')]:
            row = card[name][metric]
            need(row['both']+row[side+'_only']==score['paired'][metric][key],'different pair count')


def audit():
    # First proof: each host's full procedure and an independent reconstruction from physical controls.
    a = boolean.report('transfer')
    x = recount300.inputs('transfer')
    independent = recount300.recount('transfer',*x)
    recount300.compare(independent,a)
    left = x[0]
    data = named.read('transfer.json.gz')
    b = named.report('transfer',data)
    independent_b = recount309.independent('transfer',data,b)
    right = data['submission']['records']
    need(pin(a)==pin(json.loads((boolean.HERE/'transfer-card.json').read_bytes())) and
         pin(b)==pin(named.read('transfer-card.json')),'unverified archival cards')
    # Second proof: matched join, including different participant identity and action-generated observations.
    report = pair.compare_verified('transfer',left,right)
    need(report['positions']==584 and report['resets']==146 and report['matched_prefixes']==292 and
         report['rows']==dict(left=a['physical']['digest'],right=b['results']['digest']) and
         report['controls']['left']['issued']==a['physical']['grants'] and
         report['controls']['right']==b['handbacks'],'different panel or unaccounted grant')
    margins(report,a,'left')
    margins(report,b['results']['score'],'right')
    return dict(left=dict(interface='boolean',card=pin(a),independent=pin(independent)),
                right=dict(interface='named',card=pin(b),independent=independent_b),
                comparison=report,new_episodes=0,new_policy_calls=0,latency_ranking=None)


if __name__=='__main__':
    need(sys.argv[1:] in (['write'],['verify']),'expected write or verify')
    report = audit()
    file = HERE/'transfer-pairs.json'
    if sys.argv[1]=='write':
        with file.open('x',encoding='utf8',newline='\n') as out:
            out.write(json.dumps(report,ensure_ascii=True,sort_keys=True,indent=2,allow_nan=False)+'\n')
    need(pin(json.loads(file.read_bytes(),object_pairs_hook=pair.host.wire.strict_object))==pin(report),'card drift')
    print(pin(report),report['comparison']['total'])
