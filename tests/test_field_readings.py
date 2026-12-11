"""北池/南池同日读数、密封留痕、唯一复勘与并发幂等。"""
import threading

from tests.setup_case import Scenario
from runtime.errors import BusinessError
from runtime.storage import connect

DAY = 20261211
YESTERDAY = 20261210


class FieldReadingTests(Scenario):
    def _both_readings(self):
        self.call('record-field-reading', {
            'code': 'R-NORTH', 'plot': 'PL-NORTH', 'reading_day': DAY,
            'depth_mm': 12, 'reporter': 'n02-vol'}, 'operator')
        self.call('record-field-reading', {
            'code': 'R-SOUTH', 'plot': 'PL-SOUTH', 'reading_day': DAY,
            'depth_mm': 12, 'reporter': 's03-vol'}, 'operator')

    def test_late_same_day_report_cannot_overwrite_sealed_reading(self):
        self._both_readings()
        # 联络员已出发后才补来的 8 毫米，不能盖掉南池当天的 12 毫米。
        self.rejected('record-field-reading', {
            'code': 'R-SOUTH-LATE', 'plot': 'PL-SOUTH', 'reading_day': DAY,
            'depth_mm': 8, 'reporter': 's03-vol'}, 'reading_day_sealed', 'operator')
        sealed = self.call('get-field-reading', {'code': 'R-SOUTH'}, 'operator')
        self.assertEqual(sealed['depth_mm'], 12)

    def test_yesterday_report_is_kept_as_its_own_day_not_a_replacement(self):
        self._both_readings()
        self.call('record-field-reading', {
            'code': 'R-SOUTH-OLD', 'plot': 'PL-SOUTH', 'reading_day': YESTERDAY,
            'depth_mm': 8, 'reporter': 's03-vol'}, 'operator')
        with connect(self.path) as conn:
            days = [tuple(row) for row in conn.execute(
                'SELECT reading_day, depth_mm FROM field_readings WHERE plot=? ORDER BY reading_day',
                ('PL-SOUTH',))]
        self.assertEqual(days, [(YESTERDAY, 8), (DAY, 12)])

    def test_dispatch_picks_busy_bus_stop_plot_and_retry_does_not_double_send(self):
        self._both_readings()
        first = self.call('decide-plot-resurvey',
                          {'district': 'PARK-EAST', 'visit_day': DAY}, 'operator')
        second = self.call('decide-plot-resurvey',
                           {'district': 'PARK-EAST', 'visit_day': DAY}, 'operator')
        self.assertEqual(first['status'], 'dispatched')
        self.assertEqual(first['resurvey']['plot'], 'PL-NORTH')
        self.assertEqual(second['status'], 'already_decided')
        self.assertEqual(second['resurvey']['code'], first['resurvey']['code'])
        with connect(self.path) as conn:
            count = conn.execute('SELECT count(*) FROM plot_resurveys').fetchone()[0]
        self.assertEqual(count, 1)

    def test_both_threads_answer_with_two_readings_one_dispatch_and_pending_pool(self):
        self._both_readings()
        self.call('decide-plot-resurvey',
                  {'district': 'PARK-EAST', 'visit_day': DAY}, 'operator')
        for thread in ('D-NORTH', 'D-SOUTH'):
            with self.subTest(thread=thread):
                answer = self.call('answer-plot-handoff', {'code': thread, 'day': DAY})
                self.assertEqual(answer['status'], 'answered')
                self.assertEqual({row['plot'] for row in answer['readings']},
                                 {'PL-NORTH', 'PL-SOUTH'})
                self.assertEqual(answer['resurvey']['plot'], 'PL-NORTH')
                self.assertEqual(answer['pending'], ['PL-SOUTH'])
                for row in answer['readings']:
                    self.assertEqual(row['depth_cm'], 1.2)
                    self.assertEqual(row['entry']['code'], 'HP-W-2')

    def test_concurrent_decisions_converge_on_one_resurvey(self):
        self._both_readings()
        outcomes = []
        barrier = threading.Barrier(2)

        def decide():
            barrier.wait()
            try:
                outcomes.append(self.call(
                    'decide-plot-resurvey',
                    {'district': 'PARK-EAST', 'visit_day': DAY}, 'operator'))
            except BusinessError as error:
                outcomes.append(error.code)

        threads = [threading.Thread(target=decide) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        statuses = sorted(item['status'] for item in outcomes)
        self.assertEqual(statuses, ['already_decided', 'dispatched'])
        with connect(self.path) as conn:
            rows = conn.execute('SELECT plot FROM plot_resurveys').fetchall()
        self.assertEqual([tuple(row) for row in rows], [('PL-NORTH',)])

    def test_viewer_cannot_record_readings(self):
        self.rejected('record-field-reading', {
            'code': 'R-X', 'plot': 'PL-NORTH', 'reading_day': DAY,
            'depth_mm': 12, 'reporter': 'n02-vol'}, 'forbidden', 'viewer')

    def test_ended_thread_cannot_answer(self):
        self._both_readings()
        self.call('revise-stewardship', {'code': 'ST-SOUTH', 'if_revision': 1, 'state': 'ended'})
        answer = self.call('answer-plot-handoff', {'code': 'D-SOUTH', 'day': DAY})
        self.assertEqual(answer['status'], 'handoff_ended')
        self.assertEqual(answer['readings'], [])
