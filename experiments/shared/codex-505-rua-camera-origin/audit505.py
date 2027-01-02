"""Independent by-site set reconstruction. No scoring or routing imports from 505."""
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-481-rua-camera-age'))
import audit481 as archive
from camera481 import q, card, bank, need, read, sha, digest, canonical

CAMERA = '828ac382ce2746e689ff76035908f011e46a789c04b992d1668139b202153b21'
ACTORS = HERE.parent/'codex-485-rua-carry-supervisors'
MODELS = ('qwen2b','qwen8b')
WORDS = ('at_least','less_than')
U = set(range(32))


def decisions():
    ref = archive.audit(CAMERA)
    data = read(q.HERE/'ledger.json')
    measured = read(archive.HERE/'readings.json')
    plan = read(q.HERE/'plan.json')
    physical = bank.parent.ref.read(q.HERE/'physical.json.gz')
    views = [physical['units'][i*2]['views'] for i in range(32)]
    turns = read(ACTORS/'turns.json')
    need(digest(turns)=='f68077f4304dfe29ad3cba08e64b42ad29ea5996d205d6be805cb7fd773b762b','changed 8B')
    tables = {name:{r['header']:r for r in rows} for name,rows in zip(MODELS,[read(q.HERE/'turns.json'),turns])}
    need([len(t) for t in tables.values()]==[64,128], 'duplicate inputs')
    actions = {m+'_'+w:set() for m in MODELS for w in WORDS}
    actions['rgb'] = set()
    inputs = {w:{} for w in WORDS}
    for i,r in enumerate(data):
        job = plan['jobs'][i*2]
        text = bank.task.generate(job['index'],job['role'])[0]['instruction']
        first = views[i][:2]
        reading = measured[digest(first)]
        need(first==reading['frames'],'wrong pair of inputs')
        if reading['value']<=ref['tool']['fits'][str(r['start'])]['cut']:
            actions['rgb'].add(i)
        for word in WORDS:
            positive = word=='at_least'
            prompt = card.prompt(text,positive)
            h = sha(q.src.wire.header(prompt,views[i]))
            inputs[word][i] = (prompt,*views[i])
            need(tables[MODELS[0]][h]['packet']==tables[MODELS[1]][h]['packet'],'packet mismatch')
            for m in MODELS:
                if tables[m].pop(h)['value']!=positive:
                    actions[m+'_'+word].add(i)
    return data,views,inputs,actions


def score(rows, patch, local):
    target = {i for i in U if not rows[i]['progress']['reached']}
    sides = [{j//2 for j in patch if j%2==k} for k in (0,1)]
    result = dict(n=32,patches=len(patch),actions_changed=len(patch^local),
                  action_changed_across_doses=len(sides[0]^sides[1]),progress_correct=32-len(target^patch))
    for k in ('nominal20','strict','tolerant'):
        a,b = [{i for i in U if rows[i]['branches'][j][k]} for j in (0,1)]
        old, new = (a-local)|(b&local), (a-patch)|(b&patch)
        result[k] = dict(hits=len(new),rescue=len(new-a),harm=len(a-new),could_rescue=len(b-a),at_risk=len(a-b),
                         by_dose=[len(new&set(range(d,32,2))) for d in (0,1)],
                         requests_both=16-len({i//2 for i in U-new}), starts_all=4-len({i//8 for i in U-new}),
                         vs_local=dict(n=32,both=len(new&old),lost=len(old-new),gained=len(new-old),neither=len(U-new-old)))
    return result


def audit(doc, data):
    rows, views, inputs, actions = data
    orders = dict(local=(0,1),same_bytes=(0,1),exchange=(1,0),light_first=(0,0),heavy_first=(1,1))
    need(doc['arms'].keys()==orders.keys() and doc['online_score'] is None and doc['model_calls']==doc['rollouts']==0
         and doc['certified'] is False and doc['registry']=='9b520af24c93ec1868a0067dcd5e43d3e96bcc713efecbbd1a4ff3e1072c07a5',
         'unsupported claim or input')
    for arm, order in orders.items():
        section = doc['arms'][arm]
        current = {2*k+n:2*k+order[n] for k in range(16) for n in range(2)}
        past = {i:(current[i//2*2+1-i%2] if arm=='same_bytes' else i) for i in U}
        sources = {i:(past[i],current[i],current[i]) for i in U}
        bad = {(i,j) for i in U for j in range(3) if sources[i][j]!=i}
        changed = {(i,j) for i,j in bad if views[i][j]!=views[sources[i][j]][j]}
        rejected = len({i for i,_ in bad})
        need(section['guard']==dict(slots=96,packets=32,eligible=not bad,wrong_origin=len(bad),wrong_session=len(bad),
             wrong_camera=0,wrong_tick=0,different_content=len(changed),same_content_wrong_origin=len(bad-changed),
             rejected_packets=rejected,accepted_packets=32-rejected),'origin counts')
        evidence = dict(schema='rua-camera-origin-v1',registry_sha256=doc['registry'],deliveries=[
            dict(id=f'ask-{i}-{j}',source=f'cap-{d}-{j}',sha256=views[d][j])
            for i in range(32) for j,d in enumerate(sources[i])])
        need(digest(evidence)==section['ledger'], 'receiver commitment')
        for word in WORDS:
            by_input = {}
            for i,d in current.items():
                observed = (inputs[word][i][0],views[past[i]][0],*views[d][1:])
                need(observed==inputs[word][d],'unanswered packet')
                by_input.setdefault(observed,set()).add(i)
            only_a,only_b = [{i for i in U if rows[i]['branches'][j]['strict']} for j in (0,1)]
            need(not only_a&only_b and only_a|only_b==U,'nonexclusive reference')
            conflicts = sum(bool(k&only_a and k&only_b) for k in by_input.values())
            bound = sum(max(len(k&only_a),len(k&only_b)) for k in by_input.values())
            need(section['packet_limit'][word]==dict(distinct=len(by_input),conflicting=conflicts,maximum=bound),'limit')
        expected = {name:score(rows,{i for i,d in current.items() if d in old},old) for name,old in actions.items()}
        need(canonical(expected)==canonical(section['offline']),'recipient outcomes')


if __name__=='__main__':
    audit(read(HERE/'report.json'), decisions())
    print('Checked receiver origins, measured image changes, 2 actor ledgers and 5 routing conditions on 32 sites.')
