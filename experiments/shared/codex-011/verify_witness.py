"""Validate the three exact replays and the fixed +/-3 and +/-6 mm sensitivity grid."""
from score import HERE, read, target_bits, unpack


def verify():
    data = read(HERE / 'witness.json')
    pending = {}
    for p in sorted((HERE / 'diagnostic').glob('oracle-*.json')):
        g = read(p)
        for r in g['rows']:
            if r['reference'] != 'pass':
                pending[int(p.stem.split('-')[1]), g['index'], r['cell']] = r
    assert len(pending) == len(data) == 3
    for case in data:
        r = pending.pop((case['task'], case['index'], case['cell']))
        ref = unpack(r, 365)
        assert [t['mm'] for t in case['trials']] == [0, -6, -3, 3, 6]
        good = []
        for t in case['trials']:
            assert t['states'] == {k: r['checkpoints'][k]['state'] for k in ('110', '130')}
            assert len(bytes.fromhex(t['actions'])) == 32
            frames = unpack(t, 365)
            assert frames[:130] == ref[:130]
            values = target_bits(frames[130:], case['cell'])
            if not t['mm']:
                assert frames == ref and t['actions'] == r['actions'] and t['status'] == r['reference']
            if t['status'] == 'pass':
                assert any(v & 4 for v in values) and all(v & 64 for v in values[-10:])
                good.append(t['mm'])
        print(case['task'], case['index'], case['cell'], 'passing offsets (mm)', good)
    assert not pending
    grid = read(HERE / 'grid.json')
    expected = [(y, z) for y in (-20, -10, 10, 20) for z in (0, -6)] + [(0, -10), (0, -14)]
    assert [(r['lateral_mm'], r['mm']) for r in grid] == expected
    source = read(HERE / 'diagnostic/oracle-4-1-drop.json')['rows'][0]
    assert source['cell'] == 'original_A' and source['reference'] == 'no_grasp'
    good = []
    for t in grid:
        assert t['states'] == {k: source['checkpoints'][k]['state'] for k in ('110', '130')}
        frames = unpack(t, 365)
        assert frames[:130] == unpack(source, 365)[:130] and len(bytes.fromhex(t['actions'])) == 32
        values = target_bits(frames[130:], source['cell'])
        if t['status'] == 'pass':
            assert any(v & 4 for v in values) and all(v & 64 for v in values[-10:])
            good.append((t['lateral_mm'], t['mm']))
    print('4 1 original_A passing grid (lateral, vertical) in mm', good)


if __name__ == '__main__':
    verify()
