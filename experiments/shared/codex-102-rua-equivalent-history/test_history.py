from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
import history_probe as hp
from run import run_packets


class HistoryTest(unittest.TestCase):
    def test_every_allowed_history(self):
        for pos, order in enumerate(hp.wire.ORDERS):
            for switch, update in enumerate(hp.wire.UPDATES):
                target = (pos%2) ^ switch
                meta = dict(stage=2,instruction=order,update=update,opening=0.54,
                            history=[hp.wire.OPTIONS[0][pos//2],hp.wire.OPTIONS[1][target]])
                x = hp.equivalent(meta)
                self.assertEqual(hp.equivalent(x),meta)
                self.assertEqual(x['history'],meta['history'])
                self.assertEqual(x['opening'],meta['opening'])
                self.assertNotEqual(x['instruction'],order)
                self.assertNotEqual(x['update'],update)
                bad = dict(meta,update=x['update'])
                with self.assertRaises(ValueError):
                    hp.equivalent(bad)

    def test_pixel_and_opening_integrity(self):
        rgb = np.zeros((2,256,256,3),dtype=np.uint8)
        meta = dict(stage=2,instruction=hp.wire.ORDERS[0],update=hp.wire.UPDATES[0],
                    opening=.27,history=['PUDDING','PLATE'])
        alt = hp.equivalent(meta)
        raw = hp.wire.pack(meta,rgb)
        desc = dict(original_query=hp.sha(raw),rgb=hp.online.live.rgb_pins(rgb),
                    prompt=hp.sha(hp.wire.text(alt).encode()))
        self.assertEqual(hp.make_packet(raw,desc,meta,alt),hp.wire.pack(alt,rgb))
        with self.assertRaises(ValueError):
            hp.make_packet(raw,desc,meta,dict(alt,opening=.2701))
        rgb[0,1,1,0]=1
        with self.assertRaises(ValueError):
            hp.make_packet(hp.wire.pack(meta,rgb),desc,meta,alt)

    def test_roster(self):
        rows = hp.frozen()['rows']
        source, seen = hp.source()
        self.assertEqual(len(set(r['query'] for r in rows)),36)
        for row,(expected,*_) in zip(rows,source,strict=True):
            self.assertNotIn(row['query'],seen)
            self.assertEqual({k:v for k,v in row.items() if k!='query'},expected)

    def test_pending_blocks_any_model_start(self):
        with TemporaryDirectory() as tmp, patch('run.model') as model:
            (Path(tmp)/'x.pending').touch()
            with self.assertRaises(ValueError):
                run_packets({'1'*64:b'x'},Path(tmp),['not-a-command'])
            model.assert_not_called()
