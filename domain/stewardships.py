"""校验掌握地块任务的在册接班人，暂停和终止立即撤销范围。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('plot', 'alias', 'starts', 'expires', 'state', 'liaison', 'visited_plot')
TABLE = 'stewardships'


def values_for(conn, body):
    values = {
        'plot': read(body, 'plot', 'code'),
        'alias': read(body, 'alias', 'code'),
        'starts': read(body, 'starts', 'int:20200101:21000101'),
        'expires': read(body, 'expires', 'int:20200101:21000101'),
        'state': read(body, 'state', 'choice:active:paused:ended'),
        'liaison': read(body, 'liaison', 'text'),
        'visited_plot': read(body, 'visited_plot', 'flag'),
    }
    require(conn, 'street_plots', values['plot'], live=True)
    if values['starts']>values['expires']:
        raise BusinessError('Stewardship end precedes its first day')
    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM stewardships_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO stewardships_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO stewardships(code, plot, alias, starts, expires, state, liaison, visited_plot) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE stewardships SET plot=?, alias=?, starts=?, expires=?, state=?, liaison=?, visited_plot=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE stewardships SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM stewardships WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'plot': 'code', 'alias': 'code', 'starts': 'int:20200101:21000101', 'expires': 'int:20200101:21000101', 'state': 'choice:active:paused:ended', 'liaison': 'text', 'visited_plot': 'flag'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    from domain.street_plots import evaluate as season
    claim = require(conn,TABLE,read(body,'code','code'))
    day = read(body,'day','int:20200101:21000101')
    scope = season(conn,{'code':claim['plot']},role)
    if claim['withdrawn'] or claim['state']!='active' or not claim['visited_plot'] or not claim['starts']<=day<=claim['expires']:
        return {'status':'none','plot':None}
    if scope['status']!='scope_open':
        return {'status':'none','plot':None}
    return {'status':'serving','plot':claim['plot'],'season':scope['season'],'plot_revision':scope['plot_revision'],
            'steward_revision':claim['revision'],'liaison':claim['liaison']}
