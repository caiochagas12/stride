"""Medidas corporais explícitas, separadas do perfil e do histórico de treino."""
import json
import math
from contextlib import closing
from datetime import date, datetime, timezone

from .storage import connect


def initialize_measurements(db_path):
    with closing(connect(db_path)) as db, db:
        db.execute('''CREATE TABLE IF NOT EXISTS body_measurements (
            kind TEXT NOT NULL CHECK(kind IN ('weight','waist')),
            date TEXT NOT NULL, value REAL NOT NULL CHECK(value > 0),
            PRIMARY KEY(kind,date))''')


def read_measurements(db):
    result = {'weight': {}, 'waist': {}}
    tables = {r['name'] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if 'athlete_profile_versions' in tables:
        for row in db.execute('SELECT payload FROM athlete_profile_versions ORDER BY version'):
            profile = json.loads(row['payload'])
            if profile.get('weight_date') and profile.get('weight_kg') is not None:
                result['weight'][profile['weight_date']] = profile['weight_kg']
    if 'body_measurements' in tables:
        for row in db.execute('SELECT kind,date,value FROM body_measurements'):
            result[row['kind']][row['date']] = row['value']
    return {kind: [{'date': day, 'value': value} for day, value in sorted(values.items())]
            for kind, values in result.items()}


def load_measurements(db_path):
    with closing(connect(db_path)) as db:
        return read_measurements(db)


def save_measurement(db_path, kind, day, value, *, today=None):
    if kind not in ('weight', 'waist'):
        raise ValueError('Tipo de medida inválido.')
    try:
        measured = date.fromisoformat(day)
    except (TypeError, ValueError):
        raise ValueError('Informe uma data válida no formato YYYY-MM-DD.') from None
    if measured.isoformat() != day or measured > (today or date.today()):
        raise ValueError('Data da medida inválida ou futura.')
    maximum = 600 if kind == 'weight' else 300
    if type(value) not in (int, float) or not math.isfinite(value) or not 1 <= value <= maximum:
        raise ValueError(f'Informe um valor entre 1 e {maximum}.')
    with closing(connect(db_path)) as db, db:
        journal = db.execute("SELECT 1 FROM sqlite_master WHERE name='nutrition_journal'").fetchone()
        if journal:
            previous = next((row for row in read_measurements(db)[kind] if row['date'] == day), None)
            has_revision = db.execute("SELECT 1 FROM nutrition_journal WHERE origin='real' AND kind=? AND day=?", (kind, day)).fetchone()
            audit_values = ([previous['value']] if previous and not has_revision else []) + [value]
            for audit_value in audit_values:
                payload = {'kind': kind, 'date': day, 'value': audit_value, 'source': 'legacy_api',
                           'origin': 'real', 'location': None, 'protocol': None}
                db.execute('INSERT INTO nutrition_journal(origin,kind,day,payload,created_at) VALUES (?,?,?,?,?)',
                           ('real', kind, day, json.dumps(payload, allow_nan=False), datetime.now(timezone.utc).isoformat()))
        db.execute('INSERT INTO body_measurements(kind,date,value) VALUES (?,?,?) '
                   'ON CONFLICT(kind,date) DO UPDATE SET value=excluded.value', (kind, day, value))
    return load_measurements(db_path)
