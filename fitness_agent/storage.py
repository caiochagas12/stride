"""Persistência e validação de registros; nunca importa dados silenciosamente."""
import hashlib
import os
import json
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path
from .equipment import validate_equipment
from .recording import migrate_recording, validate_cardio, validate_groups, validate_set_type, write_cardio, validate_exercise_preparation

PERSONAL_DB = Path(os.environ.get('FITNESS_DB_PATH', Path(__file__).resolve().parents[1] / 'fitness.db')).resolve()


def validate_origin(db_path, origin):
    """O banco pessoal aceita somente registros reais; demos ficam separados."""
    if origin not in ('real', 'simulated'):
        raise ValueError('Origem inválida.')
    if Path(db_path).resolve() == PERSONAL_DB.resolve() and origin != 'real':
        raise ValueError('O banco pessoal fitness.db aceita somente dados reais. Use um banco separado para demonstrações.')


SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS sessions (
 id INTEGER PRIMARY KEY,
 import_key TEXT NOT NULL UNIQUE,
 performed_on TEXT NOT NULL,
 routine TEXT NOT NULL,
 origin TEXT NOT NULL CHECK (origin IN ('real', 'simulated')),
 notes TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS exercises (
 id INTEGER PRIMARY KEY,
 session_id INTEGER NOT NULL REFERENCES sessions(id),
 position INTEGER NOT NULL,
 name TEXT NOT NULL,
 load_convention TEXT NOT NULL DEFAULT 'Não informada'
);
CREATE TABLE IF NOT EXISTS work_sets (
 id INTEGER PRIMARY KEY,
 exercise_id INTEGER NOT NULL REFERENCES exercises(id),
 position INTEGER NOT NULL,
 load_kg REAL NOT NULL CHECK (load_kg >= 0),
 reps INTEGER NOT NULL CHECK (reps > 0),
 rir REAL CHECK (rir IS NULL OR (rir >= 0 AND rir <= 15))
);
"""


def connect(db_path):
    db = sqlite3.connect(str(db_path))
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    return db


def initialize(db_path):
    with closing(connect(db_path)) as db, db:
        db.executescript(SCHEMA)
        db.execute('BEGIN IMMEDIATE')
        migrate_recording(db)
        if 'equipment' not in {row[1] for row in db.execute('PRAGMA table_info(exercises)')}:
            db.execute("ALTER TABLE exercises ADD COLUMN equipment TEXT CHECK(equipment IN ('cable','dumbbell','machine','barbell','bodyweight','unknown'))")


def _validate_session(item):
    if not isinstance(item, dict):
        raise ValueError('Sessão deve ser um objeto JSON.')
    performed_on = item.get('date')
    if not isinstance(performed_on, str):
        raise ValueError('Data da sessão obrigatória: YYYY-MM-DD.')
    date.fromisoformat(performed_on)
    routine = item.get('routine')
    if not isinstance(routine, str) or not routine.strip():
        raise ValueError('Rotina deve ser texto não vazio.')
    origin = item.get('origin')
    if origin not in ('real', 'simulated'):
        raise ValueError("Todo registro precisa origin='real' ou 'simulated'.")
    if not isinstance(item.get('exercises'), list) or not item['exercises']:
        raise ValueError('Sessão precisa conter exercícios.')
    if any(not isinstance(exercise, dict) for exercise in item['exercises']):
        raise ValueError('Exercício precisa ser um objeto.')
    validate_groups(item['exercises'])
    validate_cardio(item.get('cardio', []))
    for exercise in item['exercises']:
        validate_exercise_preparation(exercise)
        validate_equipment(exercise)
        if not isinstance(exercise.get('name'), str) or not exercise['name'].strip():
            raise ValueError('Exercício precisa de nome.')
        if not isinstance(exercise.get('sets'), list) or not exercise['sets']:
            raise ValueError('Exercício precisa de séries.')
        for working_set in exercise['sets']:
            if not isinstance(working_set, dict):
                raise ValueError('Série precisa ser um objeto.')
            validate_set_type(working_set.get('set_type', 'working'))
            reps, load, rir = working_set.get('reps'), working_set.get('load_kg'), working_set.get('rir')
            if type(reps) is not int or reps <= 0:
                raise ValueError('Repetições precisam ser inteiros positivos.')
            if type(load) not in (int, float) or not 0 <= load < 10000:
                raise ValueError('Carga precisa ser numérica e não negativa.')
            if rir is not None and (type(rir) not in (int, float) or not 0 <= rir <= 15):
                raise ValueError('RIR deve ser 0 a 15 ou null (não registrado).')


def import_json(db_path, filename):
    payload = json.loads(Path(filename).read_text(encoding='utf-8'))
    return import_payload(db_path, payload)


def import_payload(db_path, payload, reject_existing=False):
    """Importa dados validados; a tela pode bloquear uma ficha já salva no dia."""
    if not isinstance(payload, dict) or not isinstance(payload.get('sessions'), list):
        raise ValueError('JSON precisa conter uma lista sessions.')
    sessions = payload['sessions']

    for session in sessions:
        _validate_session(session)
        validate_origin(db_path, session['origin'])
    inserted = 0
    with closing(connect(db_path)) as db, db:
        for session in sessions:
            if reject_existing and db.execute(
                'SELECT 1 FROM sessions WHERE performed_on=? AND routine=? AND origin=?',
                (session['date'], session['routine'], session['origin'])
            ).fetchone():
                raise ValueError('Este treino já está registrado nessa data. Nada foi duplicado. Correções precisam ser feitas no registro existente.')
            fingerprint = hashlib.sha256(json.dumps(session, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
            cursor = db.execute('INSERT OR IGNORE INTO sessions(import_key, performed_on, routine, origin, notes) VALUES (?, ?, ?, ?, ?)',
                                (fingerprint, session['date'], session['routine'].strip(), session['origin'], str(session.get('notes', ''))))
            if not cursor.rowcount:
                continue
            inserted += 1
            sid = cursor.lastrowid
            for pos, exercise in enumerate(session['exercises'], start=1):
                e = db.execute('INSERT INTO exercises(session_id, position, name, load_convention, superset_group, warmup_done, preparation_done, equipment) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                               (sid, pos, exercise['name'].strip(), str(exercise.get('load_convention', 'Não informada')), exercise.get('superset_group'), exercise.get('warmup_done'), exercise.get('preparation_done'), exercise.get('equipment')))
                for set_pos, work_set in enumerate(exercise['sets'], start=1):
                    db.execute('INSERT INTO work_sets(exercise_id, position, load_kg, reps, rir, set_type) VALUES (?, ?, ?, ?, ?, ?)',
                               (e.lastrowid, set_pos, float(work_set['load_kg']), work_set['reps'], work_set.get('rir'), work_set.get('set_type', 'working')))
            write_cardio(db, sid, session.get('cardio', []))
    return {'imported_sessions': inserted, 'duplicates_skipped': len(sessions)-inserted}
