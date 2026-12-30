"""Offline report checks. Fixtures are previously verified summaries, never a CLI input."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_live_report as report


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.card = json.loads((HERE.parent/'codex-312-rua-live-card/participant.json').read_bytes())
        cls.prior = json.loads((HERE.parent/'codex-313-rua-required-switch/transfer.json').read_bytes())
        cls.feedback = cls.prior['participants']['named']
        cls.example = report.join(cls.card,cls.feedback)

    def test_different_ledger_or_panel(self):
        for other in [self.prior['participants']['boolean'],dict(self.feedback,panel='dev'),
                      dict(self.feedback,positions=580),dict(self.feedback,invalid_second=0)]:
            self.assertRaises(ValueError,report.join,self.card,other)

    def test_mismatched_counts(self):
        for what in ('pairs','finished','rate','eligibility','paths'):
            test = deepcopy(self.feedback)
            item = test['outcomes']['strict']
            axis = item['fixed_instruction']
            if what=='pairs':
                axis['both_finished'] += 1
            if what=='finished':
                item['finished'] += 1
            if what=='rate':
                axis['required']['rates']['both_choices'] = 1
            if what=='eligibility':
                axis['required']['n'] += 1
            if what=='paths':
                item['paths']['either'] += 1
            self.assertRaises(ValueError,report.join,self.card,test)

    def test_unknown_compute_not_host_wait(self):
        for key in ('model_compute','questions','returned_on_tick'):
            card = deepcopy(self.card)
            if key=='model_compute':
                card['timing'][key] = card['timing']['inside_control']['blocked']
            elif key=='questions':
                card['timing']['by_return']['560'][key] = 0
            else:
                card['control'][key] -= 1
            self.assertRaises(ValueError,report.join,card,self.feedback)

    def test_selftest_is_not_a_participant(self):
        folder,plan,_ = next(iter(report.live.SELFTEST.values()))
        ledger = report.live.v1.read(folder/'selftest.json')
        self.assertRaisesRegex(ValueError,'self-tests',report.build,ledger,plan)
        self.assertRaises(ValueError,report.build,ledger,'0'*64)

    def test_static_and_accessible(self):
        svg = ET.fromstring(report.figure(self.example))
        self.assertEqual({x.tag.split('}')[-1] for x in svg.iter()},{'title','desc','svg','text','rect'})
        labels = [x.text for x in svg if x.tag.endswith('}text')]
        for value in ['277/584','63/292','0/44','44/44','0/107','0/111','0.265 s']:
            self.assertIn(value,labels)
        self.assertIn('1751/1751',svg.find('{*}desc').text)

    def test_empty_rates_and_missing_times(self):
        edited = deepcopy(self.example)
        row = edited['feedback']['outcomes']['strict']['fixed_images']['required']
        row.update(n=0,counts=dict.fromkeys(row['counts'],0),rates=dict.fromkeys(row['rates']))
        edited['host']['score']['decisions']['retry_when_ready'] = report.live.fraction(0,0)
        self.assertGreaterEqual(report.figure(edited).count(b'>N/A<'),4)

    def test_verify_edits_and_no_overwrite(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'report'
            report.publish(self.example,path,False)
            self.assertEqual({f.name for f in path.iterdir()},{'report.json','report.svg'})
            report.publish(self.example,path,True)
            self.assertRaises(FileExistsError,report.publish,self.example,path,False)
            (path/'report.svg').write_text('<svg/>')
            self.assertRaisesRegex(ValueError,'changed report',report.publish,self.example,path,True)


if __name__=='__main__':
    unittest.main()
