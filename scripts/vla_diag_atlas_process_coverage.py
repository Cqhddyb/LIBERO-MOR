"""Atlas inventory v2: count process goals, not just terminal predicates. Evaluator-only, no dispatch."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import vla_diag_atlas_panel_census as old
import vla_diag_rua as rua
from vla_diag_pair_host import canonical, digest, need, read, save

BASE = '588f63be1c3e37fcfe0efa414671316b82ddccb725c405bb69dab5521615d7ab'
CONTACT = '9f695b10b1939c5ba2c3f729801d6cd8d2e9d35b80f392a05ab03be598abbc48'
SOURCES = {'pairs':'402','contacts':'410'}


def sha(text):
    return sha256(text.encode('utf8')).hexdigest()


def fields(text,instruction):
    line = '  (:language '+instruction+')\n'
    need(text.count(line)==text.count('(:language ')==text.count('(:goal ')==1 and '\n' not in instruction,
         'ambiguous instruction or goal')
    first,rest = text.split(line)
    goal, = [z for z in rest.split('\n') if z.startswith('  (:goal ')]
    return dict(physical=sha(first),goal=sha(goal),without_language=sha(first+rest))


def expand(panel,cat):
    contact = panel=='contacts'
    if contact:
        need(cat['qualification']==CONTACT,'wrong contact eligibility')
    out = []
    for rec in cat['starts']:
        compiler = rua.contacts.task if contact else rua.pairs.pairs.TASKS[rec['code']]
        for j,rid in enumerate(rec['requests']):
            job,text = compiler.generate(rec['index'],j)
            need(job['request']==rid and job['semantic']==rec['meanings'][j] and sha(text)==job['bddl']==rec['bddl'][j]
                 and job['seed']==rec['seed'] and job['items']==rec['items'] and job['room']==rec['room'], 'compiler drift')
            if contact:
                rel = [['touch',*job['semantic']]]
            else:
                rel = [['align_depth',x,job['semantic'][-1]] for x in job['semantic'][:-1]]
            out.append(dict(source=SOURCES[panel],axis='count' if contact else rec['axis'],start=rec['id'],
                            surface=rec['room'],seed=rec['seed'],items=sorted(job['items']),request=rid,side=j,
                            models=[],relations=rel,screen=digest(rec['screen']),language=sha(job['instruction']),
                            **fields(text,job['instruction'])))
    return out


def meaning(r):
    if r['source']!='410':
        return old.meaning(r)
    (verb,target,times), = r['relations']
    need(verb=='touch' and target in r['items'] and type(times) is int and times in (1,2), 'bad counted touch')
    return ((verb,target,times),)


def grouped(rows):
    groups = defaultdict(list)
    ids,starts,names = set(),{},{}
    for r in rows:
        pair = old.start(r)
        need(r['source'] in SOURCES.values() and r['request'] not in ids and type(r['side']) is int and
             starts.setdefault(pair,r['start'])==r['start'] and names.setdefault(r['start'],pair)==pair,
             'aliased request or reset')
        groups[r['start']].append(r)
        ids.add(r['request'])
    need(groups,'empty panel')
    for g in groups.values():
        g.sort(key=lambda r:r['side'])
        n = 4 if g[0]['source']=='410' else 2
        need([r['side'] for r in g]==list(range(n)) and len(set(map(meaning,g)))==len({r['language'] for r in g})==n
             and len({(r['screen'],r['axis'],r['source'],old.graph(r)) for r in g})==1,
             'missing instruction, duplicate intent or reset mismatch')
        if n==4:
            a,b = (g[k]['relations'][0][1] for k in (0,2))
            need(a!=b and all(r['axis']=='count' and r['relations']==[['touch',(a,b)[j//2],j%2+1]]
                             for j,r in enumerate(g)),'not a full target-by-count crossing')
        else:
            old.validate(g)
    return groups


def count(rows):
    support = defaultdict(set)
    for r in rows:
        support[meaning(r)].add(r['surface'])
    return dict(requests=len({r['request'] for r in rows}),starts=len({old.start(r) for r in rows}),
                surfaces=len({r['surface'] for r in rows}),objects=len({k for r in rows for k in r['items']}),
                inventories=len({old.graph(r)[1] for r in rows}),graphs=len({old.graph(r) for r in rows}),
                meanings=len(support),support_by_surfaces=dict(Counter(str(len(v)) for v in support.values())),
                surface_goals=sum(map(len,support.values())),graph_goals=len({(old.graph(r),meaning(r)) for r in rows}))


def matched(g):
    return all(len({r[k] for r in g})==1 for k in ('goal','without_language'))


def coverage(rows,verdicts=None):
    groups = grouped(rows)
    blind = [g for g in groups.values() if matched(g)]
    same = [r for g in blind for r in g]
    axes = {k:count([r for r in rows if r['axis']==k]) for k in sorted({r['axis'] for r in rows})}
    result = dict(all=count(rows),by_axis=axes,identical_except_instruction=count(same),
                  same_goal_groups=sum(len({r['goal'] for r in g})==1 for g in groups.values()))
    if verdicts is not None:
        need(set(verdicts)=={r['request'] for r in rows} and all(type(v) is bool for v in verdicts.values()),
             'wrong outcome set or nonbinary judgement')
        def score(gs):
            passed = [[verdicts[r['request']] for r in g] for g in gs]
            return dict(strict=sum(map(sum,passed)),requests=sum(map(len,passed)),any_in_group=sum(map(any,passed)),
                        all_in_group=sum(map(all,passed)),groups=len(passed)) if passed else None
        result['outcomes'] = dict(all=score(groups.values()),identical_except_instruction=score(blind))
    return result


def inventory(archive=None):
    book,card = old.load()
    need(old.pin(card)==BASE,'not the specified 408 release')
    base = book['rows']
    pairs = expand('pairs',rua.catalog('pairs',archive))
    contacts = expand('contacts',rua.catalog('contacts'))
    index = {r['request']:r for r in base if r['source']=='402'}
    need({r['request'] for r in pairs}==set(index) and len(pairs)==len(index) and
         all({k:v for k,v in r.items() if k not in ('goal','language','screen','without_language')}==index[r['request']]
             for r in pairs),'402 and 408 disagree')
    for key in (lambda r:r['request'],lambda r:r['start'],old.start,lambda r:r['seed'],old.graph,
                lambda r:old.graph(r)[1],meaning):
        need(set(map(key,base)).isdisjoint(map(key,contacts)),'new panel overlaps previous snapshot')
    all_rows = base+contacts
    union = count(all_rows)
    need(union['requests']==len(all_rows)==len({(old.start(r),meaning(r)) for r in all_rows}), 'duplicate goal at reset')
    return dict(base=BASE,contacts=CONTACT,archive=rua.pairs.ARCHIVE,projection=digest(pairs+contacts),union=union,
                measured_262=count([r for r in base if r['source']=='262']),
                placement_or_sorting=count([r for r in base if r['source']!='402']),
                continuous=coverage(pairs+contacts),pairs=coverage(pairs),contacts_panel=coverage(contacts),
                native_scores=None,strict_ood=None,can_issue=False)


def submitted(plan,pin,ev,seal,archive=None):
    panel = rua.route(plan,pin)
    cat = rua.catalog(panel,archive)
    result = rua.HOSTS[panel].verify(cat,plan,pin,ev,seal)
    check = rua.summary(panel,result,ev)
    if panel=='pairs':
        jobs = plan['registration']['jobs']
        passed = [r['assigned']['strict'] for r in result['report']['rows']]
    else:
        jobs = plan['jobs']
        passed = [r['grade']['strict'] for r in result['rows']]
    ids = [r['request'] for r in jobs]
    rows = expand(panel,cat)
    chosen = set(ids)
    subset = [r for r in rows if r['request'] in chosen]
    need(len(ids)==len(chosen)==len(subset) and {r['start'] for r in subset}==set(plan['ids']), 'not a complete selection')
    cov = coverage(subset,dict(zip(ids,passed,strict=True)))
    grade = cov['outcomes']['all']
    need(check['outcomes']['all_in_group']==[grade['all_in_group'],grade['groups']] and
         check['outcomes']['strict']==grade['strict'],'host and group audit disagree')
    return dict(panel=panel,pin=pin,seal=seal,native=digest(result),certified=False,
                transport_fixture=plan['actor']['upper']==rua.PROBE,available=coverage(rows),submitted=cov)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--pairs-zip',type=Path)
    cli.add_argument('--batch',nargs=4,metavar=('PLAN','PIN','EVIDENCE','SEAL'))
    cli.add_argument('--out',type=Path)
    args = cli.parse_args()
    if args.batch:
        p,pin,name,seal = args.batch
        path = Path(name)
        ev = rua.contacts.ref.read(path) if path.suffix=='.gz' else read(path)
        data = submitted(read(Path(p)),pin,ev,seal,args.pairs_zip)
    else:
        data = inventory(args.pairs_zip)
    card = dict(version='atlas-process-inventory-v2',**data)
    if args.out:
        save(args.out,card)
    print(digest(card),canonical(card))


if __name__=='__main__':
    main()
