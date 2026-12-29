"""Recount bounded confirmation controls. No simulator, policy or model API."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import independent265 as audit

PILOT = '8ca93d5dcae3d2e32cf12f70d830092e8a359a881eea7c8335aaf31e0a6aae95'
COMPLETE = '5528ffd469a92006eb7fc2f1435b18641ffacc49626c3de6abd1e97157ef648f'


def build():
    early = audit.read('pilot.json',PILOT)
    doc = audit.read('complete.json',COMPLETE)
    audit.require(early['pilot'] is True and doc['pilot'] is False and
                  audit.enc(early['surfaces'])==audit.enc(doc['surfaces'][:1]),'replaced pilot')
    audit.recount(early)
    writers = audit.recount(doc)
    matched,steps = 0,0
    for group in doc['surfaces']:
        trials = group['trials']
        steps += sum(x['witness']['ticks'] for x in trials)
        by_condition = {(x['side'],x['position']):x['prefix'] for x in trials if x['writer']=='direct'}
        for t in trials:
            if t['writer']=='skill':
                audit.require(t['prefix']==by_condition[t['side'],t['position']],'writer path disagreement')
                matched += 1
    return dict(profile='rua-inflight-confirmation-v1',plan=audit.PLAN,pilot=PILOT,complete=COMPLETE,
                by_writer=writers,matched_writer_paths=matched,controller_trials=sum(len(g['trials']) for g in doc['surfaces']),
                physical_ticks=steps,reference_ticks=sum(len(g['native']['states'])-1 for g in doc['surfaces']),
                task_score=None,policy_calls=0)


def verify():
    card = build()
    audit.require((HERE/'card.json').read_bytes().replace(b'\r\n',b'\n')==audit.enc(card)+b'\n','changed card')
    return card


def display(card):
    for name,item in card['by_writer'].items():
        print('265 |',name,'| injected before/after pairs with indistinguishable confirmations',
              item['same_host_different_execution'],'| middle callbacks: entered',item['entered_middle'],
              'confirmed',item['confirmed_middle'],'applied',item['applied_middle'],
              '| lost outer replies resolved',item['outer_receipts_resolved'],'| not a policy score')


if __name__=='__main__':
    display(verify())
