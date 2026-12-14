"""Persistência do Stride no mesmo SQLite consultado pelo agente."""
import hashlib
import json
import math
import uuid
from contextlib import closing
from datetime import date, datetime, timezone

from .storage import connect, initialize, _validate_session
from .equipment import validate_equipment
from .exercise_names import english_exercise_name
from .exercise_muscles import exercise_muscle
from .load_reference import load_reference
from .tracker_limits import LIMITS
from .recording import read_cardio, write_cardio, validate_groups, read_preparation, PREPARATION_FIELDS
from .analysis import SCHEMA as ANALYSIS_SCHEMA, enqueue
from .profile import load_profile
from .planning import SCHEMA as PLANNING_SCHEMA
from .coach_review import SCHEMA as COACH_SCHEMA

SCHEMA = '''
CREATE TABLE IF NOT EXISTS routines (
    id TEXT PRIMARY KEY,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS session_details (
    session_id INTEGER PRIMARY KEY REFERENCES sessions(id),
    external_id TEXT NOT NULL UNIQUE,
    routine_id TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    exercise_metadata TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tracker_archive (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,
    source_key TEXT NOT NULL,
    payload TEXT NOT NULL,
    archived_at TEXT NOT NULL,
    UNIQUE(kind, source_key, payload)
);
CREATE TABLE IF NOT EXISTS openbot_deliveries (
    cycle_id TEXT PRIMARY KEY,
    status TEXT NOT NULL CHECK(status IN ('pending', 'sent')),
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    created_at TEXT NOT NULL,
    delivered_at TEXT
);
CREATE TABLE IF NOT EXISTS openbot_delivery_bootstrap (
    id INTEGER PRIMARY KEY CHECK(id = 1)
);
'''


def now():
    return datetime.now(timezone.utc).isoformat()


def initialize_tracker(db_path):
    initialize(db_path)
    with closing(connect(db_path)) as db, db:
        db.executescript(SCHEMA)
        db.executescript(ANALYSIS_SCHEMA)
        db.executescript(PLANNING_SCHEMA)
        db.executescript(COACH_SCHEMA)
        from .weekly import SCHEMA as WEEKLY_SCHEMA
        db.executescript(WEEKLY_SCHEMA)
        if db.execute('SELECT 1 FROM openbot_delivery_bootstrap WHERE id=1').fetchone() is None:
            from .jhony_review import closed_cycle_id
            try:
                cycle_id = closed_cycle_id(read_state(db))
            except ValueError:
                cycle_id = None
            if cycle_id is not None:
                db.execute("INSERT OR IGNORE INTO openbot_deliveries "
                           "(cycle_id, status, created_at) VALUES (?, 'pending', ?)",
                           (str(cycle_id), now()))
            db.execute('INSERT INTO openbot_delivery_bootstrap(id) VALUES (1)')


def pending_openbot_deliveries(db_path):
    with closing(connect(db_path)) as db:
        return [dict(row) for row in db.execute(
            "SELECT cycle_id, attempts FROM openbot_deliveries "
            "WHERE status='pending' ORDER BY created_at, cycle_id").fetchall()]


def mark_openbot_delivery_attempt(db_path, cycle_id):
    with closing(connect(db_path)) as db, db:
        db.execute("UPDATE openbot_deliveries SET attempts=attempts+1, last_error=NULL WHERE cycle_id=?", (cycle_id,))


def mark_openbot_delivery_sent(db_path, cycle_id):
    with closing(connect(db_path)) as db, db:
        db.execute("UPDATE openbot_deliveries SET status='sent', delivered_at=?, last_error=NULL WHERE cycle_id=?",
                   (now(), cycle_id))


def mark_openbot_delivery_failed(db_path, cycle_id, error):
    with closing(connect(db_path)) as db, db:
        db.execute("UPDATE openbot_deliveries SET last_error=? WHERE cycle_id=?", (str(error), cycle_id))


