"""从仍有效的接班关系在同地块续问，不能通过请求覆盖地块、认养人或季节。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('stewardship', 'topic', 'day_opened', 'day_closed', 'steward_seen', 'allowed_phase')
TABLE = 'plot_dialogues'


def values_for(conn, body):
    values = {
        'stewardship': read(body, 'stewardship', 'code'),
        'topic': read(body, 'topic', 'text'),
        'day_opened': read(body, 'day_opened', 'int:20200101:21000101'),
        'day_closed': read(body, 'day_closed', 'int:20200101:21000101'),
        'steward_seen': read(body, 'steward_seen', 'int:1:1000000'),
        'allowed_phase': read(body, 'allowed_phase', 'choice:handoff:field-note'),
    }
    require(conn, 'stewardships', values['stewardship'], live=True)

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM plot_dialogues_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO plot_dialogues_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
        (code, item['revision'], role, action, snapshot),
    )
    return item


def register(conn, body, role):
    code = read(body, 'code', 'code')
    expect(body, ('code', *FIELDS))
    if pick(conn, TABLE, code):
        raise BusinessError('Existing code has its own revision history', code='duplicate_code')
    values = values_for(conn, body)
    conn.execute(
        'INSERT INTO plot_dialogues(code, stewardship, topic, day_opened, day_closed, steward_seen, allowed_phase) VALUES (?, ?, ?, ?, ?, ?, ?)',
        (code, *(values[name] for name in FIELDS)),
    )
    return remember(conn, code, role, 'registered')


def checked_revision(conn, body):
    code = read(body, 'code', 'code')
    previous = require(conn, TABLE, code, live=True)
    expected = read(body, 'if_revision', 'int:1:1000000000')
    if expected != previous['revision']:
        raise BusinessError('Revision moved, refresh before changing this record', code='stale_revision')
    return previous


def revise(conn, body, role):
    expect(body, ('code', 'if_revision', *FIELDS))
    previous = checked_revision(conn, body)
    values = values_for(conn, {**previous, **body})
    if all(previous[name] == values[name] for name in FIELDS):
        return previous
    conn.execute(
        'UPDATE plot_dialogues SET stewardship=?, topic=?, day_opened=?, day_closed=?, steward_seen=?, allowed_phase=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE plot_dialogues SET withdrawn=1, revision=revision+1 WHERE code=?',
        (previous['code'],),
    )
    return remember(conn, previous['code'], role, 'withdrawn')


def browse(conn, body, role):
    limit = read(body, 'limit', 'int:1:100', default=30)
    cursor = read(body, 'after', 'code', default=None)
    where = ['withdrawn=0']
    values = []
    if cursor is not None:
        where.append('code > ?')
        values.append(cursor)
    for column in FIELDS:
        if column in body:
            where.append(column + '=?')
            values.append(values_for_filter(column, body))
    expect(body, ('limit', 'after', *FIELDS))
    where_sql = ' AND '.join(where)
    matches = rows(conn, f'SELECT * FROM plot_dialogues WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'stewardship': 'code', 'topic': 'text', 'day_opened': 'int:20200101:21000101', 'day_closed': 'int:20200101:21000101', 'steward_seen': 'int:1:1000000', 'allowed_phase': 'choice:handoff:field-note'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    from domain import handbook_entries,stewardships
    expect(body,('code','follow','day'))
    thread = require(conn,TABLE,read(body,'code','code'))
    day = read(body,'day','int:20200101:21000101')
    follow = read(body,'follow')
    if thread['withdrawn'] or not thread['day_opened']<=day<=thread['day_closed']:
        return {'status':'fresh_context_needed','entries':[]}
    scope = stewardships.evaluate(conn,{'code':thread['stewardship'],'day':day},role)
    if scope['status']!='serving' or scope['steward_revision']!=thread['steward_seen']:
        return {'status':'handoff_ended','entries':[]}
    query = thread['topic'] if follow in ('怎么查看','然后呢','在哪一页') else follow
    match = handbook_entries.evaluate(conn,{'plot':scope['plot'],'query':query},role)
    return {**match,'plot':scope['plot'],'thread_revision':thread['revision'],
            'steward_revision':scope['steward_revision'],'phase':thread['allowed_phase']}
