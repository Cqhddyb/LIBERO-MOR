from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_rebuild as build


class CleanBuildTests(unittest.TestCase):
    def test_exact_expected_rows(self):
        jobs,leaves = build.reference()
        self.assertEqual(len(set(j['key'] for j in jobs)),80)
        self.assertEqual(len({tuple(v['rgb']) for r in leaves for v in r['views']}),135)
        self.assertEqual([i//16 for i in range(80)],[j['init'] for j in jobs])

    def test_rgb_channel_and_length(self):
        front,wrist = (bytes([i])*(256*256*3) for i in (1,2))
        pins = list(map(build.sha,(front,wrist)))
        build.check_rgb(front+wrist,pins)
        self.assertRaises(ValueError,build.check_rgb,wrist+front,pins)
        self.assertRaises(ValueError,build.check_rgb,front+wrist+b'\x00',pins)

    def test_no_old_command_option(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(build,'check_layout'),patch.object(build,'digest',return_value='pin'),\
                    patch.object(build.subprocess,'run') as run,patch('builtins.print'):
                build.group(root,0)
                build.group(root,15)
                for call,g in zip(run.call_args_list,[0,15],strict=True):
                    argv, = call.args
                    self.assertEqual(argv[-4:],['--rebuild',str(g),'--transfer' if g else '--dev',str(root/f'layout{g//4}')])
                    self.assertFalse(any('--'+n in argv for n in build.runner.NAMES))

    def test_cannot_reuse_or_dispatch_unknown(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertRaises(FileExistsError,build.pilot,root)
            self.assertRaises(ValueError,build.finish,root,'abc',1)
            self.assertRaises(ValueError,build.finish,root,'abc',5)
            self.assertRaises(ValueError,build.finish,root,None,1)

    def test_missing_raw_files_stop(self):
        with TemporaryDirectory() as tmp:
            self.assertRaises(FileNotFoundError,build.digest,Path(tmp),0)
            self.assertRaises(FileNotFoundError,build.check_layout,Path(tmp),0)


if __name__=='__main__':
    unittest.main()
