"""限定地块季节和在用设施，按事项选择最新条目，发生同版冲突时拒绝输出。"""
import json
import math
from domain.measures import parse_depths
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('plot', 'season', 'matter', 'action_text', 'keywords', 'page', 'edition', 'plot_seen')
TABLE = 'handbook_entries'


def values_for(conn, body):
    values = {
        'plot': read(body, 'plot', 'code'),
        'season': read(body, 'season', 'choice:spring:summer:autumn:winter'),
        'matter': read(body, 'matter', 'choice:watering:inspection:report'),
        'action_text': read(body, 'action_text', 'text'),
        'keywords': read(body, 'keywords', 'text'),
        'page': read(body, 'page', 'int:1:1000'),
        'edition': read(body, 'edition', 'int:1:1000'),
        'plot_seen': read(body, 'plot_seen', 'int:1:1000000'),
    }
    require(conn, 'street_plots', values['plot'], live=True)

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM handbook_entries_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO handbook_entries_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
        (code, item['revision'], role, action, snapshot),
    )
    return item


def sync_measures(conn, code, keywords):
    """Maintain the sparse depth index for one entry's keyword text."""
    conn.execute('DELETE FROM handbook_measures WHERE entry=?', (code,))
    for depth in sorted(set(parse_depths(keywords))):
        conn.execute(
            'INSERT INTO handbook_measures(entry, measure_mm) VALUES (?, ?)',
            (code, depth),
        )


def register(conn, body, role):
    code = read(body, 'code', 'code')
    expect(body, ('code', *FIELDS))
    if pick(conn, TABLE, code):
        raise BusinessError('Existing code has its own revision history', code='duplicate_code')
    values = values_for(conn, body)
    conn.execute(
        'INSERT INTO handbook_entries(code, plot, season, matter, action_text, keywords, page, edition, plot_seen) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (code, *(values[name] for name in FIELDS)),
    )
    sync_measures(conn, code, values['keywords'])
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
        'UPDATE handbook_entries SET plot=?, season=?, matter=?, action_text=?, keywords=?, page=?, edition=?, plot_seen=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    sync_measures(conn, previous['code'], values['keywords'])
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE handbook_entries SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM handbook_entries WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'plot': 'code', 'season': 'choice:spring:summer:autumn:winter', 'matter': 'choice:watering:inspection:report', 'action_text': 'text', 'keywords': 'text', 'page': 'int:1:1000', 'edition': 'int:1:1000', 'plot_seen': 'int:1:1000000'}
    return read(body, column, policies[column])


from domain import street_plots


def evaluate(conn, body, role):
    plot = read(body,'plot','code')
    scope = street_plots.evaluate(conn,{'code':plot},role)
    if scope['status']!='scope_open':
        return {'status':'closed_plot','entries':[]}
    raw_query = read(body,'query')
    depths = parse_depths(raw_query)
    query = terms(raw_query)
    if depths:
        # Depth path: the sparse index answers with at most a handful of rows,
        # so the 512-entry catalog is never materialized for this request.
        placeholders = ','.join('?' for _ in depths)
        candidates = rows(conn, f"""SELECT e.* FROM handbook_measures AS m
                JOIN handbook_entries AS e ON e.code=m.entry
                WHERE e.plot=? AND e.season=? AND e.withdrawn=0 AND e.plot_seen=?
                  AND m.measure_mm IN ({placeholders})
                ORDER BY e.edition DESC, e.code""",
                (plot, scope['season'], scope['plot_revision'], *depths))
    else:
        candidates = rows(conn, """SELECT * FROM handbook_entries WHERE plot=? AND season=? AND withdrawn=0
                AND plot_seen=? ORDER BY edition DESC, code""",(plot,scope['season'],scope['plot_revision']))
    chosen, conflicts = {}, set()
    for entry in candidates:
        category = entry['matter']
        if not depths and (not query.intersection(terms(entry['keywords'])) or (category=='watering' and not scope['water_active'])):
            continue
        if category not in chosen:
            chosen[category] = entry
        elif chosen[category]['edition']==entry['edition'] and chosen[category]['action_text']!=entry['action_text']:
            conflicts.add(category)
    hits = [{'code':row['code'],'matter':key,'instruction':row['action_text'],'page':row['page'],
             'edition':row['edition'],'entry_revision':row['revision']}
             for key,row in sorted(chosen.items()) if key not in conflicts]
    return {'status':'conflicting_handbook' if conflicts else 'quoted' if hits else 'no_instruction',
            'entries':hits,'season':scope['season'],'conflicts':sorted(conflicts)}
