"""Read only aggregate binary events, never poses. No NumPy or simulator required."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan297 as p
from plan297 import need, pin, read, HERE
import choices297 as choices

N = 280
FIT = '7856918f17ffadca2c24ac7b48779cee3c1ac920b43b536900892f85d3e6191d'
RECEIPTS = [[i,20,i+20,N-i-20] for i in range(0,N,20)]


def instructions(phase,decisions,views,seal):
    train = read(HERE/'train-views.json')
    need(set(decisions)==set(p.GROUPS) and pin(decisions)==seal,'unbound decisions')
    for arm,x in decisions.items():
        need(set(x)=={'model','decisions'} and x['model']==choices.table(arm,train),'unbound table')
        choices.validate(arm,phase,x['model'],x['decisions'],views)


PARTIAL = 'a0b52a46c0b4413ab9c71d2a9df33a03b4179cb14c48d79af6dfd90b80a20e9d'


def panel(name):
    if name in ('partial','partial_pilot','partial_rest'):
        import missing297
        jobs,views = missing297.accepted()
        take = {'partial':jobs,'partial_pilot':jobs[:1],'partial_rest':jobs[1:]}
        return 'partial',take[name],views
    need(name in ('train','pilot','train_rest'),'closed or unknown panel')
    return 'train',p.subset(name),read(HERE/'train-views.json')


def order(name,seal):
    phase,jobs,views = panel(name)
    docs = read(HERE/('partial-choices.json' if phase=='partial' else 'fit.json'))
    if phase=='train':
        need(seal==FIT and pin(views)==choices.TRAIN,'training anchor')
    else:
        need(seal==PARTIAL,'unapproved partial decisions')
    instructions(phase,docs,views,seal)
    index = {v['key']:v for v in views}
    return [dict(key=j['key'],view=pin(index[j['key']]),side=s,clock=[20,N],
                 rule='atlas-dual-pick-geometry-v1/single-to-tray',choices=seal)
            for j in jobs for s in p.SIDES]


def streak(flags,n):
    count = 0
    for t,f in enumerate(flags,1):
        count = count+1 if f else 0
        if count>=n:
            return t
    return None


def recount(events,which):
    """Columns: two selectable objects, plate, tray, bystander. Ties are not first-correct."""
    need(set(events)=={'fingers','contacts','goal','motion','within'} and which in (0,1),'event columns')
    def cols(k,n,alphabet):
        a = events[k]
        need(type(a) is list and len(a)==n and all(type(s) is str and len(s)==N and set(s)<=set(alphabet)
                                                   for s in a),'invalid '+k)
        return a
    fingers = cols('fingers',5,'0123')
    contacts = cols('contacts',5,'01')
    goal = cols('goal',2,'01')[which]
    move = cols('motion',2,'012')[which]
    within = events['within']
    need(type(within) is list and len(within)==5 and all(type(z) is bool for z in within),'limit witness')
    need(all(f=='0' or c=='1' for fs,cs in zip(fingers,contacts) for f,c in zip(fs,cs)),'unmonitored finger')
    others = set(range(5))-{which,3}
    clean = [goal[i]=='1' and all(f[i]=='0' for f in fingers) for i in range(N)]
    first = streak(clean,10)
    eligible = first is not None and first+20<=N
    incidental = sum(any(contacts[j][i]=='1' for j in others) for i in range(N))
    other = streak((any(fingers[j][i]!='0' for j in others) for i in range(N)),3)
    target = fingers[which]
    grips = [streak((z=='3' for z in f),3) for f in fingers]
    earliest = min((t for t in grips if t),default=None)
    held = [i>=2 and target[i-2:i+1]=='333' for i in range(N)]
    lift = next((t for t,q in enumerate(move,1) if q!='0' and held[t-1]),None)
    carry = next((t for t,q in enumerate(move,1) if q=='2' and held[t-1]),None)
    return dict(first_correct=earliest is not None and grips[which]==earliest and grips.count(earliest)==1,
                grip=grips[which],lift=lift,carry=carry,strict=all(clean[-10:]),strict_first=first,
                strict20=all(clean[first:first+20]) if eligible else None,other_run3=other is not None,
                tolerant=goal.endswith('1'*10) and target.endswith('0'*10) and incidental<=2 and
                         all(within[j] for j in others))


def verify(name,rows,seal):
    orders = order(name,seal)
    for job,row in zip(orders,rows,strict=True):
        need(set(row)=={'ticket','physical','returns','replay'} and row['ticket']==pin(job) and
             row['returns']==RECEIPTS and row['replay']==pin(row['physical']),'invalid physical receipt')
        x = row['physical']
        need(set(x)=={'view','ticks','us','events','scores','actions','states','process','contacts'} and
             x['view']==job['view'] and x['ticks']==N and x['us']==N*50000,'clock or handover')
        for h in (x['actions'],x['states'],x['process'],x['contacts']):
            need(len(bytes.fromhex(h))==32 and len(set(h))>1,'bad digest')
        need(pin(x['scores'])==pin([recount(x['events'],i) for i in (0,1)]),'event disagreement')
    need(len({r['physical']['actions'] for r in rows})==len(orders),'reused command tape')
    return pin(rows)


def gate(rows):
    verify('train',rows,FIT)
    views = read(HERE/'train-views.json')
    fit = read(HERE/'fit.json')
    result = {}
    for arm in p.GROUPS:
        outcomes = []
        for i,(j,v,d) in enumerate(zip(p.subset('train'),views,fit[arm]['decisions'],strict=True)):
            n = choices.select(j,arm)
            need(d['exclude']==d['copy']==v['sides'][n],'not fitted')
            branch = rows[2*i+p.SIDES.index(d['copy'])]
            outcomes.append(branch['physical']['scores'][p.pair(j).index(n)])
        result[arm] = dict(n=len(outcomes),first=sum(r['first_correct'] for r in outcomes),
                           strict=sum(r['strict'] for r in outcomes))
    return dict(arms=result,passed=all(r['n']==16 and r['first']>=12 for r in result.values()))


if __name__=='__main__':
    for name in ('pilot','train_rest','train'):
        print(name,pin(order(name,FIT)))
