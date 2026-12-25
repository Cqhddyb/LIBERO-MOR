from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from stage_runtime import package, permitted, receive, line


class Runtime(unittest.TestCase):
    def test_members(self):
        for path in ('lib/libero/assets/../../init_files/a', 'lib/libero/assets/scenes/task.bddl',
                     'lib/libero/assets/stable_hope_objects/unknown/a.xml','lib/libero/init_files/t.pth',
                     'lib/libero/assets/scenes/.ssh/id_rsa','/lib/libero/assets/scenes/asset'):
            self.assertFalse(permitted('assets',path))
        self.assertFalse(permitted('interpreter','py/lib/training/example.hdf5'))
        self.assertFalse(permitted('interpreter','py/lib/passwd.pem'))
        self.assertFalse(permitted('policy','base/unknown.safetensors'))
        self.assertTrue(permitted('policy','base/model.safetensors'))
        self.assertFalse(permitted('policy','token/token'))
        self.assertFalse(permitted('policy','token/models--unknown/snapshots/main/tokenizer.json'))

    def test_framing(self):
        with TemporaryDirectory() as td:
            p=Path(td)
            for k in ('gl6','sim6'):
                folder=p/'sim2'/k;folder.mkdir(parents=True)
                (folder/'system.xml').write_bytes(b'allowed')
                (folder/'skip.bddl').write_bytes(b'do not send')
            io=BytesIO()
            doc=package(p,'simulator',io)
            raw=io.getvalue()
            self.assertNotIn(b'do not send',raw)
            self.assertEqual(receive(p/'new','simulator',BytesIO(raw)),doc)
            with self.assertRaises(FileExistsError): receive(p/'new','simulator',BytesIO(raw))
            for n,bad in enumerate((raw.replace(b'allowed',b'changed'),raw[:-3],raw+b'xx',
                        line(['sim2/gl6/../unsafe','data',0]),line(['sim2/gl6/x','link','../../../outside']))):
                dest=p/f'bad{n}'
                with self.assertRaises(ValueError): receive(dest,'simulator',BytesIO(bad))
                self.assertFalse((dest/'verified.json').exists())
