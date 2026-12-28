"""One terminated transfer. Its recorded prefix is NOT a completed shard or a retry list."""
from plan201 import encode, sha, need, slots, ticket, check, host

PIN = '75a5ab000e797d9ac88120dbc72e77500588faf139afa4e999a7978e0111046c'
PREFIX = '0da7acac04ac6bdafa6eb84cce2f334d66522383174472bf2b94cc812fcd6107'
EXCLUDED = {98:'withheld_mate',99:'missing_final_receipt',118:'reserved_only',119:'reserved_only'}


def verify(record):
    import handoff201 as h
    need(type(record) is dict and sha(encode(record))==PIN,'unknown interruption or replacement batch')
    ids = slots(7)
    rows = record['prefix']
    grant = h.contract(7)
    need(record['schema']=='rua-201-stopped-transfer-v1' and record['exit_code']==143 and
         record['source']==record['destination']==sha(encode(grant)) and record['screen']==h.GATE and
         record['assigned']==dict(roster=h.run.PLAN,slots=ids) and
         record['complete'] is record['session_receipts'] is None,'not the stopped session')
    need(record['missing_receipt']==ids[9]==99 and record['reserved_only']==ids[10:]==[118,119] and
         record['excluded']==ids[8:]==list(EXCLUDED) and len(rows)==9 and sha(encode(rows))==PREFIX and
         len(record['evidence'])==10 and all(i^1 in ids[:8] for i in ids[:8]),'changed observation cutoff')
    lines = ['handoff '+record['source']]
    for i,trace in zip(ids[:10],record['evidence'],strict=True):
        need(trace['slot']==i and trace['ticket']==ticket(i)['key'] and ticket(i)['mode']=='hold' and
             all(host.base.valid(trace[k]) for k in ('commands','primary','replay','views')),'wrong private binding')
    for i,row,trace in zip(ids[:9],rows,record['evidence'][:9],strict=True):
        check(i,row)
        need(row['replay']==trace['replay'] and row['wire']['commands']==trace['commands'],'motion not bound')
        lines.append(f'VERIFIED {i} hold {sha(encode(row))}')
    need(sha(('\n'.join(lines)+'\n').encode())==record['stdout'],'changed receipt sequence')
    return rows
