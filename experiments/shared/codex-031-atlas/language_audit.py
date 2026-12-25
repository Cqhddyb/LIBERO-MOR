"""AT04a offline audit: derive reference sets from the clean goal graph, not the word order."""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
import json
import re

from bank_audit import HERE, bank, encode, need, sha
import vla_diag_atlas_language as language

KINDS={'paraphrase':6,'reverse_clauses':2,'exclude_target':4,'exclude_destination':4,
       'correct_target':4,'correct_destination':4,'ambiguous_target':4,'ambiguous_destination':4}


def check_group(scene, i, group):
    anchor=scene.start(i)['start_id']
    physical=sha(scene.physical(i).encode())
    clean={g:scene.detail(g) for g in ('ap','ar','bp','br','ap-br','ar-bp')}
    atoms={g:tuple(v['predicates'][0]) for g,v in clean.items() if len(v['predicates'])==1}
    need(Counter(r.kind for r in group)==KINDS,'coverage by kind')
    texts={re.sub(r'\W+',' ',v['instruction'].lower()).strip() for v in clean.values()}
    mentions=defaultdict(set)
    ids=set()
    for request in group:
        r=request.metadata()
        text=r['text'].lower()
        simple=re.sub(r'\W+',' ',text).strip()
        need(simple not in texts and r['language_id'] not in ids,'duplicate')
        texts.add(simple);ids.add(r['language_id'])
        need(r['start_id']==anchor and r['physical_sha256']==physical,'start')
        need(not re.search('orange[ _]juice|salad[ _]dressing|tomato[ _]sauce',str(r),re.I),'sealed')
        need(not re.search(r'--|_|\b(?:goal|slot|seed|init|task_id)\b',text),'metadata leak')
        expected=lambda keys: [anchor+'--'+key for key in keys]
        need(r['allowed']==expected(request.allowed) and r['competitors']==expected(request.competitors), 'unmatched clean')
        ambiguous=request.kind.startswith('ambiguous_')
        need(len(request.allowed)==(2 if ambiguous else 1),'cardinality')
        first=request.allowed[0]
        needed=set(request.allowed)|set(request.competitors)
        need(needed<=clean.keys() and not set(request.allowed).intersection(request.competitors),'reference')
        if first in atoms:
            old=atoms[first]
            by_slot={s:next(key for key,a in atoms.items() if a[index]!=old[index] and a[3-index]==old[3-index])
                     for s,index in [('target',1),('destination',2)]}
            if request.kind=='paraphrase':
                need(set(request.competitors)==set(by_slot.values()),'rival pair')
            else:
                slot=request.kind.split('_',1)[1]
                other=by_slot[slot]
                need(set(needed)=={first,other},'changed wrong slot')
                index={'target':1,'destination':2}[slot]
                a,b=[atoms[g][index].split('_1')[0].replace('akita_', '').replace('_',' ') for g in (first,other)]
                need(a in text and b in text,'required mentions')
                if not ambiguous:
                    need((text.find(a)<text.find(b))==request.kind.startswith('exclude_'),'reference order')
        else:
            need(request.kind in ('reverse_clauses','paraphrase') and needed=={'ap-br','ar-bp'},'double goal')
        if ambiguous:
            need(not request.competitors and set(request.mention_order)==set(request.allowed),'hidden goal')
            need((text.find(a)<text.find(b))==(request.mention_order[0]==first),'mention order')
            need(r['possible_replies']=={anchor+'--'+g:'To clarify, '+clean[g]['instruction']+'.' for g in request.allowed},'reply')
            mentions[(request.kind,request.allowed)].add(request.mention_order)
        else:
            need(not r['possible_replies'] and not r['mention_order'],'unexpected answer')
    need(len(mentions)==4 and all(len(v)==2 for v in mentions.values()),'ordering imbalance')
    need({r.allowed[0] for r in group if r.kind=='paraphrase'}==set(clean),'paraphrase set')


def truth_table(group):
    # All logical vectors, including those that may be impossible in physics.
    ref={'ap':1,'ar':2,'bp':4,'br':8,'ap-br':9,'ar-bp':6}
    checked=0
    for row in group:
        for mask in range(16):
            terminal={g:bool(mask & ref[g]) for g in ('ap','ar','bp','br')}
            hits={g for g,v in ref.items() if mask & v == v}
            good=hits.intersection(row.allowed)
            for answer in ([None,*row.allowed] if row.ambiguous else [None]):
                scored=row.score(terminal,asked=answer is not None,clarified=answer)
                need(scored['compatible']==bool(good),'set match')
                if row.ambiguous and answer is None:
                    need(scored['determinate_goal_met'] is None and
                         scored['status']==['neither','one_option','both_options'][len(good)],'invented intent')
                else:
                    yes=answer in good if answer is not None else bool(good)
                    rival=bool(good-{answer}) if answer is not None else bool(hits.intersection(row.competitors))
                    status={(False,False):'neither',(True,True):'both',(True,False):'requested_only',
                            (False,True):'competitor_only'}[yes,rival]
                    need(scored['determinate_goal_met']==yes and scored['status']==status,'alternative scoring')
                checked+=1
    return checked


def audit_language():
    baseline=json.loads((HERE/'candidate.json').read_bytes())['manifest_sha256']
    need(bank.manifest_digest()==baseline,'candidate changed')
    h=sha256(); counts=Counter(); ids=set(); checks=0
    for scene,i in product(bank.SCENES.values(),range(5)):
        group=list(language.requests(scene,i))
        check_group(scene,i,group)
        # Scoring algebra depends only on the assignment codes, not names or coordinates.
        if i==0:
            checks+=truth_table(group)
        for r in group:
            m=r.metadata()
            need(m['language_id'] not in ids,'duplicate ID')
            ids.add(m['language_id']); counts[r.kind]+=1
            h.update(encode(m)+b'\n')
    return dict(schema=language.VERSION, bank_sha256=baseline,manifest_sha256=h.hexdigest(),kinds=dict(counts),
                prompts=len(ids),truth_table_checks=checks,physical_runs=0,human_reviewed=0,policy_calls=0,
                status='candidate',scope='Matched references and logical endpoints only. No scene visibility or language accuracy claim.')


if __name__=='__main__':
    doc=audit_language()
    pin=HERE/'language.json'
    if pin.is_file():
        need(doc==json.loads(pin.read_bytes()), 'language manifest drift')
    print(json.dumps(doc,sort_keys=True,indent=2))
