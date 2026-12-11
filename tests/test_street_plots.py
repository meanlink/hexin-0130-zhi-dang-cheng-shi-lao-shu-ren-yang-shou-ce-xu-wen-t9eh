"""行道树认养地块的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class StreetPlotsTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-tree-plot', {'code': 'PL-ASH', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-tree-plot', {'code': 'PL-ASH'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'PL-ASH', 'district': 'PARK-EAST', 'species': '国槐', 'trees': 4, 'season': 'winter', 'water_active': 0, 'posted_plate': '东巷 19 号认养碑'}
        payload['code'] = ' bad / internal '
        self.rejected('register-tree-plot', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-tree-plot')['items']), 3)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-tree-plot', {'code': 'PL-ASH', 'district': 'PARK-EAST', 'species': '国槐', 'trees': 4, 'season': 'winter', 'water_active': 0, 'posted_plate': '东巷 19 号认养碑'}, 'duplicate_code')
        history = self.call('revisions-tree-plot', {'code': 'PL-ASH'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'PL-ASH')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-tree-plot', {'code': 'PL-ASH', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-tree-plot', {'code': 'PL-ASH'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-tree-plot', {'code': 'PL-ASH', 'if_revision': 1})
        self.assertNotIn('PL-ASH', [row['code'] for row in self.call('browse-tree-plot')['items']])
        changes = self.call('revisions-tree-plot', {'code': 'PL-ASH'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-tree-plot', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-tree-plot', {'district': 'PARK-EAST'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'PL-ASH' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-tree-plot', {'code': 'PL-ASH', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-tree-plot', {'code': 'PL-ASH'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-tree-plot', {'code': 'PL-ASH', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-tree-plot', {'code': 'PL-ASH'})['revisions']), 1)

    def test_season_locates_actual_plot(self):
        result = self.call('current-plot-season', {'code': 'PL-ASH'})
        self.assertEqual(result['season'], 'winter')
        self.assertEqual(result['water_active'], False)

    def test_unknown_plot_has_no_assumed_season(self):
        result = self.call('current-plot-season', {'code': 'PL-NS'})
        self.assertEqual(result['status'], 'plot_closed')
