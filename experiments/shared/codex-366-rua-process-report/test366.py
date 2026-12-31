"""CPU readers only. No program, simulation, weight or service is invoked."""
from copy import deepcopy
from contextlib import redirect_stderr
import csv
import io
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_process_report as report


class ProcessReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.small = report.example('pilot-2b')
        cls.large = report.example('pilot-8b')
        cls.source = report.panel.large.HERE/'pilot'
        cls.ledger, _, cls.receipt = report.panel.large.read(cls.source)

    def test_published_pilots_keep_distinct_denominators(self):
        for name, item, signature, score in [
            ('pilot-2b',self.small,'040cb582da67236606deb4268a4d95b093eeff465ea61307f251463873a48f8e',4),
            ('pilot-8b',self.large,'75e7116af970fd06bc9d85ab25f02d6cb107085282b880e54278a86fdd435af0',9)]:
            card, rows = item
            self.assertEqual(report.pin(card),signature)
            self.assertEqual(card['object_pairs'],1)
            self.assertEqual(card['evidence']['proof'],'matched_cpu_calls')
            self.assertEqual([r['position'] for r in rows],list(range(16)))
            self.assertEqual(card['diagnosis']['outcomes']['strict']['overall'],report.panel.live.fraction(score,16))
            self.assertEqual(card['required_switch_strict'],report.panel.live.fraction(1,6))
            self.assertEqual(card['new_calls'],card['new_trials'])
            self.assertEqual(card['new_trials'],0)
            report.export(item,report.HERE/name,verify=True)

    def test_second_refusal_preserves_middle_but_no_terminal_claim(self):
        card, rows = self.small
        self.assertEqual(card['retries_issued'],3)
        self.assertEqual(card['paired_retries'],2)
        self.assertEqual(card['retries_without_endpoint'],1)
        self.assertEqual(card['matched_strict'],dict(gain=1,loss=1))
        self.assertEqual((rows[6]['stop_at'],rows[6]['middle'],rows[6]['stage']),
                         (560,'retry','no_confirmed_grasp'))
        self.assertTrue(rows[6]['held_560'])
        self.assertEqual(rows[15]['middle'],'wait')
        self.assertEqual(rows[4]['stop_at'],280)
        self.assertIsNone(rows[4]['held_560'])
        self.assertIsNone(rows[4]['middle'])
        for i in (4,6,15):
            self.assertGreater(rows[i]['blocked_ns'],0)
            for f in ('b_route_correct','strict','low_impact','witnessed','wait_strict','matched',
                      'recovered_with_carry','retained_uninterrupted'):
                self.assertIsNone(rows[i][f])
        self.assertFalse(rows[8]['strict'])
        self.assertTrue(rows[8]['wait_strict'])
        self.assertTrue(rows[9]['recovered_with_carry'])

    def test_external_host_cannot_claim_cpu_worker_or_invent_service_time(self):
        card, rows = report.external(self.ledger,self.receipt['plan'],self.receipt['ledger'])
        self.assertEqual(rows,self.large[1])
        self.assertEqual(card['evidence']['proof'],'declared')
        self.assertEqual(card['diagnosis'],self.large[0]['diagnosis'])
        self.assertIsNone(card['clock_ns']['service_inside_exchange'])
        self.assertIsNone(card['clock_ns']['isolated_model_compute'])
        self.assertNotIn('Qwen',report.render(card))
        self.assertIn('N/A',report.render(card))

    def test_partial_or_reordered_even_if_resealed(self):
        for rewrite in (lambda rows:rows[:-1],lambda rows:rows[::-1],lambda rows:rows[:-1]+rows[:1]):
            altered = deepcopy(self.ledger)
            altered['records'] = rewrite(altered['records'])
            altered['digest'] = report.pin(altered['records'])
            with self.assertRaises(ValueError):
                report.external(altered,self.receipt['plan'],report.pin(altered))

    def test_plan_and_seal_must_be_independent(self):
        lock, seal = self.receipt['plan'],self.receipt['ledger']
        for args in [(seal,lock),('0'*64,seal),(lock,'0'*64),(lock,seal,{},None),(lock,seal,None,'0'*64),
                     (lock,seal,{},report.pin({}))]:
            with self.assertRaises(ValueError):
                report.external(self.ledger,*args)
        with self.assertRaises(ValueError):
            report.example('transfer-2b')

    def test_stop_fixture_is_not_a_participant(self):
        folder = report.trace.SHARED/'codex-326-rua-return-smoke'
        control = report.trace.read(folder/'card.json')
        with self.assertRaisesRegex(ValueError,'self-test'):
            report.external(report.PILOT.archive(folder/'stops.json.gz'),control['plan'],control['ledger'])

    def test_clocks_reject_added_or_moved_wait(self):
        card, rows = self.large
        clocks = report.panel.live.clocks(self.ledger['records'],report.PILOT.fresh.PROFILE)
        adapter = report.trace.read(self.source/'card.json')['participant']['host']['adapter']
        service = card['clock_ns']['service_inside_exchange']
        self.assertEqual(report.clock_totals(clocks,adapter,service,rows),card['clock_ns'])
        with self.assertRaises(ValueError):
            report.clock_totals(clocks,adapter,adapter['peer_exchange_within_wait_ns']+1,rows)
        changed = deepcopy(rows)
        changed[0]['control_ns'] += rows[0]['blocked_ns']
        with self.assertRaises(ValueError):
            report.clock_totals(clocks,adapter,service,changed)
        with self.assertRaises(ValueError):
            report.files(card,changed)

    def test_export_html_and_csv_no_imputation_no_raw_data(self):
        outputs = report.files(*self.small)
        rows = list(csv.DictReader(io.StringIO(outputs['positions.csv'])))
        self.assertEqual((rows[4]['strict'],rows[8]['strict'],rows[9]['strict']),('','0','1'))
        self.assertTrue(all(rows[6][f]=='' for f in ('matched','strict','wait_strict','b_route_correct')))
        for value in ('<script','http://','https://','data:image','/home/',str(report.HERE),
                      '"prompt"','"commands"','"packet"'):
            self.assertNotIn(value,''.join(outputs.values()))
        self.assertIn(report.pin(self.small[0]),outputs['report.html'])
        self.assertIn('40/40',outputs['report.html'])
        self.assertIn('4/16',outputs['report.html'])

    def test_new_directory_only_and_recount_all_outputs(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/'run'
            hashes = report.export(self.small,folder)
            with self.assertRaises(FileExistsError):
                report.export(self.large,folder)
            for name in hashes:
                p = folder/name
                raw = p.read_bytes()
                p.write_bytes(raw.replace(b'\n',b'\r\n'))
                self.assertEqual(hashes,report.export(self.small,folder,verify=True))
                p.write_bytes(raw+b' ')
                with self.assertRaises(ValueError):
                    report.export(self.small,folder,verify=True)
                p.write_bytes(raw)

    def test_cli_rejects_mixed_sources_and_unpaired_worker(self):
        for args in (['--example','pilot-2b','--seal','0'*64], ['--ledger','x'],
                     ['--ledger','x','--plan','a','--seal','b','--worker-seal','c'],
                     ['--ledger','x','--plan','a','--seal','b','--worker','y'],
                     ['--example','transfer-8b','--out',str(report.HERE)]):
            with patch.object(sys,'argv',['process']+args),redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
                report.main()

    def test_transfer_archive_csv_reconciles_to_card(self):
        folder = report.HERE/'transfer-8b'
        card = report.trace.read(folder/'card.json')
        self.assertEqual(report.pin(card),'ee2b90f5ab2aa1470838caa76e448bd7f1769acdeac6f645734903cbdd4879bb')
        with (folder/'positions.csv').open(newline='',encoding='utf-8') as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([int(r['position']) for r in rows],list(range(640)))
        self.assertEqual(sum(int(r['ticks']) for r in rows),536480)
        self.assertEqual(sum(int(r['control_ns']) for r in rows),card['clock_ns']['control'])
        self.assertEqual(sum(r['strict']=='1' for r in rows),422)
        self.assertEqual(sum(r['strict']=='' for r in rows),2)
        for key in ('retained_uninterrupted','recovered_with_carry'):
            self.assertEqual(sum(r[key]=='1' for r in rows),card[key])
        self.assertEqual(rows[5]['matched'],'gain')
        self.assertEqual(rows[7]['matched'],'both')
        self.assertEqual(rows[449]['stop_at'],'280')


if __name__=='__main__':
    unittest.main()
