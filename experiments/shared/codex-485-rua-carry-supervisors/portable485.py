"""Exercise the portable hand-back reader on the original two complete receipts."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read485 as r
import vla_diag_rua_supervisors as portable
from read485 import age, clock, need, digest, read, canonical


def ledger(actors, control, candidate, matrix):
    requests = {}
    for i,(start,role,loss) in enumerate(clock.POINTS):
        key = digest([age.SUPPORT,start,role])
        item = dict(point=digest([key,loss]),strict=[row.strict for row in matrix[i]])
        pair = requests.setdefault(key,{})
        need(str(loss) not in pair,'repeated loss')
        pair[str(loss)] = item
        for view in portable.VIEWS:
            item[view] = {}
            for positive,word in r.WORDS.items():
                item[view][word] = {actor:{k:replies[view][i,positive][k] for k in ('packet','value','ns','wait_ns')}
                                    for actor,replies in zip(actors,(control,candidate),strict=True)}
    return dict(actors=actors,version=portable.VERSION,period_ns=50_000_000,grant_ticks=8,
                loss_ticks=[2,9],requests=requests)


def verify(doc, submission):
    result = portable.compare(submission,digest(submission))
    need(result['actors']==[doc['control_actor'],doc['actor']] and result['requests']==doc['requests']==16 and
         result['handoffs']==doc['handoffs']==32 and result['online_score'] is None and not result['certified'],
         'different actors or scope')
    def same(left,right):
        need(canonical(left)==canonical(right),'portable and archive counts differ')
    for d in r.SLOTS:
        panel = result['comparisons'][d]
        for actor,tag in [('control','reference'), ('candidate','candidate')]:
            same(panel['old_vs_fresh'][tag],doc['old_vs_fresh'][actor][d])
            for view in r.ARMS:
                same(panel[view]['candidate_vs_reference'],doc['candidate_vs_control'][view][d])
                out = panel[view][tag]
                ref = doc[actor]['views'][view]
                same(out['wording_flips'],ref['wording_flips'])
                for name in ('all_four','both_wordings'):
                    same(out[name],ref['strict'][d][name])
                for word in portable.WORDS:
                    model = ref['model'][word]
                    m = model['observed_wait'] if d=='observed' else model['hypothetical'][d]
                    same(out['fallback_pass'],m['strict']['fallback'])
                    same(out[word],dict(strict=m['strict']['hits'],writable=m['has_authority'],writes=m['would_write'],
                                        selected_patch=m['patches_requested'],rescued=m['strict']['rescue'],
                                        harmed=m['strict']['harm'],reasons=m['diagnosis']['reasons'],
                                        dose_flips=doc[actor]['immediate'][word][view]['action_changed_across_doses']))
    return result


if __name__=='__main__':
    example = r.example()
    need(canonical(example)==canonical(read(r.HERE/'report.json')),'not the released report')
    doc = ledger([age.q.ACTOR,r.ACTOR],r.controls()[1],r.archive(),clock.load()[0])
    print('Matched-actor ledger:',digest(doc),'portable recalc:',digest(verify(example,doc)))
