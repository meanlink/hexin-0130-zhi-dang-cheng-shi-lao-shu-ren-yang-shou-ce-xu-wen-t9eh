"""接班事项对话的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class PlotDialoguesTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-plot-thread', {'code': 'D-JIA', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-plot-thread', {'code': 'D-JIA'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'D-JIA', 'stewardship': 'ST-JIA', 'topic': '树池 沉陷', 'day_opened': 20261207, 'day_closed': 20261215, 'steward_seen': 1, 'allowed_phase': 'handoff'}
        payload['code'] = ' bad / internal '
        self.rejected('register-plot-thread', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-plot-thread')['items']), 3)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-plot-thread', {'code': 'D-JIA', 'stewardship': 'ST-JIA', 'topic': '树池 沉陷', 'day_opened': 20261207, 'day_closed': 20261215, 'steward_seen': 1, 'allowed_phase': 'handoff'}, 'duplicate_code')
        history = self.call('revisions-plot-thread', {'code': 'D-JIA'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'D-JIA')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-plot-thread', {'code': 'D-JIA', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-plot-thread', {'code': 'D-JIA'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-plot-thread', {'code': 'D-JIA', 'if_revision': 1})
        self.assertNotIn('D-JIA', [row['code'] for row in self.call('browse-plot-thread')['items']])
        changes = self.call('revisions-plot-thread', {'code': 'D-JIA'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-plot-thread', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-plot-thread', {'stewardship': 'ST-JIA'}, 'admin')['items']
        self.assertTrue(any(row['code'] == 'D-JIA' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-plot-thread', {'code': 'D-JIA', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-plot-thread', {'code': 'D-JIA'}, 'admin')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-plot-thread', {'code': 'D-JIA', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-plot-thread', {'code': 'D-JIA'})['revisions']), 1)

    def test_elliptical_follow_uses_inherited_plot(self):
        result = self.call('follow-plot-handoff', {'code': 'D-JIA', 'day': 20261209, 'follow': '然后呢'})
        self.assertEqual(result['status'], 'quoted')
        self.assertEqual(result['plot'], 'PL-ASH')

    def test_request_cannot_override_plot(self):
        self.rejected('follow-plot-handoff', {'code': 'D-JIA', 'day': 20261209, 'follow': '然后呢', 'plot': 'WILD'}, 'unknown_fields')
