"""Public recount. No dependency on saved images or simulator packages."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_push_panel as bank
from vla_diag_rua_push_panel import api,commitment,encode,need,pin,read,save,source

PILOT = 'b66ed18b527621b638c37abceb3f5c64c7b404452b8a4431412e08c6ad5de08d'
FULL = '1c06def46f6bf455223c5c65df72ca7f5c451efb03a38272060d96afb0768d68'


def published(pilot=False):
    doc = read(HERE/('pilot.json' if pilot else 'complete.json'))
    need(bank.validate(doc,pilot)==(PILOT if pilot else FULL),'reconstruction evidence changed')
    if not pilot:
        need(published(True)['records']==doc['records'][:8],'pilot changed')
    return doc


def replay():
    calls = {}
    for part in ('pilot','rest'):
        for r in read(source.HERE/f'live-{part}.json.gz')['rows']:
            c = r['call']
            need(c['question'] not in calls,'duplicate live call')
            calls[c['question']] = {k:c[k] for k in ('question','answer','packet')}
    card = bank.score([calls[x['question']] for x in bank.cells()])
    live = source.verify()
    need(card['paired']==live['crossed'] and all(card['decisions'][k]==live['overall'][k]
         for k in ('correct','valid','n')),'different archived decisions')
    return card


def constant():
    return bank.score([dict(packet=r['packet'],question=r['question'],answer='CONTINUE') for r in bank.cells()])


def check():
    doc = published()
    fixed = constant()
    need(encode(read(HERE/'fixture.json'))==encode(fixed),'wrong external example receipt')
    return dict(rebuild=pin(doc),prefixes=len(doc['records']),ticks=api.CUT*len(doc['records']),
                selector_fixture=fixed,existing_responses=replay(),new_model_calls=0)


def display():
    info = check()
    print('219 | clean observation rebuild only |',info['prefixes'],'prefixes |',info['ticks'],
          'simulation ticks |',info['existing_responses']['decisions']['n'],'original inputs | 0 new model calls')


if __name__=='__main__':
    result = check()
    print(pin(result),result)
