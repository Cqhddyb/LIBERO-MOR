"""Join archived 8B decisions to the same physical tools and the separate camera negative control."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-285-rua-physical-tools'),str(HERE.parent/'codex-286-rua-frame-archive')]
import exam284 as e
import audit285 as motion
import audit286 as camera
from recount285 import oracle,verify_choices


def panel():
    pair = e.evaluate()
    e.require(e.pin(pair)==e.pin(e.read(HERE/'card.json')),'changed router ratings')
    refs,bank = motion.evidence()
    census = motion.census(refs,bank)
    old = e.read(motion.HERE/'card.json')
    e.require(e.pin(old)=='12f4a5e5934c50fd81fa88ffafabb66223f5d6a41b93a754fe562bf459889eab' and
              old['physical']==census,'different tool bank')
    registry = camera.plans()
    result = dict(profile=e.PEER,paired=e.pin(pair),bank=census['bank'],new_trajectories=0,new_model_calls=0)
    for phase,(plan,subset) in e.panels().items():
        archive = registry[phase]
        camera.check(phase,archive,e.read(camera.HERE/(phase+'.json')))
        doc = e.read(HERE/(phase+'.json.gz'))
        answers = e.verify(doc,plan,pair['anchor'])
        table = oracle(subset,motion.subset(bank,subset))
        score = motion.compare(subset,answers,table)
        verify_choices(subset,table,doc,score)
        fault = camera.counterfactual(subset,answers,archive)
        for menu,views in score['menus'].items():
            for view,report in views.items():
                totals = report['total']
                reference = old[phase]['menus'][menu][view]['total']
                e.require(all(totals[k]==reference[k] for k in ('n','correct_tool_strict','any_tool_strict')),
                          'mismatched opportunity set')
                if view=='real':
                    e.require(totals['correct_success']+totals['correct_failure']==fault[menu]['verified']['correct'],
                              'control mismatched')
        result[phase] = dict(physical=score,negative_control=fault)
    return result


if __name__=='__main__':
    report = panel()
    e.require(e.pin(report)==e.pin(e.read(HERE/'panel.json')),'changed joint results')
    print(e.dump(report).decode())
