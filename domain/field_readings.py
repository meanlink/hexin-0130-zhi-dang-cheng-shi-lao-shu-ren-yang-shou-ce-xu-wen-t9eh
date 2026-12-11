"""地块实测深度与当趟复勘派单。

- 同一地块同一天只接受一笔读数，晚到的旧记录被拒绝，不会盖掉当天读数。
- 一个片区一天只派一趟复勘：唯一约束让并发提交和重试都收敛到同一处。
- 答复必须从仍有效的原对话线程进入，输出两处当天交代与同一趟去处。
"""
from runtime.errors import BusinessError
from runtime.records import expect, pick, read, require, rows

TABLE = 'field_readings'
FIELDS = ('plot', 'reading_day', 'depth_mm', 'reporter')


def register(conn, body, role):
    code = read(body, 'code', 'code')
    expect(body, ('code', *FIELDS))
    values = {
        'plot': read(body, 'plot', 'code'),
        'reading_day': read(body, 'reading_day', 'int:20200101:21000101'),
        'depth_mm': read(body, 'depth_mm', 'int:1:1000000'),
        'reporter': read(body, 'reporter', 'text'),
    }
    require(conn, 'street_plots', values['plot'], live=True)
    if pick(conn, TABLE, code):
        raise BusinessError('Existing code has its own identity', code='duplicate_code')
    sealed = conn.execute(
        'SELECT code FROM field_readings WHERE plot=? AND reading_day=?',
        (values['plot'], values['reading_day']),
    ).fetchone()
    if sealed is not None:
        raise BusinessError(
            'This plot already has a sealed reading for the day; the late report is kept out',
            code='reading_day_sealed',
        )
    conn.execute(
        'INSERT INTO field_readings(code, plot, reading_day, depth_mm, reporter) VALUES (?, ?, ?, ?, ?)',
        (code, *(values[name] for name in FIELDS)),
    )
    return {'code': code, **values}


def current(conn, body, role):
    return require(conn, TABLE, read(body, 'code', 'code'))


def browse(conn, body, role):
    limit = read(body, 'limit', 'int:1:100', default=30)
    where, values = [], []
    for column in FIELDS:
        if column in body:
            policy = {'plot': 'code', 'reading_day': 'int:20200101:21000101',
                      'depth_mm': 'int:1:1000000', 'reporter': 'text'}
            where.append(column + '=?')
            values.append(read(body, column, policy[column]))
    expect(body, ('limit', *FIELDS))
    where_sql = (' WHERE ' + ' AND '.join(where)) if where else ''
    matches = rows(conn, f'SELECT * FROM field_readings{where_sql} ORDER BY reading_day, code LIMIT ?',
                   (*values, limit))
    return {'items': matches}


def _district(conn, plot):
    plot_row = require(conn, 'street_plots', plot)
    return plot_row['district']


def decide_resurvey(conn, body, role):
    """在一个写事务内为片区当天选出唯一复勘去处，重复调用直接回读旧决定。"""
    expect(body, ('district', 'visit_day'))
    district = read(body, 'district', 'code')
    visit_day = read(body, 'visit_day', 'int:20200101:21000101')
    existing = conn.execute(
        'SELECT * FROM plot_resurveys WHERE district=? AND visit_day=?',
        (district, visit_day),
    ).fetchone()
    if existing is not None:
        return {'status': 'already_decided', 'resurvey': dict(existing)}
    readings = rows(conn, """SELECT r.*, p.public_facing FROM field_readings AS r
            JOIN street_plots AS p ON p.code=r.plot
            WHERE p.district=? AND r.reading_day=? AND p.withdrawn=0
            ORDER BY r.depth_mm DESC, p.public_facing DESC, r.code""", (district, visit_day))
    if not readings:
        raise BusinessError('No same-day readings to schedule a resurvey for', code='no_reading')
    target = readings[0]
    code = f"RS-{district}-{visit_day}"
    if target['public_facing']:
        reason = '同深读数中公交站口人流最密，优先复勘'
    else:
        reason = '当片区当天最深沉陷读数触发复勘'
    conn.execute(
        """INSERT INTO plot_resurveys(code, district, visit_day, plot, depth_mm, reason, decided_by)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (code, district, visit_day, target['plot'], target['depth_mm'], reason, role),
    )
    return {'status': 'dispatched',
            'resurvey': dict(conn.execute('SELECT * FROM plot_resurveys WHERE code=?', (code,)).fetchone())}


def answer(conn, body, role):
    """从原对话线程给出同片区两处当天交代和同一趟复勘去处。"""
    from domain import stewardships
    expect(body, ('code', 'day'))
    thread = require(conn, 'plot_dialogues', read(body, 'code', 'code'))
    day = read(body, 'day', 'int:20200101:21000101')
    if thread['withdrawn'] or not thread['day_opened'] <= day <= thread['day_closed']:
        return {'status': 'fresh_context_needed', 'readings': [], 'resurvey': None, 'pending': []}
    scope = stewardships.evaluate(conn, {'code': thread['stewardship'], 'day': day}, role)
    if scope['status'] != 'serving' or scope['steward_revision'] != thread['steward_seen']:
        return {'status': 'handoff_ended', 'readings': [], 'resurvey': None, 'pending': []}
    district = _district(conn, scope['plot'])
    readings = rows(conn, """SELECT r.code, r.plot, r.reading_day, r.depth_mm, r.reporter
            FROM field_readings AS r JOIN street_plots AS p ON p.code=r.plot
            WHERE p.district=? AND r.reading_day=? AND p.withdrawn=0
            ORDER BY r.depth_mm DESC, r.code""", (district, day))
    if not readings:
        return {'status': 'no_reading', 'readings': [], 'resurvey': None, 'pending': [],
                'plot': scope['plot'], 'district': district}
    resurvey_row = conn.execute(
        'SELECT * FROM plot_resurveys WHERE district=? AND visit_day=?',
        (district, day),
    ).fetchone()
    resurvey = dict(resurvey_row) if resurvey_row is not None else None
    served = {resurvey['plot']} if resurvey else set()
    pending = [item['plot'] for item in readings if item['plot'] not in served]
    for item in readings:
        item['depth_cm'] = item['depth_mm'] / 10
        item['entry'] = _entry_for_depth(conn, scope, district, item['depth_mm'])
    return {'status': 'answered', 'plot': scope['plot'], 'district': district,
            'readings': readings, 'resurvey': resurvey,
            'pending': pending, 'thread_revision': thread['revision']}


def _entry_for_depth(conn, scope, district, depth_mm):
    # The season's depth entry is authored on the district's reference plot but
    # answers every plot in the same district: match on canonical millimeters.
    row = conn.execute("""SELECT e.code, e.plot, e.action_text, e.page, e.edition
            FROM handbook_measures AS m
            JOIN handbook_entries AS e ON e.code=m.entry
            JOIN street_plots AS p ON p.code=e.plot
            WHERE p.district=? AND e.season=? AND e.withdrawn=0 AND e.plot_seen=?
              AND m.measure_mm=?
            ORDER BY e.edition DESC, e.code LIMIT 1""",
            (district, scope['season'], scope['plot_revision'], depth_mm)).fetchone()
    return dict(row) if row is not None else None
