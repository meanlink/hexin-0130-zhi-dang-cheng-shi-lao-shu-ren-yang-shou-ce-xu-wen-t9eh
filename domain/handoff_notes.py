"""确认交接签收人、已读条目印本和查询关联仍然一致，输出供联络台归档的答复。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('thread', 'entry', 'edition_seen', 'entry_seen', 'speaker', 'received_day', 'fold')
TABLE = 'handoff_notes'


def values_for(conn, body):
    values = {
        'thread': read(body, 'thread', 'code'),
        'entry': read(body, 'entry', 'code'),
        'edition_seen': read(body, 'edition_seen', 'int:1:1000'),
        'entry_seen': read(body, 'entry_seen', 'int:1:1000000'),
        'speaker': read(body, 'speaker', 'code'),
        'received_day': read(body, 'received_day', 'int:20200101:21000101'),
        'fold': read(body, 'fold', 'text'),
    }
    require(conn, 'plot_dialogues', values['thread'], live=True)
    require(conn, 'handbook_entries', values['entry'], live=True)

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM handoff_notes_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO handoff_notes_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO handoff_notes(code, thread, entry, edition_seen, entry_seen, speaker, received_day, fold) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE handoff_notes SET thread=?, entry=?, edition_seen=?, entry_seen=?, speaker=?, received_day=?, fold=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE handoff_notes SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM handoff_notes WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'thread': 'code', 'entry': 'code', 'edition_seen': 'int:1:1000', 'entry_seen': 'int:1:1000000', 'speaker': 'code', 'received_day': 'int:20200101:21000101', 'fold': 'text'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    from domain.plot_dialogues import evaluate as continue_dialogue
    ack = require(conn,TABLE,read(body,'code','code'))
    day = read(body,'day','int:20200101:21000101')
    result = continue_dialogue(conn,{'code':ack['thread'],'day':day,'follow':'在哪一页'},role)
    if ack['withdrawn'] or day < ack['received_day'] or result['status']!='quoted':
        return {'status':'reconfirm_handoff','evidence':[]}
    thread = require(conn,'plot_dialogues',ack['thread'])
    owner = require(conn,'stewardships',thread['stewardship'])
    matched = next((entry for entry in result['entries'] if entry['code']==ack['entry']),None)
    if not matched or (matched['edition'],matched['entry_revision'],owner['alias']) != (
            ack['edition_seen'],ack['entry_seen'],ack['speaker']):
        return {'status':'reconfirm_handoff','evidence':[]}
    return {'status':'acknowledged','evidence':[matched],'season':result['season'],
            'liaison':owner['liaison'],'note_revision':ack['revision']}
