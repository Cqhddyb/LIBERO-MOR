"""Trusted local evaluation. Results include exact job, identity and timing bindings."""
from dataclasses import dataclass
from types import ModuleType
import json
import re
import time

import panel164 as p
from panel164 import e, encode, need, sha, skill, tree
import infer164 as endpoint

PIN = '3c3efe7c84391949df61e5b1ab9c73393049f98765f172d558e72128e1e22a60'
MODELS = ('2b','8b')


def gate(model,info):
    need(set(info)=={'profile','checks'} and info['profile']==endpoint.profile(model),'unknown endpoint')
    checks=info['checks']
    msg=e.model.synthetic()
    stage,k,text,_=e.model.unpack(msg)
    need(len(checks)==2,'missing synthetic control')
    for call in checks:
        e.check_call(call,stage,k,sha(text.encode()),sha(msg))
    items=[{k:v for k,v in r.items() if k!='local_ns'} for r in checks]
    need(items[0]==items[1],'unstable synthetic check')
    return sha(encode(items[0]))


def matched(docs):
    need(set(docs)==set(MODELS),'missing paired runs')
    a,b=[docs[m] for m in MODELS]
    for x,y in zip(a['calls'],b['calls'],strict=True):
        need(all(x[n]==y[n] for n in ('question','prompt','packet','input_tokens')),'unmatched visible input')


@dataclass(frozen=True)
class MenuSession:
    """Bind the roster before dispatch; never switch protocols via global state."""
    panel: ModuleType
    pin: str

    def images(self,archive):
        return tree.read_images(e.bank(),archive)

    def keys(self,part):
        spec,_=self.panel.frozen()
        need(sha(encode(spec))==self.pin and part in ('pilot','rest','all'),'session drift')
        return spec['pilot']+spec['rest'] if part=='all' else spec[part]

    def dispatch(self,archive,out,argv,part='all',timeout=300):
        todo=self.keys(part)
        images=self.images(archive)
        spec,_=self.panel.frozen()
        out.mkdir(parents=True)
        rows=[]
        with tree.worker(argv,timeout) as exchange:
            for i,k in enumerate(todo):
                msg=self.panel.packet(k,images)
                info=dict(question=k,packet=sha(msg[:-1]))
                pending=out/'pending.json'
                tree.save(pending,info)
                t=time.perf_counter_ns()
                response=exchange(msg)
                ns=time.perf_counter_ns()-t
                value=tree.parse_reply(response,k).strip().upper()
                mode=spec['inputs'][k]['mode']
                word=value if value in endpoint.VOCAB else 'INVALID'
                row=dict(**info,word=word,answer=self.panel.parse(mode,word),wait_ns=ns)
                tree.save(out/f'{i:03d}.json',row)
                pending.rename(out/f'{i:03d}.sent')
                rows.append(row)
                if (i+1)%16==0:
                    print(part,i+1,'of',len(todo),flush=True)
        tree.save(out/'finished',sha(encode(rows)))
        return rows

    def validate_rows(self,rows,part,images=None):
        spec,_=self.panel.frozen()
        for k,r in zip(self.keys(part),rows,strict=True):
            need(set(r)=={'question','packet','word','answer','wait_ns'} and r['question']==k and
                 re.fullmatch('[0-9a-f]{64}',r['packet']) and type(r['wait_ns']) is int and r['wait_ns']>0 and
                 r['word'] in (*endpoint.VOCAB,'INVALID') and r['answer']==self.panel.parse(spec['inputs'][k]['mode'],r['word']),
                 'response identity, format or wait mismatch')
            if images is not None:
                need(sha(self.panel.packet(k,images)[:-1])==r['packet'],'unverified images')

    def read_rows(self,out,part,images):
        expected={'finished'}
        rows=[]
        for i,_ in enumerate(self.keys(part)):
            name=f'{i:03d}'
            r=skill.read(out/(name+'.json'))
            need(skill.read(out/(name+'.sent'))=={k:r[k] for k in ('question','packet')},'wrong source')
            expected.update([name+'.json',name+'.sent'])
            rows.append(r)
        if part!='all':
            expected.update(['gate.json','calls.jsonl'])
        need({x.name for x in out.iterdir()}==expected and skill.read(out/'finished')==sha(encode(rows)),
             'pending, extra or incomplete responses')
        self.validate_rows(rows,part,images)
        return rows

    def verify(self,model,part,doc,images=None):
        need(model in MODELS and part in ('pilot','rest') and set(doc)=={'model','part','roster','gate','calls','rows'}
             and (doc['model'],doc['part'],doc['roster'])==(model,part,self.pin),'wrong session')
        identity=gate(model,doc['gate'])
        self.validate_rows(doc['rows'],part,images)
        inputs=self.panel.frozen()[0]['inputs']
        for c,r in zip(doc['calls'],doc['rows'],strict=True):
            k=r['question']
            need(set(c)==set('answer stage question prompt response packet tokens input_tokens local_ns'.split()) and
                 c['stage']==2 and (c['question'],c['answer'],c['packet'])==(k,r['word'],r['packet']) and
                 c['prompt']==inputs[k]['prompt'] and re.fullmatch('[a-f0-9]{64}',c['response']) and
                 all(type(c[n]) is int and c[n]>0 for n in ('input_tokens','tokens','local_ns')) and
                 c['tokens']<=32 and c['local_ns']<=r['wait_ns'],'unmatched model receipt')
        return identity

    def seal(self,root,archive,model,part):
        images=self.images(archive)
        folder=root/model/part
        rows=self.read_rows(folder,part,images)
        calls=[json.loads(line,object_pairs_hook=tree.strict_object) for line in (folder/'calls.jsonl').read_bytes().splitlines()]
        doc=dict(model=model,part=part,roster=self.pin,rows=rows,calls=calls,gate=skill.read(folder/'gate.json'))
        identity=self.verify(model,part,doc,images)
        if part=='rest':
            need(identity==self.verify(model,'pilot',skill.read(root/model/'pilot.json'),images),'different endpoint behavior')
        tree.save(root/model/(part+'.json'),doc)
        print(model,part,len(rows),sha(encode(doc)),flush=True)

    def pilots(self,docs):
        need(set(docs)==set(MODELS),'missing planner')
        for model in MODELS:
            self.verify(model,'pilot',docs[model])
        matched(docs)
        return sha(encode(docs))

    def build(self,pilot,rest):
        pin=self.pilots(pilot)
        matched(rest)
        results={}
        for model in MODELS:
            a,b=pilot[model],rest[model]
            need(self.verify(model,'pilot',a)==self.verify(model,'rest',b),'unstable across partitions')
            rows=a['rows']+b['rows']
            calls=a['calls']+b['calls']
            report=self.panel.score({r['question']:r['answer'] for r in rows})
            results[model]=dict(report,input_tokens=sum(x['input_tokens'] for x in calls),
                                output_tokens=sum(x['tokens'] for x in calls),local_ns=sum(x['local_ns'] for x in calls),
                                wait_ns=sum(x['wait_ns'] for x in rows))
        return dict(version=self.panel.VERSION,pilot=pin,rest=sha(encode(rest)),results=results)


# Preserve the original dual-label entry points for the frozen 164 receipts.
mixed=MenuSession(p,PIN)
keys=mixed.keys
dispatch=mixed.dispatch
validate_rows=mixed.validate_rows
read_rows=mixed.read_rows
verify=mixed.verify
seal=mixed.seal
pilots=mixed.pilots
build=mixed.build
