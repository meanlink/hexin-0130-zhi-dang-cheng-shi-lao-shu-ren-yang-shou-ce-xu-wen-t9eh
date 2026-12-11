"""认养接力记录的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class StewardshipsTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-stewardship', {'code': 'ST-JIA', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-stewardship', {'code': 'ST-JIA'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'ST-JIA', 'plot': 'PL-ASH', 'alias': 'a17-vol', 'starts': 20261115, 'expires': 20261231, 'state': 'active', 'liaison': '东巷认养联络台', 'visited_plot': 1}
        payload['code'] = ' bad / internal '
        self.rejected('register-stewardship', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-stewardship')['items']), 3)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-stewardship', {'code': 'ST-JIA', 'plot': 'PL-ASH', 'alias': 'a17-vol', 'starts': 20261115, 'expires': 20261231, 'state': 'active', 'liaison': '东巷认养联络台', 'visited_plot': 1}, 'duplicate_code')
        history = self.call('revisions-stewardship', {'code': 'ST-JIA'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'ST-JIA')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-stewardship', {'code': 'ST-JIA', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-stewardship', {'code': 'ST-JIA'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-stewardship', {'code': 'ST-JIA', 'if_revision': 1})
        self.assertNotIn('ST-JIA', [row['code'] for row in self.call('browse-stewardship')['items']])
        changes = self.call('revisions-stewardship', {'code': 'ST-JIA'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-stewardship', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-stewardship', {'plot': 'PL-ASH'}, 'admin')['items']
        self.assertTrue(any(row['code'] == 'ST-JIA' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-stewardship', {'code': 'ST-JIA', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-stewardship', {'code': 'ST-JIA'}, 'admin')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-stewardship', {'code': 'ST-JIA', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-stewardship', {'code': 'ST-JIA'})['revisions']), 1)

    def test_end_is_inclusive_for_handoff(self):
        result = self.call('stewardship-on-day', {'code': 'ST-JIA', 'day': 20261231})
        self.assertEqual(result['status'], 'serving')
        self.assertEqual(result['plot'], 'PL-ASH')

    def test_expired_stewardship_discloses_no_plot(self):
        result = self.call('stewardship-on-day', {'code': 'ST-JIA', 'day': 20270101})
        self.assertEqual(result['status'], 'none')
        self.assertEqual(result['plot'], None)
