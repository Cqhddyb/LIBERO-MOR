"""Recount names and roles in SQLite, without importing the v2 inventory implementation."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sqlite3
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua as rua
from vla_diag_pair_host import canonical as enc, digest, need, read

EXPECTED = '500bf1d2c664135ae78d4cf85604974fe98fbc1f351aeac6b8474070b6d4cfa2'


def main():
    card = read(HERE/'card.json')
    need(digest(card)==EXPECTED,'unexpected card')
    db = sqlite3.connect(':memory:')
    db.execute('create table trials (id primary key, origin, axis, name, room, things, graph, goal, cell, scenario, unique(name,goal))')
    db.execute('create table objects (id,item,unique(id,item))')
    db.execute('create table specs (id primary key, name, bddl, terminal)')
    def add(q,src,axis,name,room,objects,goal):
        inv = sorted(objects)
        db.execute('insert into trials values (?,?,?,?,?,?,?,?,?,?)',
                   (q,src,axis,name,room,enc(inv),enc([room,inv]),enc(goal),enc([room,goal]),enc([room,inv,goal])))
        db.executemany('insert into objects values (?,?)',[(q,item) for item in objects])
    old = HERE.parent/'codex-408-atlas-cross-panel-census'
    oldcard = read(old/'card.json')
    doc = json.loads(gzip.decompress((old/'panels.json.gz').read_bytes()))
    need(digest(oldcard)==card['base'] and digest(doc)==oldcard['ledger'],'wrong v1')
    for r in doc['rows']:
        if r['source']!='402':
            add(r['request'],r['source'],r['axis'],r['start'],r['surface'],r['items'],sorted(r['relations']))
    for panel in ('pairs','contacts'):
        for start in rua.catalog(panel)['starts']:
            for side,key in enumerate(start['requests']):
                if panel=='pairs':
                    mod = rua.pairs.pairs.TASKS[start['code']]
                    role = start['axis']
                    src = '402'
                else:
                    mod,role,src = rua.contacts.task,'count','410'
                meta,spec = mod.generate(start['index'],side)
                goal = [role if role=='count' else 'slide',*meta['semantic']]
                add(key,src,role,start['id'],start['room'],meta['items'],goal)
                terminal, = (s for s in spec.splitlines() if s.lstrip().startswith('(:goal'))
                db.execute('insert into specs values (?,?,?,?)',
                           (key,start['id'],spec.replace(meta['instruction'],'_'),terminal))
    db.execute('create view same as select name from specs group by name having count(distinct bddl)=1 and count(distinct terminal)=1')
    columns = dict(requests='id',starts='name',surfaces='room',inventories='things',graphs='graph',meanings='goal',
                   surface_goals='cell',graph_goals='scenario')
    def check(row,where):
        sql = ','.join('count(distinct '+name+')' for name in columns.values())
        stats = dict(zip(columns,db.execute('select '+sql+' from trials where '+where).fetchone()))
        stats['objects'], = db.execute('select count(distinct item) from trials join objects using(id) where '+where).fetchone()
        hist = db.execute('select count(distinct room) from trials where '+where+' group by goal')
        stats['support_by_surfaces'] = dict(Counter(str(n) for n, in hist))
        need(stats==row,'relational mismatch for '+where)
    check(card['union'],'1')
    check(card['measured_262'],"origin='262'")
    check(card['placement_or_sorting'],"origin in ('262','307')")
    for label,sub in [('continuous',"origin in ('402','410')"),('pairs',"origin='402'"),('contacts_panel',"origin='410'")]:
        q = card[label]
        check(q['all'],sub)
        check(q['identical_except_instruction'],sub+' and name in (select name from same)')
        n, = db.execute('select count(*) from (select name from specs join trials using (id,name) where '+sub+
                        ' group by name having count(distinct terminal)=1)').fetchone()
        need(n==q['same_goal_groups'],'terminal-text grouping mismatch')
        for axis,part in q['by_axis'].items():
            check(part,sub+" and axis='"+axis+"'")
    print('SQL audit OK:',EXPECTED)


if __name__=='__main__':
    main()
