"""Synthetic serial exchange. Intentionally send B to the wrong bin to check supervisor authority."""
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_composed_live as app
from vla_diag_rua_composed_live import host, packet, wire, need, pin, sha

USER = 'put the soap in the wooden tray and the milk in the basket'


def sample(j,*,user=USER):
    rgb = bytes([10+j])*packet.SIZE+bytes([40+j])*packet.SIZE
    return wire.payload(host.prompt(user,host.FIELDS[j]),rgb)


def answer(line,value):
    text,_,views = packet.unpack(line)
    return app.reply(packet.key(text,views),value)


def config(rule='composed',code='direct'):
    return app.manifest(rule,code,pin('synthetic'),sha(Path(__file__).read_bytes()))


def fixture():
    for value in ('true','false','false'):
        line = sys.stdin.buffer.readline(530001)
        sys.stdout.buffer.write(answer(line,value))
        sys.stdout.buffer.flush()
    need(not sys.stdin.buffer.read(1),'unexpected extra question')


def host_rows(packets,replies,events):
    reg = dict(session=pin('session'),state=pin('state'),chain=pin('chain'),profile=pin('profile'),
               objects=['soap','milk'],goal='ap-br',initial='ar-bp')
    ds = []
    for j,(request,response,event) in enumerate(zip(packets,replies,events,strict=True)):
        text,_,views = packet.unpack(request)
        key = host.h.question(text,views)
        ds.append(dict(field=host.FIELDS[j],tick=280*(j+1),question=key,rgb=views,packet=sha(request[:-1]),
                       value=wire.parse_reply(response,key),reply=sha(response),
                       wait_ns=sum(c['wait_ns'] for c in event['calls'])+1000000))
    return [dict(registration=reg,receipt=dict(decisions=ds))]


def demo():
    cfg = config()
    packets = [sample(j) for j in range(2)]
    with TemporaryDirectory() as folder:
        log = Path(folder)/'serial.jsonl'
        output = BytesIO()
        with wire.worker([sys.executable,'-B','-I','-S',str(Path(__file__).resolve()),'fixture'],15) as ask:
            app.serve(BytesIO(b''.join(packets)),output,log,ask,cfg)
        cfg,events = app.read_log(log,pin(cfg),sha(log.read_bytes()))
    rows = host_rows(packets,output.getvalue().splitlines(keepends=True),events)
    decisions = [d['value'] for d in rows[0]['receipt']['decisions']]
    need(decisions==['true','false'],'the peer, not the evaluator, must choose the second route')
    report = app.verify(rows,events,cfg)
    return dict(synthetic=True,physics=False,model=False,score=None,outer=report['outer_questions'],
                inner=report['peer_calls'],commands=decisions)


if __name__=='__main__':
    if sys.argv[1:]==['fixture']:
        fixture()
    else:
        need(not sys.argv[1:],'unexpected argument')
        print(json.dumps(demo(),sort_keys=True))
