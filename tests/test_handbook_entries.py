"""地块照管条目的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class HandbookEntriesTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-handbook-entry', {'code': 'HP-W-1', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-handbook-entry', {'code': 'HP-W-1'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'HP-W-1', 'plot': 'PL-ASH', 'season': 'winter', 'matter': 'inspection', 'action_text': '从木围栏外沿记录树池沉陷，记录交给东巷联络台。', 'keywords': '树池 沉陷 桩板', 'page': 6, 'edition': 3, 'plot_seen': 1}
        payload['code'] = ' bad / internal '
        self.rejected('register-handbook-entry', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-handbook-entry', {'limit': 100})['items']), 100)
        count = self.call('browse-handbook-entry', {'limit': 1})['next']
        self.assertTrue(count)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-handbook-entry', {'code': 'HP-W-1', 'plot': 'PL-ASH', 'season': 'winter', 'matter': 'inspection', 'action_text': '从木围栏外沿记录树池沉陷，记录交给东巷联络台。', 'keywords': '树池 沉陷 桩板', 'page': 6, 'edition': 3, 'plot_seen': 1}, 'duplicate_code')
        history = self.call('revisions-handbook-entry', {'code': 'HP-W-1'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'HP-W-1')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-handbook-entry', {'code': 'HP-W-1', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-handbook-entry', {'code': 'HP-W-1'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-handbook-entry', {'code': 'HP-W-1', 'if_revision': 1})
        self.assertNotIn('HP-W-1', [row['code'] for row in self.call('browse-handbook-entry')['items']])
        changes = self.call('revisions-handbook-entry', {'code': 'HP-W-1'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-handbook-entry', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-handbook-entry', {'plot': 'PL-ASH', 'limit': 100}, 'admin')['items']
        self.assertEqual(len(results), 100)
        pointed = self.call('get-handbook-entry', {'code': 'HP-W-1'}, 'admin')
        self.assertEqual(pointed['plot'], 'PL-ASH')

    def test_reviewer_permissions(self):
        self.rejected('withdraw-handbook-entry', {'code': 'HP-W-1', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-handbook-entry', {'code': 'HP-W-1'}, 'admin')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-handbook-entry', {'code': 'HP-W-1', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-handbook-entry', {'code': 'HP-W-1'})['revisions']), 1)

    def test_disagreeing_same_edition_requires_editor(self):
        self.call('register-handbook-entry', {'code':'HP-W-X','plot':'PL-ASH','season':'winter','matter':'inspection',
            'action_text':'移开围栏前告知绿化队','keywords':'树池','page':7,'edition':3,'plot_seen':1})
        result = self.call('lookup-plot-instructions', {'plot':'PL-ASH','query':'树池'})
        self.assertEqual(result['status'],'conflicting_handbook')
        self.assertEqual(result['entries'],[])

    def test_plot_bounded_current_handbook(self):
        result = self.call('lookup-plot-instructions', {'plot': 'PL-ASH', 'query': '树池 沉陷'})
        self.assertEqual(result['status'], 'quoted')
        self.assertEqual(result['season'], 'winter')

    def test_dormant_valve_hides_watering_entry(self):
        result = self.call('lookup-plot-instructions', {'plot': 'PL-ASH', 'query': '浇水'})
        self.assertEqual(result['status'], 'no_instruction')
