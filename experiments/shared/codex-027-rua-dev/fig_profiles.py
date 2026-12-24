"""Render a static Chinese reading aid from the audited profiles (Pillow + two CJK fonts)."""
import argparse
from functools import lru_cache
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
INK, MUTED, RULE = '#172C39', '#476071', '#D7E1E6'
TEAL, RUST, LIGHT, GRAY = '#006F68', '#B34822', '#ECF2F4', '#8095A1'


def render(data, font_path, bold_path, output):
    scale = 2
    image = Image.new('RGB', (1540*scale, 1060*scale), 'white')
    draw = ImageDraw.Draw(image)

    @lru_cache(None)
    def font(size, bold):
        return ImageFont.truetype(str(bold_path if bold else font_path), size*scale)

    def label(x, y, text, size=23, color=INK, bold=False, anchor='lm'):
        draw.text((x*scale, y*scale), str(text), font=font(size, bold), fill=color, anchor=anchor)

    def line(x, y, a, b, color=RULE, width=1):
        draw.line((x*scale, y*scale, a*scale, b*scale), fill=color, width=width*scale)

    def title(x, y, k, text):
        label(x, y, k, 22, TEAL, True)
        label(x+56, y, text, 29, INK, True)

    label(53, 45, 'VLA-Diag    /    Core-560    /    事后描述性复算', 22, TEAL, True)
    label(50, 110, '成功率接近，模型会在哪些地方表现不同？', 46, INK, True)
    line(54, 167, 1486, 167, INK, 2)
    title(54, 220, '01', '同一策略遇到不同阶段的扰动')
    label(54, 271, 'CogACT · 同一批 40 个任务与初态组合', 23, MUTED)
    events = data['cogact']['paired_vs_s0_except_where_named']
    shift, slip = events['C3a_displacement'], events['C3b_grasp_slip']
    assert shift['both'] + shift['lost'] == slip['both'] + slip['lost']
    for i, (text, k, color) in enumerate([
        ('无扰动', shift['both']+shift['lost'], GRAY),
        ('抓前位移', shift['both']+shift['gained'], RUST),
        ('抓后打滑', slip['both']+slip['gained'], TEAL)]):
        y = 345 + i*80
        label(54, y, text, 25)
        line(194, y, 565, y, LIGHT, 25)
        line(194, y, 194+371*k/40, y, color, 25)
        label(594, y, f'{k}/40', 27, INK, True)
    label(54, 589, '计数为严格完成。打滑组 40 次均确认脱手。', 21, MUTED)
    line(732, 201, 732, 606)
    title(784, 220, '02', '成功门槛越高，领先者会改变')
    a, b = [data[k]['clean'] for k in ('pi05', 'pi0_fast')]
    label(784, 271, '20 个源任务 · 每项 5 个不同初态', 23, MUTED)
    label(784, 323, f"■   π0.5   {a['strict']}/100", 23, TEAL, True)
    label(1088, 323, f"■   π0-FAST   {b['strict']}/100", 23, RUST, True)
    for i in range(5):
        x = 853 + i*140
        for j, (counts, color) in enumerate([(a, TEAL), (b, RUST)]):
            v = counts['tasks_at_least_1_to_5'][i]
            cx = x-22+j*44
            top = 537 - v*7.3
            line(cx, 537, cx, top, color, 32)
            label(cx, top-19, v, 21, color, True, 'mm')
        label(x, 567, '≥'+str(i+1), 22, INK, False, 'mm')
    line(785, 537, 1485, 537)
    label(785, 605, '横轴：每项至少成功几次      纵轴：达标任务数（共 20 项）', 21, MUTED)
    line(54, 646, 1486, 646)
    title(54, 699, '03', '原布局两条指令都做对，交换位置后首抓还跟着目标走吗？')
    q = data['pi0_fast']['quartets']
    counts, n = q['original_both_strict_signatures'], q['original_both_strict_n']
    assert sum(counts.values()) == n and set(counts) <= {'ABBA', 'mixed_or_partial', 'ABAB'}
    label(54, 749, f"π0-FAST · 共 {q['n']} 组四格，其中 {n} 组在原布局下对 A、B 两条指令都严格完成。下图只看这 {n} 组。", 23, MUTED)
    x = 55
    for key, color in [('ABBA', RUST), ('mixed_or_partial', GRAY), ('ABAB', TEAL)]:
        for _ in range(counts.get(key, 0)):
            line(x, 811, x+63, 811, color, 32)
            x += 72
    for x, key, legend, color in [(54, 'ABBA', 'ABBA · 与原槽位一致', RUST),
                                  (601, 'mixed_or_partial', '混合或部分首抓', MUTED),
                                  (1084, 'ABAB', 'ABAB · 跟随目标身份', TEAL)]:
        label(x, 873, f'{counts.get(key, 0)}/{n}   {legend}', 24, color, True)
    label(54, 933, '读法：依次看原布局要求 A、B，再看换位后要求 A、B。字母表示实际首抓物体的身份。', 22, INK)
    line(54, 979, 1486, 979)
    label(54, 1019, '每次打滑后，机器人只能在该回合剩余时间内恢复。跨初态覆盖不等于回合内恢复；首抓模式不证明内部理解。', 21, MUTED)
    image.save(output, optimize=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('font', type=Path)
    p.add_argument('bold', type=Path)
    p.add_argument('out', type=Path)
    args = p.parse_args()
    render(json.loads((HERE / 'profiles.json').read_bytes())['models'], args.font, args.bold, args.out)
