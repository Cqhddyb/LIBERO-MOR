"""Public inventory is a catalog, not a leaderboard. SQL check across accepted panels only."""
from pathlib import Path
import sqlite3
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'), str(HERE.parent/'codex-440-atlas-process-quartet-kit')]
import bundle440 as parent
import vla_diag_atlas_process_coverage as old
import vla_diag_rua_carry as carry
from vla_diag_pair_host import need, read, digest, canonical

BASE = '5728845d0979dc09306167c673b35565a9e1d0869b0ad2181b569729a01747e4'


def append_groups(rows, starts, module):
    before = len(rows)
    for s in starts:
        quartet = []
        for j,rid in enumerate(s['requests']):
            job,text = module.generate(s['index'],j)
            need(job['seed']==s['seed'] and job['semantic']==s['meanings'][j] and job['request']==rid and
                 job['bddl']==s['bddl'][j]==old.sha(text), 'different compiler result')
            quartet.append(dict(request=rid,items=job['items'],surface=job['room'],seed=s['seed'],
                                meaning=(tuple(job['semantic']),),**old.fields(text,job['instruction'])))
        need(len(quartet)==4 and old.matched(quartet) and len({r['meaning'] for r in quartet})==4,
             'incomplete or different non-language specifications')
        rows.extend(quartet)
    for key in (lambda r:r['request'],lambda r:r['seed'],lambda r:r['physical'],old.old.graph):
        need(set(map(key,rows[:before])).isdisjoint(map(key,rows[before:])), 'previous coverage')


def count(rows):
    with sqlite3.connect(':memory:') as db:
        db.execute('create table trial(request text primary key, initial text, goal text, graph text, surface text, unique(initial,goal))')
        db.executemany('insert into trial values(?,?,?,?,?)',
                       [(r['request'],canonical(old.old.start(r)),canonical(r['meaning']),canonical(old.old.graph(r)),
                         r['surface']) for r in rows])
        names = ('requests','starts','meanings','graphs','surfaces')
        row, = db.execute('select count(*),count(distinct initial),count(distinct goal),count(distinct graph),count(distinct surface) from trial')
        return dict(zip(names,row,strict=True))


def census(cat):
    base = read(parent.HERE/'release.json')
    need(digest(base)==BASE and digest(parent.qualified())==base['catalog'], 'wrong 440 release')
    book,report = old.old.load()
    need(old.old.pin(report)==old.BASE, 'wrong 408 snapshot')
    rows = [dict(r,meaning=old.meaning(r)) for r in book['rows']+old.expand('contacts', old.rua.catalog('contacts'))]
    append_groups(rows,carry.lift.catalog()['starts'],carry.lift.task)
    need(count(rows)==base['coverage']['union'], 'base inventory mismatch')
    cut = len(rows)
    append_groups(rows,cat['starts'],carry.task)
    new = count(rows[cut:])
    same = base['coverage']['language_only']
    return dict(base=BASE, catalog=digest(cat), carry=new, union=count(rows),
                language_only={k:same[k]+new[k] for k in ('requests','starts')},
                independent_rooms=None, policy_score=None, additional_perturbation_trials=0)


if __name__=='__main__':
    doc = census(carry.catalog())
    if (HERE/'census.json').exists():
        need(canonical(doc)==canonical(read(HERE/'census.json')), 'wrong published count')
    print(canonical(doc))
    print('census',digest(doc))
