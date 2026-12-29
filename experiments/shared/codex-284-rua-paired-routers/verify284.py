"""Check the two sealed supervisors and their physical controls, including the separate camera omission study."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-287-rua-view-control')]
import panel284 as joint
from panel284 import e,camera
import tools285 as tools
import recount287 as views


def verify():
    physical = tools.verify()
    old = e.read(e.prior.HERE/'card.json')
    new = e.read(HERE/'card.json')
    side = joint.panel()
    fault = camera.recount()
    ablation = views.verify()
    for folder,name,value in [(HERE,'panel',side),(camera.HERE,'card',fault),(views.e.HERE,'card',ablation)]:
        e.require(e.pin(value)==e.pin(e.read(folder/(name+'.json'))),'joint verification failed')
    output = {'bank':side['bank'],'new_episodes':0,'new_calls':0,'receipts':{
        'choices_2B':e.pin(old),'choices_8B':e.pin(new),'physical_2B':e.pin(physical),'physical_8B':e.pin(side),
        'cache_fault_2B':e.pin(fault),'view_omission_2B':e.pin(ablation)}}
    for phase in ('dev','transfer'):
        rows = []
        for which,selection,execution in [('2B',old,physical[phase]),('8B',new,side[phase]['physical'])]:
            for menu,panel in execution['menus'].items():
                for kind,d in panel.items():
                    m = selection[phase]['card']['menus'][menu][kind]
                    r = d['total']
                    p = d['pairs']['split']
                    e.require(r['correct_success']+r['correct_failure']==m['selected_correct'] and
                              p['both_selected']==m['by_goal']['split']['both'],'different candidate or judge')
                    rows.append(dict(model=which,menu=menu,view=kind,n=r['n'],selected=m['selected_correct'],
                                strict=r['strict'],correct_failure=r['correct_failure'],invalid=r['invalid'],
                                switch_rescue=r['switch_rescue'],no_measured_solution=r['n']-r['any_tool_strict'],
                                split_n=p['n'],split_selected=p['both_selected'],split_strict=p['both_strict'],
                                split_intended_tool=p['both_correct_tool'],all_eight=d['all_eight']))
        output[phase] = rows
    return output


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--json',action='store_true')
    args = p.parse_args()
    result = verify()
    if args.json:
        print(e.dump(result).decode())
    else:
        print('Transfer | tool chosen, strict / n | split both layouts: chosen, strict / n | all eight')
        for d in result['transfer']:
            print('{model:2} {menu:8} {view:4} | {selected:4} {strict:4} / {n} | {split_selected:3} {split_strict:3}'
                  ' / {split_n} | {all_eight}'.format(**d))
        print('Offline combinations with measured tools; no online episodes. Bank:',result['bank'])
