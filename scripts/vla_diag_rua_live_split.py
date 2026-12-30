"""Two successive supervisor decisions *inside* one running two-object simulation.

The trusted host knows the initial forced skill; the worker sees only a question and
current ordered images. Outcomes are measured after execution, never used to route.
"""
from pathlib import Path

if __package__:
    from . import vla_diag_rua_explicit_recovery as h, vla_diag_rua_return_camera as camera
else:
    import vla_diag_rua_explicit_recovery as h, vla_diag_rua_return_camera as camera

need, pin, wire, clock = h.need,h.pin,h.wire,h.clock
VERSION = 'live-split-bool-v1'
FIELDS = ('retry_first','second_to_basket')
VALUES = ('false','true')
PROFILE = pin([VERSION,'supervisor','front-wrist-256-rgb8','both-unmasked'])


def prompt(user, field):
    need(field in FIELDS and type(user) is str and user.isascii() and user.isprintable() and
         user.startswith('put the ') and len(user)<=220, 'invalid user or field')
    question = {
        'retry_first': ('The robot has tried to deliver the first named object. Look at where it is now. '
                        'Should the robot try to move that object to the other container? '
                        'Use true to retry a wrong delivery or false to leave a correct delivery alone.'),
        'second_to_basket': ('Now choose the destination for the second named object in the user instruction. '
                             'Use true for the basket or false for the wooden tray.')}
    return '\n'.join(('You control a robot. Image 1 is the current front view. Image 2 is the current wrist view.',
                      'User: '+user+'.',question[field],
                      'Set the tool argument '+field+'. Reply only with the JSON boolean true or false.'))


def operation(initial, field, value):
    """No target predicate, judge or future movement enters this function."""
    need(initial in h.base.GOALS and field in FIELDS and value in VALUES,'unknown tool command')
    if field=='retry_first':
        return ('first',initial[-1]) if value=='true' else ('wait',None)
    return ('second','r' if value=='true' else 'p')


def origin(stamp,token):
    return camera.Boundary(stamp['session'],token,stamp['tick'],stamp['state'],stamp['chain'],stamp['owner'],PROFILE)


def decide(sim, receipt, field, user, directory, ask, cache):
    t0 = clock()
    token,boundary = receipt['grant'],receipt['end']
    session,tick,chain = boundary['session'],boundary['tick'],boundary['chain']
    need(tick==280*(1+FIELDS.index(field)), 'wrong decision time')
    def live():
        stamp = h.stamp(sim,session,tick,chain,'supervisor')
        need(stamp==boundary, 'changed state at return')
        return origin(stamp,token)
    initial = live()
    # The witness read is *not* obtained from this cache. It is charged to the wall clock.
    proof = sim.capture()
    need(type(proof) is tuple and len(proof)==2 and all(type(a) is bytes and len(a)==h.SIZE for a in proof),
         'invalid source pixels')
    hashes = tuple(map(h.sha,proof))
    expected = camera.Commitment(initial,hashes)
    def publish():
        stamp = live()
        return stamp,sim.capture()
    views,hit = cache.read(expected,live,publish)
    need(proof==views and not hit, 'each decision requires its own new capture')
    camera_ns = clock()-t0
    text = prompt(user,field)
    key = h.question(text,hashes)
    payload = wire.payload(text,b''.join(views))
    issue = dict(field=field,question=key,packet=h.sha(payload[:-1]),rgb=list(hashes),tick=tick,
                 grant=token,boundary=pin(boundary),camera_ns=camera_ns)
    wire.save(directory/(field+'.issued'),issue)
    start = clock()
    line = ask(payload)
    wait_ns = clock()-start
    answer = wire.parse_reply(line,key)
    need(live()==initial and cache.retire(session)==1,'delivery did not stay at the return boundary')
    doc = dict(issue,value=answer if answer in VALUES else 'INVALID',reply=h.sha(line),wait_ns=wait_ns,
               ready_ns=clock()-t0)
    wire.save(directory/(field+'.returned'),doc)
    return doc


def validate(registration):
    need(set(registration)=={'session','state','chain','profile','objects','goal','initial'} and
         all(h.valid(registration[k]) for k in ('session','state','chain','profile')) and
         type(registration['objects']) is list and registration['initial'] in h.base.GOALS,'bad session registration')
    return h.instruction(registration['objects'],registration['goal'])


