"""Optional Chinese diagnostic card; Pillow and two caller-supplied Chinese TrueType fonts."""
import argparse
from functools import lru_cache
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pair_j2_333 as audit


def render(doc, seal, regular, bold):
    card = audit.verify(doc, seal)
    from PIL import Image, ImageDraw, ImageFont
    S = 2
    W, H = 1740, 1240
    ink, steel, muted, line = '#172e43', '#3e576b', '#50677a', '#d8e2ea'
    direct, skill, marker, paper = '#2455ac', '#169282', '#b64114', '#ffffff'
    image = Image.new('RGB', (W*S,H*S), '#f3f6f8')
    draw = ImageDraw.Draw(image)

    @lru_cache(None)
    def font(size, heavy):
        return ImageFont.truetype(str(bold if heavy else regular), size*S)

    def text(x,y,t,size,color=ink,heavy=False,anchor='lm',width=None):
        face = font(size,heavy)
        if width is not None and draw.textlength(t, font=face) > width*S:
            raise ValueError('line too wide for fonts: '+t)
        draw.text((x*S,y*S), t, font=face, fill=color, anchor=anchor)

    def box(x,y,w,h,fill,r=0):
        xy = [round(n*S) for n in (x,y,x+w,y+h)]
        draw.rounded_rectangle(xy, radius=r*S, fill=fill)

    def stroke(coords, color, thickness=1):
        draw.line([(round(x*S),round(y*S)) for x,y in coords], fill=color, width=thickness*S, joint='curve')

    def when(v):
        return '无' if v is None else str(v)

    rows = {x['tag']: x for x in doc['trials']}
    pairs = {k:card['comparisons']['Z'+k+'_H'+k] for k in 'ABCD'}
    cap = max(2, math.ceil(max(r['peak_mm'] for r in pairs.values())/5)*5)
    text(58,43,'VLA-DIAG    /    OPEN CONTROL                                      333    ·    J2',19,direct,True)
    text(58,104,'命令还没变，机械臂已经偏离了多少？',47,ink,True)
    text(59,160,'同一个客厅起点，每种控制方式各跑一对。只在编号 10–15 的六拍把肩关节力矩降至 80%，与原力矩逐拍比较。',25,steel,width=1600)
    text(1680,50,'8 次在线仿真  /  8 次独立回放',22,steel,True,'rm')
    text(58,221,'01   两条轨迹的机械臂末端距离',28,ink,True)
    text(1680,221,'纵轴：距离（mm）　横轴：命令编号　浅橙：干预期　竖线：20 号命令',21,muted,anchor='rm')
    for i,(k,label) in enumerate(zip('ABCD',('上层直控','固定小脑','每 20 拍选择控制方','委托中途可收回'),strict=True)):
        x,y = 56+(i%2)*824,258+(i//2)*276
        box(x,y,804,257,paper,15)
        row = pairs[k]
        text(x+25,y+35,k+'    '+label,24,ink,True)
        text(x+778,y+35,'前 20 拍命令相同，距离已达 %.2f mm' % row['same_commands_peak_11_20_mm'],20,
             marker,True,'rm',438)
        values = doc['distances_nm']['Z'+k+'_H'+k]
        left,top,w,h = x+70,y+65,695,100
        def axis(t):
            return left+w*t/279
        box(axis(10),top,axis(16)-axis(10),h,'#ffdecb')
        for val in (0,cap):
            z = top+h*(1-val/cap)
            text(left-11,z,str(val),16,muted,anchor='rm')
            stroke([(left,z),(left+w,z)], line)
        stroke([(axis(20),top),(axis(20),top+h)], '#869aab')
        stroke([(axis(t),top+h*(1-n/1e6/cap)) for t,n in enumerate(values)],direct,3)
        for t in (0,20,70,140,210,279):
            text(axis(t),top+h+18,str(t),16,muted,anchor='mm')
        text(x+24,y+224,'全程峰值 %.2f   ·   末拍 %.2f   ·   状态首次不同：%s 号   ·   命令首次不同：%s 号' %
             (row['peak_mm'],row['final_mm'],when(row['first_state_difference']),when(row['first_changed']['applied'])),
             20,steel,width=750)
    text(58,847,'02   实际执行了谁的动作？',28,ink,True)
    for x,c,label in ((1075,direct,'上层直控'),(1260,skill,'小脑执行'),(1455,marker,'中点收回下一段')):
        box(x,837,17,17,c,3)
        text(x+28,846,label,21,steel)
    box(56,886,1628,236,paper,15)
    for j,(tag,label) in enumerate(zip(('ZC','ZD','HC','HD'),('原力矩    C','原力矩    D','降力矩    C','降力矩    D'),strict=True)):
        y = 919+44*j
        text(85,y,label,20,ink,True)
        queries = rows[tag]['wire']['rows']
        for i,q in enumerate(queries):
            x = 253+44*i
            box(x,y-12,41,24,skill if q['writer'] == 'skill' else direct,3)
            if tag[1] == 'D' and i%2 and queries[i-1]['delegate'] and not q['delegate']:
                box(x,y-19,41,5,marker,1)
        count = card['trials'][tag]['accepted_takeovers']
        text(1655,y,('收回 %d 次' % count) if tag[1]=='D' else '不可收回',19,steel,anchor='rm')
    text(85,1092,'每格 10 拍；中点收回只影响下一段。命令从 0 开始编号，状态在对应命令执行后读取。',20,muted,width=1560)
    text(58,1164,'工程自检  /  两个高度反馈控制器只使用实测末端高度，没有学习策略，也不尝试完成抓放。轨迹接近不等于任务恢复。',21,ink,True,width=1620)
    text(58,1204,'20 Hz    ·    280 拍 / 次    ·    120 s 控制墙钟上限    ·    证据摘要 '+seal[:20],18,muted)
    return image.resize((W,H), Image.Resampling.LANCZOS)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('evidence', type=Path)
    cli.add_argument('--seal', required=True)
    cli.add_argument('--regular', type=Path, required=True)
    cli.add_argument('--bold', type=Path, required=True)
    cli.add_argument('--out', type=Path, required=True)
    args = cli.parse_args()
    result = render(audit.fb.read_gzip(args.evidence), args.seal, args.regular, args.bold)
    with args.out.open('xb') as out:
        result.save(out, format='PNG')
