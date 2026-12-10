"""Regression checks for ordering, duplicate timestamps, gaps and chunk edges."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from argparse import Namespace
import contextlib
import io
import json

import pandas as pd

spec = importlib.util.spec_from_file_location('ped_signals', Path(__file__).with_name('analyze_pedestrian_signals.py'))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class StreamingTests(unittest.TestCase):
    def test_chunk_order_gap_conflict_and_censoring(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            facility = root / 'facility'
            facility.mkdir()
            rows = []
            base = 1796745000000
            # A bounded B run, a duplicate, a conflicting timestamp, an outage,
            # a reverse-ordered row and a second equipment stream.
            for sec, state, eq in [(0,'A','E1'), (1,'B','E1'), (2,'B','E1'),
                (3,'A','E1'), (3,'A','E1'), (4,'A','E1'), (4,'B','E1'),
                (10,'B','E1'), (9,'B','E1'), (11,None,'E1'), (0,'A','E2')]:
                row = {c: None for c in mod.COLS}
                row.update(ITST_ID='7', EQMN_ID=eq, REG_DT='2026-12-09 00:00:00',
                           TRSM_UTC_TIME=base+sec*1000, NT_PDSG_STAT_NM=state,
                           NT_PDSG_RMDR_CS=20 if state else None)
                rows.append(row)
            inp = root / 'input.csv'
            pd.DataFrame(rows).to_csv(inp, index=False)
            outputs = []
            for chunk in (2, 100):
                out = root / str(chunk)
                args = Namespace(input=inp, output_dir=out, crosswalk_dir=facility,
                                 sample_rows=3, sample_only=False, chunksize=chunk, gap_seconds=2.)
                with contextlib.redirect_stdout(io.StringIO()):
                    mod.analyze(args)
                outputs.append(pd.read_csv(out / '46_서울_보행신호_교차로별_관측현황.csv'))
                runs = pd.read_csv(out / 'pedestrian_signal_audit/raw_state_run_diagnostics.csv')
                b = runs[(runs.EQMN_ID == 'E1') & (runs.raw_state == 'B')].iloc[0]
                self.assertEqual(b.bounded_raw_runs, 1)
                self.assertEqual(b.mean_duration_lower_seconds, 1.)
                self.assertEqual(b.mean_duration_upper_seconds, 3.)
                self.assertFalse((out / '47_서울_보행신호_방향별_운영시간.csv').exists())
                self.assertFalse(list(out.glob('pedestrian_signal_*/000000.bin')))
                report = json.loads((out / 'pedestrian_signal_audit/summary.json').read_text(encoding='utf-8'))
                self.assertTrue(report['source_size_mtime_unchanged'])
            pd.testing.assert_frame_equal(*outputs)
            s = outputs[0].iloc[0]
            self.assertEqual(s.record_count, 11)
            self.assertEqual(s.equipment_duplicate_timestamp_rows, 2)
            self.assertEqual(s.equipment_conflicting_timestamp_groups, 1)
            self.assertEqual(s.equipment_gap_count, 1)
            self.assertEqual(s.source_order_backward_steps, 1)
            self.assertEqual(s.selected_field_duplicate_fingerprint_rows, 1)


if __name__ == '__main__':
    unittest.main()