def canonical(item):
    result = {key: item[key] for key in ('date', 'routine', 'origin', 'notes')}
    result['exercises'] = []
    for exercise in item['exercises']:
        saved = {key: exercise[key] for key in ('name', 'load_convention')}
        if 'equipment' in exercise:
            saved['equipment'] = exercise['equipment']
        saved['sets'] = [{key: value for key, value in work_set.items()
                          if key != 'set_type' or value != 'working'} for work_set in exercise['sets']]
        for field in PREPARATION_FIELDS:
            if field in exercise:
                saved[field] = exercise[field]
        if 'superset_group' in exercise:
            saved['superset_group'] = exercise['superset_group']
        result['exercises'].append(saved)
    if item.get('cardio'):
        result['cardio'] = item['cardio']
    return result


def fingerprint(item):
    return hashlib.sha256(json.dumps(canonical(item), ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def browser_text_length(value):
    """Match JavaScript String.length so accepted text fits the frontend contract."""
    return len(value.encode('utf-16-le', errors='surrogatepass')) // 2


def validate_exercise_text(exercise):
    validate_equipment(exercise)
    for field in ('name', 'load_convention'):
        value = exercise.get(field)
        if not isinstance(value, str) or not value.strip() or browser_text_length(value) > LIMITS['text']:
            raise ValueError(f'{field}: informe um texto de 1 a 80 caracteres.')
    muscle = exercise.get('muscle', 'Other')
    if not isinstance(muscle, str) or browser_text_length(muscle) > LIMITS['muscle']:
        raise ValueError('Grupo muscular deve ter até 40 caracteres.')


def validate_session(item):
    if not isinstance(item, dict) or item.get('origin') != 'real':
        raise ValueError('Somente treinos reais são aceitos.')
    if not isinstance(item.get('exercises'), list) or any(
        not isinstance(e, dict) or not isinstance(e.get('sets'), list)
        or any(not isinstance(s, dict) for s in e['sets']) for e in item['exercises']
    ):
        raise ValueError('Exercícios e séries precisam ser objetos válidos.')
    if not isinstance(item.get('notes'), str) or browser_text_length(item['notes']) > LIMITS['notes']:
        raise ValueError('Observações precisam ser texto.')
    _validate_session(item)
    if browser_text_length(item['routine']) > LIMITS['text'] or len(item['exercises']) > LIMITS['exercises']:
        raise ValueError('Use nome de até 80 caracteres e no máximo 30 exercícios.')
    if date.fromisoformat(item['date']).isoformat() != item['date'] or date.fromisoformat(item['date']) > date.today():
        raise ValueError('Data inválida ou futura.')
    if not isinstance(item.get('routineId', ''), str):
        raise ValueError('Identificador de ficha inválido.')
    if item.get('createdAt') is not None and not isinstance(item['createdAt'], str):
        raise ValueError('Data de criação inválida.')
    ids = set()
    for exercise in item['exercises']:
        if not isinstance(exercise, dict):
            raise ValueError('Exercício inválido.')
        key = exercise.get('exerciseId')
        if not isinstance(key, str) or not key.strip() or key in ids:
            raise ValueError('Identifique cada exercício uma única vez.')
        ids.add(key)
        validate_exercise_text(exercise)
        if len(exercise['sets']) > LIMITS['sets']:
            raise ValueError('Use no máximo 20 séries por exercício.')
        for work_set in exercise['sets']:
            for key in ('load_kg', 'reps', 'rir'):
                if key not in work_set:
                    raise ValueError(f'Campo obrigatório na série: {key}.')
                value = work_set[key]
                if value is not None and (type(value) not in (int, float) or not math.isfinite(value)):
                    raise ValueError('A série contém valor numérico inválido.')


def validate_routine(item):
    if (not isinstance(item, dict) or not isinstance(item.get('name'), str)
            or not item['name'].strip() or browser_text_length(item['name']) > LIMITS['text']):
        raise ValueError('Nome da ficha obrigatório.')
    if not isinstance(item.get('exercises'), list) or not 1 <= len(item['exercises']) <= LIMITS['exercises']:
        raise ValueError('A ficha precisa de exercícios.')
    if any(not isinstance(exercise, dict) for exercise in item['exercises']):
        raise ValueError('Exercício planejado inválido.')
    validate_groups(item['exercises'])
    seen = set()
    for exercise in item['exercises']:
        key = exercise.get('exerciseId')
        if not isinstance(key, str) or not key or key in seen:
            raise ValueError('Identificador de exercício repetido ou inválido.')
        seen.add(key)
        validate_exercise_text(exercise)
        sets, low, high = (exercise.get(k) for k in ('sets', 'minReps', 'maxReps'))
        if not all(type(v) is int for v in (sets, low, high)) or not 1 <= sets <= LIMITS['sets'] or not 1 <= low <= high <= LIMITS['plannedReps']:
            raise ValueError('Séries ou faixa de repetições inválidas.')
        if 'targetRirMin' in exercise or 'targetRirMax' in exercise:
            a, b = exercise.get('targetRirMin'), exercise.get('targetRirMax')
            if not all(type(v) in (int, float) and math.isfinite(v) for v in (a, b)) or not 0 <= a <= b <= LIMITS['rir']:
                raise ValueError('Alvo de RIR inválido.')
        if 'restSeconds' in exercise and (type(exercise['restSeconds']) is not int or exercise['restSeconds'] <= 0):
            raise ValueError('Descanso inválido.')
        if 'loadStepKg' in exercise and (type(exercise['loadStepKg']) not in (int, float)
                or not math.isfinite(exercise['loadStepKg']) or not 0 < exercise['loadStepKg'] <= LIMITS['loadStep']):
            raise ValueError('Incremento de carga inválido.')
        if 'nextTargets' in exercise:
            targets = exercise['nextTargets']
            if not isinstance(targets, list) or len(targets) != sets:
                raise ValueError('As metas devem corresponder às séries planejadas.')
            for target in targets:
                if (not isinstance(target, dict) or set(target) != {'load_kg', 'reps'}
                        or type(target['load_kg']) not in (float, int) or not math.isfinite(target['load_kg'])
                        or not 0 <= target['load_kg'] <= LIMITS['plannedLoad'] or type(target['reps']) is not int
                        or not low <= target['reps'] <= high):
                    raise ValueError('Meta de carga ou repetições inválida.')


def ensure_details(db):

    for row in db.execute('SELECT id FROM sessions WHERE origin=\'real\' AND id NOT IN (SELECT session_id FROM session_details)').fetchall():
        metadata = []
        for ex in db.execute('SELECT name, load_convention FROM exercises WHERE session_id=? ORDER BY position', (row['id'],)):
            key = uuid.uuid5(uuid.NAMESPACE_URL, ex['name'] + '|' + ex['load_convention']).hex
            metadata.append({'exerciseId': 'custom-' + key, 'muscle': 'Other'})
        db.execute('INSERT INTO session_details VALUES (?,?,?,?,?)',
                   (row['id'], f'sqlite-{row["id"]}', '', now(), json.dumps(metadata)))


def read_state(db, *, migrate_legacy=True):
    if migrate_legacy:
        ensure_details(db)
    routines = [json.loads(row[0]) for row in db.execute('SELECT payload FROM routines ORDER BY id')]
    routine_ids_by_name = {}
    for routine in routines:
        name = ' '.join(routine['name'].split()).casefold()
        routine_ids_by_name.setdefault(name, []).append(routine['id'])
    sessions = []
    rows = db.execute('''SELECT s.*, d.external_id, d.routine_id, d.created_at, d.exercise_metadata
                         FROM sessions s JOIN session_details d ON d.session_id=s.id
                         WHERE s.origin='real' ORDER BY s.performed_on DESC,s.id DESC''').fetchall()
    for row in rows:
        metadata = json.loads(row['exercise_metadata'])
        exercises = []
        for index, ex in enumerate(db.execute('SELECT * FROM exercises WHERE session_id=? ORDER BY position', (row['id'],)).fetchall()):
            sets = [{key: value for key, value in dict(s).items() if key != 'set_type' or value != 'working'}
                    for s in db.execute('SELECT load_kg,reps,rir,set_type FROM work_sets WHERE exercise_id=? ORDER BY position', (ex['id'],))]
            exercises.append({'name': english_exercise_name(ex['name']), 'load_convention': ex['load_convention'], 'sets': sets, **metadata[index]})
            if ex['equipment'] is not None:
                exercises[-1]['equipment'] = ex['equipment']
            exercises[-1].update(read_preparation(ex))
            if ex['superset_group'] is not None:
                exercises[-1]['superset_group'] = ex['superset_group']
            exercises[-1]['muscle'] = exercise_muscle(ex['name'], metadata[index].get('muscle', 'Other'))
        routine_id = row['routine_id']
        if not routine_id:
            candidates = routine_ids_by_name.get(' '.join(row['routine'].split()).casefold(), [])
            if len(candidates) == 1:
                routine_id = candidates[0]
        sessions.append({'id': row['external_id'], 'routineId': routine_id, 'createdAt': row['created_at'],
                         'date': row['performed_on'], 'routine': row['routine'], 'origin': 'real',
                         'notes': row['notes'], 'exercises': exercises})
        cardio = read_cardio(db, row['id'])
        if cardio:
            sessions[-1]['cardio'] = cardio
    ordered_sessions = sorted(sessions, key=lambda s: (s['date'], s.get('createdAt', ''), str(s.get('id', ''))), reverse=True)
    for routine in routines:
        for exercise in routine['exercises']:
            exercise['name'] = english_exercise_name(exercise['name'])
            exercise['muscle'] = exercise_muscle(exercise['name'], exercise.get('muscle', 'Other'))
            exercise.pop('loadReference', None)
            reference = load_reference(routine, exercise, ordered_sessions)
            if reference is not None:
                exercise['loadReference'] = reference
    schedule = db.execute('SELECT payload FROM training_schedule WHERE id=1').fetchone()
    return {'routines': routines, 'sessions': sessions, 'schedule': json.loads(schedule[0]) if schedule else []}


def load_state(db_path):
    with closing(connect(db_path)) as db, db:
        return read_state(db)


def archive(db, kind, key, item):
    db.execute('INSERT OR IGNORE INTO tracker_archive(kind,source_key,payload,archived_at) VALUES (?,?,?,?)',
               (kind, key, json.dumps(item, ensure_ascii=False, sort_keys=True), now()))


def write_session(db, item, update=False):
    validate_session(item)
    request_id = item.get('id') or str(uuid.uuid4())
    if not isinstance(request_id, str) or not request_id.strip() or browser_text_length(request_id) > LIMITS['sessionId']:
        raise ValueError('Identificador de treino inválido.')
    existing = db.execute('SELECT s.id,s.import_key FROM sessions s JOIN session_details d ON d.session_id=s.id WHERE d.external_id=?', (request_id,)).fetchone()
    digest = fingerprint(item)
    if existing and not update:
        if existing['import_key'] == digest:
            return
        raise ValueError('Este identificador já foi usado com outro conteúdo.')
    if update and existing is None:
        raise ValueError('Treino não encontrado para edição.')
    same = db.execute("SELECT id FROM sessions WHERE performed_on=? AND routine=? AND origin='real'", (item['date'], item['routine'])).fetchall()
    if any(not existing or r['id'] != existing['id'] for r in same):
        raise ValueError('Esta ficha já foi registrada nessa data. Abra o treino existente para corrigir.')
    if existing:
        previous = next(s for s in read_state(db)['sessions'] if s['id'] == request_id)
        archive(db, 'session_revision', request_id, previous)
        session_id = existing['id']
        db.execute('DELETE FROM work_sets WHERE exercise_id IN (SELECT id FROM exercises WHERE session_id=?)', (session_id,))
        db.execute('DELETE FROM exercises WHERE session_id=?', (session_id,))
        db.execute('UPDATE sessions SET import_key=?,performed_on=?,routine=?,notes=? WHERE id=?', (digest,item['date'],item['routine'],item['notes'],session_id))
    else:
        cursor = db.execute("INSERT INTO sessions(import_key,performed_on,routine,origin,notes) VALUES (?,?,?,'real',?)", (digest,item['date'],item['routine'],item['notes']))
        session_id = cursor.lastrowid
    metadata = []
    for position, exercise in enumerate(item['exercises']):
        cursor = db.execute('INSERT INTO exercises(session_id,position,name,load_convention,superset_group,warmup_done,preparation_done,equipment) VALUES (?,?,?,?,?,?,?,?)', (session_id,position,exercise['name'],exercise['load_convention'],exercise.get('superset_group'),exercise.get('warmup_done'),exercise.get('preparation_done'),exercise.get('equipment')))
        for index, work_set in enumerate(exercise['sets']):
            db.execute('INSERT INTO work_sets(exercise_id,position,load_kg,reps,rir,set_type) VALUES (?,?,?,?,?,?)', (cursor.lastrowid,index,work_set['load_kg'],work_set['reps'],work_set['rir'],work_set.get('set_type','working')))
        metadata.append({'exerciseId': exercise['exerciseId'], 'muscle': exercise.get('muscle', 'Other')})
    write_cardio(db, session_id, item.get('cardio', []))
    db.execute('''INSERT INTO session_details VALUES (?,?,?,?,?) ON CONFLICT(session_id) DO UPDATE SET
                  routine_id=excluded.routine_id, exercise_metadata=excluded.exercise_metadata''',
               (session_id,request_id,item.get('routineId',''),item.get('createdAt') or now(),json.dumps(metadata)))


def execute_command(db_path, command):
    if not isinstance(command, dict):
        raise ValueError('Comando inválido.')
    with closing(connect(db_path)) as db, db:
        ensure_details(db)
        action = command.get('action')
        if action in ('addSession', 'updateSession'):
            write_session(db, command.get('session'), update=action == 'updateSession')
            item = command['session']

            row = db.execute('''SELECT d.external_id,s.import_key FROM sessions s
                JOIN session_details d ON d.session_id=s.id WHERE s.performed_on=? AND s.routine=? AND s.origin='real' ''',
                             (item['date'], item['routine'])).fetchone()
            enqueue(db, read_state(db), row['external_id'], row['import_key'], load_profile(db_path))
            if action == 'addSession':
                from .jhony_review import closed_cycle_id
                cycle_id = closed_cycle_id(read_state(db))
                if cycle_id is not None:
                    db.execute("INSERT OR IGNORE INTO openbot_deliveries "
                               "(cycle_id, status, created_at) VALUES (?, 'pending', ?)",
                               (str(cycle_id), now()))
        elif action in ('addRoutine', 'updateRoutine'):
            item = command.get('routine')
            validate_routine(item)
            key = item.get('id') or str(uuid.uuid4())
            if not isinstance(key, str) or not key.strip():
                raise ValueError('Identificador de ficha inválido.')
            old = db.execute('SELECT payload FROM routines WHERE id=?', (key,)).fetchone()
            if action == 'updateRoutine' and old is None:
                raise ValueError('Ficha não encontrada.')
            if old:
                archive(db, 'routine_revision', key, json.loads(old[0]))
            item = {**item, 'id': key, 'exercises': [
                {field: value for field, value in exercise.items() if field != 'loadReference'}
                for exercise in item['exercises']]}
            db.execute('INSERT INTO routines VALUES (?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload', (key,json.dumps(item,ensure_ascii=False)))
        elif action == 'deleteRoutine':
            key = command.get('id')
            row = db.execute('SELECT payload FROM routines WHERE id=?', (key,)).fetchone()
            if row:
                archive(db, 'routine_removed', key, json.loads(row[0]))
                db.execute('DELETE FROM routines WHERE id=?', (key,))
                current = db.execute('SELECT payload FROM training_schedule WHERE id=1').fetchone()
                schedule = json.loads(current[0]) if current else []
                trimmed = [entry for entry in schedule if entry['routine_id'] != key]
                if trimmed != schedule:
                    archive(db, 'schedule_revision', key, schedule)
                    db.execute('UPDATE training_schedule SET payload=? WHERE id=1', (json.dumps(trimmed),))
        else:
            raise ValueError('Operação não autorizada.')
        return read_state(db)
