"""Recording metadata shared by CLI imports and the Stride API."""
import math


SET_TYPES = ('working', 'warmup', 'drop')
PREPARATION_FIELDS = ('warmup_done', 'preparation_done')
CARDIO_FIELDS = ('modality', 'duration_seconds', 'distance_km', 'speed_kmh', 'incline_percent')


def validate_set_type(value='working'):
    if value not in SET_TYPES:
        raise ValueError('Tipo de série inválido: working, warmup ou drop.')


def validate_exercise_preparation(exercise):
    for field in PREPARATION_FIELDS:
        if field in exercise and type(exercise[field]) is not bool:
            raise ValueError(f'{field} deve ser true ou false; omita quando não informado.')


def read_preparation(row):
    return {field: bool(row[field]) for field in PREPARATION_FIELDS if row[field] is not None}


def validate_groups(exercises):
    groups = {}
    for exercise in exercises:
        if 'superset_group' not in exercise:
            continue
        group = exercise['superset_group']
        if not isinstance(group, str) or not group.strip() or group != group.strip() or len(group) > 12:
            raise ValueError('Grupo de supersérie deve ter de 1 a 12 caracteres.')
        identity = exercise.get('exerciseId')
        if not isinstance(identity, str) or not identity:
            identity = exercise.get('name')
        if not isinstance(identity, str) or not identity.strip():
            raise ValueError('Identifique os exercícios da supersérie.')
        groups.setdefault(group, set()).add(identity)
    if any(len(members) < 2 for members in groups.values()):
        raise ValueError('Uma supersérie precisa de pelo menos dois exercícios.')


def validate_cardio(entries):
    if not isinstance(entries, list) or len(entries) > 20:
        raise ValueError('Cardio deve ser uma lista de até 20 atividades.')
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) - set(CARDIO_FIELDS):
            raise ValueError('Atividade de cardio inválida.')
        modality = entry.get('modality')
        if not isinstance(modality, str) or not modality.strip() or len(modality) > 80:
            raise ValueError('Informe a modalidade de cardio em até 80 caracteres.')
        duration = entry.get('duration_seconds')
        if type(duration) is not int or not 1 <= duration <= 86400:
            raise ValueError('Duração do cardio deve ser de 1 a 86400 segundos.')
        for field, maximum in [('distance_km', 1000), ('speed_kmh', 200), ('incline_percent', 100)]:
            if field in entry:
                value = entry[field]
                if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= maximum:
                    raise ValueError(f'{field}: valor de cardio inválido.')


def migrate_recording(db):
    if 'set_type' not in {row[1] for row in db.execute('PRAGMA table_info(work_sets)')}:
        db.execute("ALTER TABLE work_sets ADD COLUMN set_type TEXT NOT NULL DEFAULT 'working' CHECK(set_type IN ('working','warmup','drop'))")
    if 'superset_group' not in {row[1] for row in db.execute('PRAGMA table_info(exercises)')}:
        db.execute('ALTER TABLE exercises ADD COLUMN superset_group TEXT')
    columns = {row[1] for row in db.execute('PRAGMA table_info(exercises)')}
    for field in PREPARATION_FIELDS:
        if field not in columns:
            db.execute(f'ALTER TABLE exercises ADD COLUMN {field} INTEGER CHECK({field} IN (0,1))')
    db.execute('''CREATE TABLE IF NOT EXISTS session_cardio (
        session_id INTEGER NOT NULL REFERENCES sessions(id), position INTEGER NOT NULL,
        modality TEXT NOT NULL, duration_seconds INTEGER NOT NULL CHECK(duration_seconds BETWEEN 1 AND 86400),
        distance_km REAL CHECK(distance_km BETWEEN 0 AND 1000),
        speed_kmh REAL CHECK(speed_kmh BETWEEN 0 AND 200),
        incline_percent REAL CHECK(incline_percent BETWEEN 0 AND 100),
        PRIMARY KEY(session_id,position))''')


def write_cardio(db, session_id, entries):
    db.execute('DELETE FROM session_cardio WHERE session_id=?', (session_id,))
    for position, entry in enumerate(entries):
        db.execute('INSERT INTO session_cardio VALUES (?,?,?,?,?,?,?)',
                   (session_id, position, *(entry.get(field) for field in CARDIO_FIELDS)))


def read_cardio(db, session_id):
    return [{key: row[key] for key in CARDIO_FIELDS if row[key] is not None}
            for row in db.execute('SELECT * FROM session_cardio WHERE session_id=? ORDER BY position', (session_id,))]
