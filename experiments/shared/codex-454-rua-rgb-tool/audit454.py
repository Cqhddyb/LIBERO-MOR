"""Build a matched visual-tool control from existing, verified 443/444/452 data. No policy calls."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
S = HERE.parent
sys.path[:0] = [str(S/'codex-452-rua-paired-release'),str(S.parents[1]/'scripts')]
import frontier452 as prior
from compare452 import need, enc, pin, sha, valid, read, save, src, v
import vla_diag_rua_rgb_tool as rgb

SPLIT = '0433caa6802855b835dba3998a2115281fea35eefe2179689b1baea38b849fcc'
BASE = 'b6f71e56730833df435911746ba2d25ceff0508a9bbec418253955ed47cfc4a3'
ARMS = ('aligned','swapped')
OPPOSITE = {'H':'L','L':'H'}


def inputs(private=None):
    data = prior.a.design(private)
    plan,panel,jobs,frames,_ = data
    boundary = prior.verify(data,read(prior.HERE/'turns.json'))
    need(boundary['report']==BASE and boundary['frontier']==SPLIT,'unexpected baseline')
    by_id = {j['header']:j for j,t in jobs}
    answers = read(prior.HERE/'ledger.json')['answers']
    cases = []
    for r in panel['rows']:
        i,j = r['start'],r['role']
        room = v.a.task.generate(i,j)[0]['room']
        for state in 'HL':
            base = {k:by_id[r['keys'][state+state+k]] for k in 'HL'}
            images = base['H']['images']
            need(images==base['L']['images'] and len(images)==3 and
                 all(base[k]['text']==v.text(i,j,k) for k in 'HL'),'different view or question')
            cases.append(dict(room=room,start=i,role=j,state=state,images=images,
                              baseline={k:answers[base[k]['header']] for k in 'HL'},
                              strict={k:r['strict'][state+k] for k in 'HL'}))
    need(len(cases)==32 and len({r['room'] for r in cases})==4,'wrong coverage')
    return cases,frames,plan


def measure(cases,frames):
    tool = rgb.Readings()
    # The two assertions share a pair. No rereading the simulator or use of wrist pixels.
    values = {}
    for row in cases:
        a,b,_ = row['images']
        x,y = frames[a],frames[b]
        need(sha(x)==a and sha(y)==b,'bad private image binding')
        for _ in 'HL':
            val = tool.get(x,y)
            need(values.setdefault(pin([a,b]),val)==val,'change during read')
    return dict(reads=tool.requests,computed=len(tool.values),values=values)


def derive(cases,evidence):
    by_case = {(c['start'],c['role'],c['state']):c for c in cases}
    rooms = {c['start']:c['room'] for c in cases}
    need(len(rooms)==len(set(rooms.values()))==4 and len(by_case)==len(cases)==32 and
         set(by_case)=={(i,j,k) for i in rooms for j in range(4) for k in 'HL'},'incomplete fold')
    owner = {}
    for c in cases:
        key = pin(c['images'][:2])
        need(c['room']==rooms[c['start']]==owner.setdefault(key,c['room']),'cross-surface overlap')
    values = evidence['values']
    need(set(values)==set(owner) and enc(evidence)==enc(dict(values=values,reads=64,computed=len(values))),
         'missing, unbound or duplicated measurement')
    def value(c):
        return rgb.validate(values[pin(c['images'][:2])])
    folds,rows = {},[]
    for i,room in rooms.items():
        training = [c for c in cases if c['room']!=room]
        fold = rgb.fit(*[[value(c) for c in training if c['state']==s] for s in 'HL'])
        need(fold['n']==24,'not three other surfaces')
        folds[room] = dict(fold,sources=sorted(set(rooms.values())-{room}))
        for j in range(4):
            high,low = (by_case[i,j,k] for k in 'HL')
            need(high['images'][0]==low['images'][0],'reference changed within a request')
            for c in (high,low):
                other = by_case[i,j,OPPOSITE[c['state']]]
                readings = dict(aligned=value(c),swapped=value(other))
                hold = {k:rgb.raised(x,fold['cut']) for k,x in readings.items()}
                rows.append(dict(c,cut=fold['cut'],readings=readings,hold=hold))
    return dict(folds=folds,rows=rows)


def tool_score(rows):
    need([r['state'] for r in rows]==list('HL'*16),'wrong pose order')
    stats = {}
    for arm in ARMS:
        good = [r['hold'][arm]==(r['state']=='H') for r in rows]
        strict = [r['strict']['H' if r['hold'][arm] else 'L'] for r in rows]
        stats[arm] = dict(n=len(rows),high=sum(good[::2]),low=sum(good[1::2]),strict=sum(strict),
                          both_positions=sum(x and y for x,y in zip(good[::2],good[1::2])),
                          both_strict=sum(x and y for x,y in zip(strict[::2],strict[1::2])))
    return dict(stats=stats,disagree=sum(r['hold']['aligned']!=r['hold']['swapped'] for r in rows),
                identical=sum(r['readings']['aligned']==r['readings']['swapped'] for r in rows))


def questions(rows):
    jobs = []
    for row in rows:
        for claim in 'HL':
            original = v.text(row['start'],row['role'],claim)
            for arm in ARMS:
                prompt = rgb.augment(original,row['readings'][arm],row['cut'])
                header = sha(src.wire.header(prompt,row['images']))
                jobs.append(dict(text=prompt,images=row['images'],header=header))
    need(len({j['header'] for j in jobs})==len(jobs)==128,'colliding queries; no release')
    return jobs


def build(private=None):
    cases,frames,old = inputs(private)
    metrics = measure(cases,frames) if private else read(HERE/'measurements.json')
    data = derive(cases,metrics)
    score = tool_score(data['rows'])
    order = questions(data['rows'])
    jobs = sorted(order,key=lambda j:j['header'])
    seen = prior.a.earlier()
    for entry in old['registration']:
        v.a.register(seen,entry)
    registration = []
    known = None if private else read(HERE/'plan.json')['registration']
    for n,j in enumerate(jobs):
        packet = sha(v.packet(j,frames)) if private else known[n]['packet']
        item = prior.a.manifest_item(dict(header=j['header'],packet=packet))
        v.a.register(seen,item)
        registration.append(item)
    plan = dict(origin=BASE,split=SPLIT,compiler=v.source(Path(__file__)),tool=v.source(Path(rgb.__file__)),
                gate=old['expected_gate'],worker=old['worker'],model=old['snapshot'],
                measurements=pin(metrics),cases=pin(data),folds=data['folds'],score=score,
                inputs=pin(jobs),ordered_keys=pin([j['header'] for j in order]),registration=registration)
    return plan,metrics,data['rows'],jobs,frames


def verify(private=None):
    values = build(private)
    for name,document in zip(('plan','measurements'),values):
        need(enc(document)==enc(read(HERE/(name+'.json'))),'changed '+name)
    return values


if __name__=='__main__':
    need(len(sys.argv)==1,'read only')
    plan,metrics,*_ = verify()
    print('plan',pin(plan),'reads',metrics['reads'],'computed',metrics['computed'])
    print(enc(plan['score']).decode())
