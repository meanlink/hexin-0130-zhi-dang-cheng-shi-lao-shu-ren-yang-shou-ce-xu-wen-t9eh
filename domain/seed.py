"""Seed a new catalog and replay the local service in an isolated store."""
import json
from pathlib import Path

from domain.commands import OPERATIONS
from domain import street_plots, stewardships, handbook_entries, plot_dialogues, handoff_notes
from runtime.errors import BusinessError

DAY = Path(__file__).resolve().parents[1] / "fixtures" / "day.json"

# The winter handbook keeps 512 in-use entries; only two of them carry a
# measured subsidence depth. The rest are generated filler entries that never
# mention subsidence or a depth unit, so they cannot match a depth follow-up.
HANDBOOK_TARGET_SIZE = 512
_FILLER_MATTERS = ('watering', 'inspection', 'report')
_FILLER_KEYWORDS = ('落叶 清扫', '标识 擦拭', '盖板 巡检', '枝条 整理', '碑面 除尘')


def sample():
    return json.loads(DAY.read_text(encoding="utf-8"))


def filler_handbook_entries(explicit):
    rows = []
    for index in range(HANDBOOK_TARGET_SIZE - len(explicit)):
        matter = _FILLER_MATTERS[index % len(_FILLER_MATTERS)]
        keywords = _FILLER_KEYWORDS[index % len(_FILLER_KEYWORDS)]
        rows.append({
            'code': f'HP-FILL-{index + 1:04d}',
            'plot': 'PL-ASH',
            'season': 'winter',
            'matter': matter,
            'action_text': f'冬季例行养护第 {index + 1} 项，按册执行并留痕。',
            'keywords': keywords,
            'page': 20 + (index % 200),
            'edition': 1 + index % 3,
            'plot_seen': 1,
        })
    return rows


def seed(conn):
    catalog = sample()['catalog']
    existing = conn.execute("SELECT value FROM service_metadata WHERE name='demo_catalog'").fetchone()
    result = {name: len(records) for name, records in catalog.items()}
    if existing is not None:
        return result
    for body in catalog['street_plots']:
        street_plots.register(conn, body, "admin")
    for body in catalog['stewardships']:
        stewardships.register(conn, body, "admin")
    for body in [*catalog['handbook_entries'], *filler_handbook_entries(catalog['handbook_entries'])]:
        handbook_entries.register(conn, body, "admin")
    result['handbook_entries'] = HANDBOOK_TARGET_SIZE
    for body in catalog['plot_dialogues']:
        plot_dialogues.register(conn, body, "admin")
    for body in catalog['handoff_notes']:
        handoff_notes.register(conn, body, "admin")
    conn.execute("INSERT INTO service_metadata(name, value) VALUES ('demo_catalog', 'ready')")
    return result


def demo(conn):
    transcript = []
    for label, command, role, body, expected in sample()['steps']:
        handler, roles = OPERATIONS[command]
        assert role in roles
        try:
            response = handler(conn, body, role)
        except BusinessError as error:
            response = error.payload()
        for field, value in expected.items():
            if response.get(field) != value:
                raise RuntimeError(f'{label}: {field} expected {value!r}, actual {response.get(field)!r}')
        transcript.append({'stage': label, 'command': command, 'request': body, 'result': response})
    return {'transcript': transcript}
