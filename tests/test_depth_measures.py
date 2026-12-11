"""深度尺面归一：毫米与厘米都要引到同一条当季手册条目。"""
import tracemalloc

from tests.setup_case import Scenario


class DepthMeasureTests(Scenario):
    def test_millimeter_and_centimeter_resolve_to_same_entry(self):
        for follow in ('实测深度 8毫米', '实测深度 0.8厘米'):
            with self.subTest(follow=follow):
                result = self.call('lookup-plot-instructions', {'plot': 'PL-ASH', 'query': follow}, 'operator')
                self.assertEqual(result['status'], 'quoted')
                self.assertEqual([row['code'] for row in result['entries']], ['HP-W-1'])
        for follow in ('实测深度 12毫米', '实测深度 1.2厘米', '沉陷 12 mm', '沉陷一点二厘米'):
            with self.subTest(follow=follow):
                result = self.call('lookup-plot-instructions', {'plot': 'PL-ASH', 'query': follow}, 'operator')
                self.assertEqual([row['code'] for row in result['entries']], ['HP-W-2'])

    def test_depth_followup_keeps_working_inside_original_thread(self):
        for follow in ('沉陷 0.8厘米', '沉陷 8毫米'):
            with self.subTest(follow=follow):
                result = self.call('follow-plot-handoff', {'code': 'D-JIA', 'day': 20261211, 'follow': follow})
                self.assertEqual(result['status'], 'quoted')
                self.assertEqual(result['plot'], 'PL-ASH')
                self.assertEqual([row['code'] for row in result['entries']], ['HP-W-1'])

    def test_unrelated_depth_has_no_instruction(self):
        result = self.call('lookup-plot-instructions', {'plot': 'PL-ASH', 'query': '沉陷 99毫米'}, 'operator')
        self.assertEqual(result['status'], 'no_instruction')
        self.assertEqual(result['entries'], [])

    def test_catalog_has_512_live_entries_but_only_two_measured_depths(self):
        from runtime.storage import connect
        with connect(self.path) as conn:
            total = conn.execute('SELECT count(*) FROM handbook_entries WHERE withdrawn=0').fetchone()[0]
            measured = conn.execute('SELECT count(*) FROM handbook_measures').fetchone()[0]
        self.assertEqual(total, 512)
        self.assertEqual(measured, 2)

    def test_depth_request_peak_memory_under_96_kib(self):
        from domain import handbook_entries
        from runtime.storage import connect
        with connect(self.path) as conn:
            tracemalloc.start()
            result = handbook_entries.evaluate(
                conn, {'plot': 'PL-ASH', 'query': '树池沉陷实测 1.2厘米'}, 'operator')
            _, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
        self.assertLessEqual(peak, 96 * 1024)
        self.assertEqual([row['code'] for row in result['entries']], ['HP-W-2'])

    def test_revised_keywords_rebuild_the_sparse_index(self):
        from runtime.storage import connect
        self.call('revise-handbook-entry', {
            'code': 'HP-W-1', 'if_revision': 1,
            'keywords': '树池 沉陷 9毫米 0.9厘米 桩板'})
        with connect(self.path) as conn:
            rows = [tuple(row) for row in conn.execute(
                'SELECT entry, measure_mm FROM handbook_measures ORDER BY measure_mm')]
        self.assertEqual(rows, [('HP-W-1', 9), ('HP-W-2', 12)])
        result = self.call('lookup-plot-instructions', {'plot': 'PL-ASH', 'query': '0.9厘米'}, 'operator')
        self.assertEqual([row['code'] for row in result['entries']], ['HP-W-1'])
