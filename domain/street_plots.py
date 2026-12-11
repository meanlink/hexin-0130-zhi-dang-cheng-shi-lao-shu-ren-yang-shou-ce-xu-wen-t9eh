"""用地块时令和在册设施解释适用季节范围。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('district', 'species', 'trees', 'season', 'water_active', 'posted_plate', 'public_facing')
TABLE = 'street_plots'


def values_for(conn, body):
    values = {
        'district': read(body, 'district', 'code'),
        'species': read(body, 'species', 'text'),
        'trees': read(body, 'trees', 'int:1:100'),
        'season': read(body, 'season', 'choice:spring:summer:autumn:winter'),
        'water_active': read(body, 'water_active', 'flag'),
        'posted_plate': read(body, 'posted_plate', 'text'),
        'public_facing': read(body, 'public_facing', 'flag', default=0),
    }

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM street_plots_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO street_plots_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO street_plots(code, district, species, trees, season, water_active, posted_plate, public_facing) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE street_plots SET district=?, species=?, trees=?, season=?, water_active=?, posted_plate=?, public_facing=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE street_plots SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM street_plots WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'district': 'code', 'species': 'text', 'trees': 'int:1:100', 'season': 'choice:spring:summer:autumn:winter', 'water_active': 'flag', 'posted_plate': 'text', 'public_facing': 'flag'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    plot = pick(conn,TABLE,read(body,'code','code'))
    if not plot or plot['withdrawn']:
        return {'status':'plot_closed','season':None}
    return {'status':'scope_open','district':plot['district'],'season':plot['season'],'plot_revision':plot['revision'],
            'water_active':bool(plot['water_active']),'trees':plot['trees']}
