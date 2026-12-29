"""8B clarification peer. Only two images and the current visible dialogue reach this process."""
from contextlib import redirect_stdout
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-274-rua-tree-moe'),str(HERE.parent/'codex-030-benchmark-execution')]
import infer274 as core
from infer274 import need, sha, pin
import route_worker as model

GATE = 'e6f1130f2be0470b470d86eca4f23ae7f464cd2f74bfca67de3311c8d4421a5d'
MENU = (core.MENU[0],('PLATE','BASKET','ASK'),*core.MENU[2:],core.MENU[1])


def profile():
    files = [Path(__file__),Path(core.__file__),Path(model.__file__),Path(model.__file__).with_name('router8_pin.json')]
    return dict(model=model.pin()['revision'],sources={p.name:sha(p.read_bytes().replace(b'\r\n',b'\n')) for p in files},
                torch='2.11.0+cu128',transformers='4.57.6',device='cpu',threads=8,dtype='bfloat16',decoder='greedy_sdpa',
                warmups=2,limits=[*core.LIMITS,12],menu=[list(x) for x in MENU],
                architecture='Qwen3VLForConditionalGeneration',synthetic=GATE)


def unpack(packet):
    if packet==core.synthetic():
        return core.unpack(packet)
    key,text,rgb = core.split(packet)
    need(text.startswith('A single clarification is available before placement.\n') and
         all(text.count('\n'+k+': ')==1 for k in ('Original instruction','User update','Tools requested',
             'Current gripper opening')),'not a dialogue')
    markers = ('Output only PLATE, BASKET or ASK.', 'Inspect the gripper now.', 'Inspect the final scene.',
               'No further questions are allowed. Output only PLATE or BASKET.')
    stages = [i for i,s in enumerate(markers,1) if s in text]
    need(len(stages)==1,'not a registered task')
    stage = stages[0]
    if stage in (1,4):
        need(('\nUser clarification: ' in text)==(stage==4),'wrong clarification menu')
    return stage,key,text,rgb


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        core.serve(Path(sys.argv[1]),Path(sys.argv[2]),channel,profile(),model.verify_8b,unpack)
