"""交接人签收回执的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class HandoffNotesTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-handoff-note', {'code': 'ACK-P', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-handoff-note', {'code': 'ACK-P'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'ACK-P', 'thread': 'D-JIA', 'entry': 'HP-W-1', 'edition_seen': 3, 'entry_seen': 1, 'speaker': 'a17-vol', 'received_day': 20261209, 'fold': '冬前巡池'}
        payload['code'] = ' bad / internal '
        self.rejected('register-handoff-note', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-handoff-note')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-handoff-note', {'code': 'ACK-P', 'thread': 'D-JIA', 'entry': 'HP-W-1', 'edition_seen': 3, 'entry_seen': 1, 'speaker': 'a17-vol', 'received_day': 20261209, 'fold': '冬前巡池'}, 'duplicate_code')
        history = self.call('revisions-handoff-note', {'code': 'ACK-P'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'ACK-P')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-handoff-note', {'code': 'ACK-P', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-handoff-note', {'code': 'ACK-P'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-handoff-note', {'code': 'ACK-P', 'if_revision': 1})
        self.assertNotIn('ACK-P', [row['code'] for row in self.call('browse-handoff-note')['items']])
        changes = self.call('revisions-handoff-note', {'code': 'ACK-P'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-handoff-note', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-handoff-note', {'thread': 'D-JIA'}, 'admin')['items']
        self.assertTrue(any(row['code'] == 'ACK-P' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-handoff-note', {'code': 'ACK-P', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-handoff-note', {'code': 'ACK-P'}, 'admin')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-handoff-note', {'code': 'ACK-P', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-handoff-note', {'code': 'ACK-P'})['revisions']), 1)

    def test_updated_manual_preserves_thread_but_voids_old_note(self):
        self.call('revise-handbook-entry',{'code':'HP-W-1','if_revision':1,'edition':4,'page':7})
        fresh = self.call('follow-plot-handoff',{'code':'D-JIA','day':20261209,'follow':'在哪一页'})
        self.assertEqual(fresh['entries'][0]['page'],7)
        old = self.call('handoff-note-status',{'code':'ACK-P','day':20261209})
        self.assertEqual(old,{'status':'reconfirm_handoff','evidence':[]})

    def test_end_of_stewardship_removes_loaned_context(self):
        self.call('revise-stewardship',{'code':'ST-JIA','if_revision':1,'state':'ended'})
        result = self.call('follow-plot-handoff',{'code':'D-JIA','day':20261209,'follow':'在哪一页'})
        self.assertEqual(result,{'status':'handoff_ended','entries':[]})

    def test_active_signature_must_match_printed_page(self):
        result = self.call('handoff-note-status', {'code': 'ACK-P', 'day': 20261209})
        self.assertEqual(result['status'], 'acknowledged')
        self.assertEqual(result['season'], 'winter')
