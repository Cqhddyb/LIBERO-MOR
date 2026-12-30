"""Make the development illustration from measured digital events only. Requires Pillow and a TrueType font."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from PIL import Image,ImageDraw,ImageFont
import audit294 as audit
from audit294 import a,m,need


def traces():
    raw = a.checked('pilot',a.PILOT)
    grid = a.card.grid(raw)
    src = audit.bind(raw,a.load(audit.HERE/'pilot.json.gz',audit.PILOT),'pilot')
    for p,r in src:
        t = p['ticket']
        if t['slot']!=1 or t['arm']!='both':
            continue
        source = r['origin']
        dest = 'basket' if source=='tray' else 'tray'
        user = 'ar-bp' if source=='tray' else 'ap-br'
        f = grid[1,user,t['branch']]['both']
        need(f['start']=='wrong_bin' and f['strict'] and not f['opposite'],'wrong development case')
        s = p['physical']['streams']
        names = a.card.names(t['scene'])
        items = [('a',names[0]),(source,names[2 if source=='tray' else 3])]
        channels = [m.events(r['motion'][k],s['fingers'][name][280:560]) for k,name in items]
        held = {i for i,c in enumerate(s['atoms'][t['branch'][:2]][280:560],1) if c=='3'}
        joint = held&channels[0][2]&channels[1][1]
        need(len(joint)==r['events']['joint_samples'],'event count drift')
        yield source,dest,(channels[0][1],channels[1][1],joint),r['motion'][source]['final_xy_um']/1000,f


def draw(path):
    im = Image.new('RGB',(1640,1010),'white')
    d = ImageDraw.Draw(im)
    ink,muted,blue,amber,teal = '#162d46','#496178','#245aa9','#a64a14','#086d65'
    def text(x,y,msg,size=28,color=ink,bold=False,right=False):
        try:
            font = ImageFont.truetype('arialbd.ttf' if bold else 'arial.ttf',size)
        except OSError:
            font = ImageFont.truetype('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf',size-2)
        d.text((x,y),msg,font=font,anchor='rm' if right else 'lm',fill=color)
    text(54,54,'Two strict finishes, two different ways to move a bowl',48,ink,True)
    text(54,112,'Kitchen  /  one development start  /  opposite delivery instructions  /  fixed geometry controller',29,muted)
    text(54,185,'Recovery window',27,muted,True)
    text(1186,185,'End of episode  ·  42 s',27,muted,True)
    left,step = 308,2.95
    for sec in range(14,29,2):
        text(left+20*(sec-14)*step-14,185,str(sec)+'s',24,muted)
    for n,(source,dest,series,mm,f) in enumerate(traces()):
        y = 222+n*315
        d.rectangle((42,y,1598,y+61),fill='#eef3f8')
        text(55,y+31,f'{n+1}    Move the bowl from the {source} to the {dest}',29,ink,True)
        text(1186,y+31,'Strict: pass',29,ink,True)
        for sec in range(14,29,2):
            x = left+20*(sec-14)*step
            d.line((x,y+73,x,y+261),fill='#dde4eb',width=2)
        for j,(ticks,label,color) in enumerate(zip(series,['Bowl carried',source.capitalize()+' carried','Moved together'],[blue,amber,teal],strict=True)):
            v = y+106+j*62
            text(56,v,label,26,color,True)
            d.rectangle((left,v-13,left+280*step,v+13),fill='#f0f3f6')
            for i in ticks:
                d.rectangle((left+(i-1)*step,v-13,left+i*step,v+13),fill=color)
            if not ticks:
                text(left+15,v,'none',23,muted)
        text(1186,y+106,'Witness: '+('pass' if f['witnessed'] else 'not established'),27,blue if f['witnessed'] else amber,True)
        text(1186,y+168,'Original '+source+' shift',25,muted)
        text(1186,y+230,f'{mm:.1f} mm',38,ink,True)
    d.line((54,849,1582,849),fill='#d1dce4',width=2)
    text(54,890,'Carried: bilateral grip for at least 3 ticks, lift ≥30 mm and horizontal travel ≥100 mm on the same tick.',26)
    text(54,934,'Moved together: gripped container carries a bowl that is inside, touching it and above both motion thresholds.',26)
    text(54,977,'Shift is horizontal displacement from hand-back to the end. These are measured examples, not model scores.',24,muted)
    with path.open('xb') as f:
        im.save(f,format='PNG')


if __name__=='__main__':
    draw(Path(sys.argv[1]))
