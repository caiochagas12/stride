"""Contexto confirmado pelo usuário, versionado e separado dos treinos."""
import json
import math
from contextlib import closing
from datetime import date, datetime, timezone
from .storage import connect

FIELDS = ('age', 'height_cm', 'weight_kg', 'weight_date', 'goal',
          'available_days', 'session_minutes', 'experience', 'restrictions',
          'preferences', 'check_in', 'excluded_exercises', 'accepted_exercises')


def initialize_profile(db_path):
    with closing(connect(db_path)) as db, db:
        db.execute('''CREATE TABLE IF NOT EXISTS athlete_profile_versions (
            version INTEGER PRIMARY KEY AUTOINCREMENT,
            confirmed_at TEXT NOT NULL, payload TEXT NOT NULL)''')


def load_profile(db_path):

    with closing(connect(db_path)) as db:
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='athlete_profile_versions'").fetchone()
        row = db.execute('SELECT version, confirmed_at, payload FROM athlete_profile_versions ORDER BY version DESC LIMIT 1').fetchone() if exists else None
    return {'version': row['version'] if row else None,
            'confirmed_at': row['confirmed_at'] if row else None,
            'profile': json.loads(row['payload']) if row else dict.fromkeys(FIELDS)}


def save_profile(db_path, profile, confirmed=False):
    if confirmed is not True:
        raise ValueError('Confirme os dados do perfil antes de salvar.')
    if not isinstance(profile, dict) or set(profile) - set(FIELDS):
        raise ValueError('Campos de perfil inválidos.')
    value = dict.fromkeys(FIELDS) | profile
    for field, low, high in [('age', 1, 120), ('height_cm', 30, 300),
                             ('weight_kg', 1, 600), ('available_days', 1, 7),
                             ('session_minutes', 1, 600)]:
        number = value[field]
        if number is not None and (type(number) not in (int, float)
                or not math.isfinite(number) or not low <= number <= high):
            raise ValueError(f'Valor inválido: {field}.')
    for field in ('age', 'available_days', 'session_minutes'):
        if value[field] is not None and type(value[field]) is not int:
            raise ValueError(f'Use um inteiro em {field}.')
    for field in ('goal', 'experience', 'restrictions', 'preferences', 'check_in'):
        text = value[field]
        if text is not None and (not isinstance(text, str) or not text.strip() or len(text) > 3000):
            raise ValueError(f'Texto inválido: {field}.')
    for field in ('excluded_exercises', 'accepted_exercises'):
        values = value[field]
        if values is not None and (not isinstance(values, list) or len(values) > 50 or any(
                not isinstance(v, str) or not v.strip() or len(v) > 200 for v in values)):
            raise ValueError(f'Lista inválida: {field}.')
    if (value['weight_kg'] is None) != (value['weight_date'] is None):
        raise ValueError('Informe peso e data da pesagem juntos.')
    if value['weight_date'] is not None:
        if not isinstance(value['weight_date'], str) or date.fromisoformat(value['weight_date']).isoformat() != value['weight_date'] or date.fromisoformat(value['weight_date']) > date.today():
            raise ValueError('Data da pesagem inválida ou futura.')
    initialize_profile(db_path)
    with closing(connect(db_path)) as db, db:
        db.execute('INSERT INTO athlete_profile_versions(confirmed_at,payload) VALUES (?,?)',
                   (datetime.now(timezone.utc).isoformat(), json.dumps(value, ensure_ascii=False, allow_nan=False)))
    return load_profile(db_path)