def run(root, registration, sim, ask):
    """Three grants at most. A failed, timed-out or ambiguous delivery spends its ticket."""
    started = clock()
    user = validate(registration)
    session,initial = registration['session'],registration['initial']
    seal = pin(registration)
    directory = Path(root)/session
    directory.mkdir()
    wire.save(directory/'started.json',dict(schema=VERSION,registration=seal))
    first = h.stamp(sim,session,0,registration['chain'],'supervisor')
    need(first['state']==registration['state'],'wrong start')
    cache = camera.ReturnCamera(1)
    grants = [h.block(sim,directory,first,0,('first',initial[1]))]
    decisions = []
    for j,field in enumerate(FIELDS,1):
        rec = decide(sim,grants[-1],field,user,directory,ask,cache)
        need(pin(registration)==seal,'registration changed')
        decisions.append(rec)
        if rec['value']=='INVALID':
            break
        cmd = operation(initial,field,rec['value'])
        grants.append(h.block(sim,directory,grants[-1]['end'],j,cmd))
    end = clock()
    last = grants[-1]['end']
    need(pin(registration)==seal and h.stamp(sim,session,last['tick'],last['chain'],'supervisor')==last,
         'different end state')
    result = dict(schema=VERSION,session=session,registration=seal,decisions=decisions,returns=grants,
                  simulated_us=last['sim_us'],wall_ns=end-started,arm=None,outcome=None,evidence=None)
    if len(grants)==3:
        action = decisions[0]['value']=='true',operation(initial,FIELDS[1],decisions[1]['value'])[1]
        arm,_ = h.route(initial,action)
        evidence = sim.evidence()
        need(set(evidence)=={'end','events','streams','modes','motion'} and evidence['end']==last,
             'unbound end evidence')
        h.transport(evidence)
        h.base.inspect_streams(evidence['streams'],h.ROLES)
        outcome = h.judge.adjudicate(registration['goal'],h.ROLES,arm,evidence['streams'],
                                     evidence['events'],evidence['modes'])
        result.update(arm=arm,outcome=outcome,evidence=pin(evidence))
    need(pin(registration)==seal and h.stamp(sim,session,last['tick'],last['chain'],'supervisor')==last,
         'judge changed state')
    result.update(judge_ns=clock()-end)
    verify(registration,result)
    wire.save(directory/'sealed.json',result)
    return result


def verify(registration,doc):
    """Verify causality, timing and operation identities; check physical evidence separately."""
    need(doc['schema']==VERSION and doc['registration']==pin(registration) and
         doc['session']==registration['session'],'unbound row')
    first = registration['initial']
    user = validate(registration)
    last = dict(session=doc['session'],tick=0,sim_us=0,owner='supervisor',
                state=registration['state'],chain=registration['chain'])
    decisions,grants = doc['decisions'],doc['returns']
    need(type(grants) is type(decisions) is list and 1<=len(grants)<=3 and
         len(decisions)==min(len(grants),2),'unexpected grant or decision count')
    op = ('first',first[1])
    charged = 0
    for i,r in enumerate(grants):
        tick = (i+1)*280
        token = pin(dict(begin=last,end=tick,operation=list(op)))
        last = r['end']
        need(set(last)=={'session','owner','state','tick','sim_us','chain'} and
             type(last['tick']) is type(last['sim_us']) is int and
             type(r['confirmed']) is int and r['confirmed']==280 and r['grant']==token and h.valid(r['history']) and
             type(r['elapsed_ns']) is int and r['elapsed_ns']>0 and last['tick']==tick and last['sim_us']==tick*50000
             and last['session']==doc['session'] and last['owner']=='supervisor' and
             all(h.valid(last[k]) for k in ('state','chain')),'wrong grant or action history')
        charged += r['elapsed_ns']
        if i<2:
            q = decisions[i]
            need(type(q['tick']) is int and type(q['rgb']) is list and
                 q['grant']==token and q['boundary']==pin(last) and q['tick']==tick and q['field']==FIELDS[i]
                 and q['question']==h.question(prompt(user,FIELDS[i]),q['rgb']) and q['rgb'][0]!=q['rgb'][1] and
                 all(h.valid(q[k]) for k in ('packet','reply')) and
                 all(type(q[k]) is int and q[k]>0 for k in ('wait_ns','camera_ns','ready_ns')) and
                 q['ready_ns']>=q['wait_ns']+q['camera_ns'],'decision not bound to delivery')
            charged += q['ready_ns']
            if q['value']=='INVALID':
                need(i==len(grants)-1,'invalid action dispatched')
            else:
                need(i+1<len(grants),'answered but no delivery')
                op = operation(first,FIELDS[i],q['value'])
    need(type(doc['simulated_us']) is type(doc['judge_ns']) is int and doc['judge_ns']>=0 and type(doc['wall_ns']) is int and
         doc['wall_ns']>=charged and doc['simulated_us']==last['sim_us'],'clock or budget mismatch')
    if len(grants)<3:
        need(doc['arm'] is doc['evidence'] is doc['outcome'] is None,'unwitnessed completion')
    else:
        arm = h.route(first,(decisions[0]['value']=='true',op[1]))[0]
        need(doc['arm']==arm and h.valid(doc['evidence']) and type(doc['outcome']) is dict,'wrong physical arm')
    return True
