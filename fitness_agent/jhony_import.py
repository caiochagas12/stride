"""Recebe a resposta manual do JHONY e confere seus dados antes de apresentá-la."""
import json
import re
from contextlib import closing

from .analysis import review_payload, timestamp
from .coach_review import DOMAINS, context, validate_review
from .jhony_review import review_period
from .planning import digest, store_proposal
from .profile import load_profile
from .recording_analysis import working_sets
from .storage import connect
from .tracker_storage import read_state
from .weekly import records_signature


FORMAT = 'JHONY_WEEKLY_REVIEW_V1'
_FENCED_JSON = re.compile(r'```(?:json)?\s*(\{.*?\})\s*```', re.DOTALL | re.IGNORECASE)


def weekly_facts(start, end, sessions):
    return {
        'start': start.isoformat(),
        'end': end.isoformat(),
        'sessions': len(sessions),
        'training_days': len({session['date'] for session in sessions}),
        'working_sets': sum(len(working_sets(exercise)) for session in sessions for exercise in session['exercises']),
    }


def response_contract(payload, facts):
    """Contrato pequeno que acompanha os dados copiados para a conversa manual."""
    snapshot = context(payload)
    return {
        'format': FORMAT,
        'instruction': (
            'Responda primeiro com os totais calculados e até três decisões, citando só os registros relevantes. '
            'Se workout_status estiver presente, trate missed como não realizado para o fechamento do ciclo. '
            'Use comparable_exercise_history para comparar o ciclo com a base mais antiga e até três exposições anteriores recentes. '
            'As comparações descrevem o desempenho registrado e não confirmam condições idênticas. '
            'Em seguida inclua exatamente um bloco ```json com este formato. '
            'O texto não altera a ficha. O JSON é conferido contra o SQLite. '
            'Uma proposta só será criada para aprovação, nunca aplicada automaticamente.'
        ),
        'week': facts,
        'review_shape': {
            'decision': 'maintain | propose | insufficient_data',
            'assessment': {domain: 'maintain | propose | insufficient_data' for domain in DOMAINS},
            'hypothesis': 'texto curto',
            'uncertainties': ['lacuna concreta'],
            'evidence_ids': ['somente IDs permitidos abaixo'],
            'reference_ids': ['somente IDs permitidos abaixo'],
            'changes': [],
            'schedule': None,
        },
        'allowed_evidence_ids': list(snapshot['facts']),
        'allowed_reference_ids': list(snapshot['references']),
        'plan': snapshot['plan'],
        'numeric_change_support': snapshot['numeric_change_support'],
        'eligible_alternatives': snapshot['eligible_alternatives'],
    }


def parse_response(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError('Cole a resposta do JHONY antes de conferir.')
    matches = list(_FENCED_JSON.finditer(text))
    if len(matches) > 1:
        raise ValueError('A resposta tem mais de um bloco JSON. Deixe apenas o resultado final do JHONY.')
    if matches:
        raw = matches[0].group(1)
        summary = (text[:matches[0].start()] + text[matches[0].end():]).strip()
    else:
        raw, summary = _embedded_json(text)
    try:
        envelope = json.loads(raw)
    except json.JSONDecodeError as error:
        raise ValueError(f'JSON do JHONY inválido: {error.msg}.') from error
    if not isinstance(envelope, dict) or set(envelope) != {'format', 'week', 'review'}:
        raise ValueError('JSON do JHONY inválido: use somente format, week e review.')
    if envelope['format'] != FORMAT:
        raise ValueError(f'Formato esperado: {FORMAT}.')
    return summary, envelope


def _embedded_json(text):
    """Aceita o objeto do JHONY mesmo quando ele esquece as três crases."""
    decoder = json.JSONDecoder()
    candidates = []
    for index, character in enumerate(text):
        if character != '{':
            continue
        try:
            value, length = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and set(value) == {'format', 'week', 'review'}:
            candidates.append((index, index + length, json.dumps(value, ensure_ascii=False)))
    if len(candidates) != 1:
        raise ValueError('O JHONY não devolveu um único JSON de revisão reconhecível.')
    start, end, raw = candidates[0]
    return raw, (text[:start] + text[end:]).strip()


def _check_week(provided, actual):
    if not isinstance(provided, dict) or set(provided) != set(actual):
        raise ValueError('Este dado não bate com o histórico: resumo semanal incompleto.')
    differences = [key for key, value in actual.items() if provided.get(key) != value]
    if differences:
        labels = {'sessions': 'sessões', 'training_days': 'dias de treino', 'working_sets': 'séries de trabalho',
                  'start': 'início da semana', 'end': 'fim da semana'}
        raise ValueError('Este dado não bate com o histórico: ' + ', '.join(labels[key] for key in differences) + '.')


def _payload_for_week(db, state, sessions, start, end, profile):
    latest = max(sessions, key=lambda session: (session['date'], session['id']))
    payload = review_payload(db, state, latest['id'], 'jhony-import', profile, 'jhony_import', followup_end=end.isoformat())
    payload['review_week'] = start.isoformat()
    payload['weekly_period'] = {'start': start.isoformat(), 'end': end.isoformat()}
    payload['weekly_records_signature'] = records_signature(state)
    payload['weekly_summary'] = weekly_facts(start, end, sessions)
    return payload


def import_response(db_path, text):
    summary, envelope = parse_response(text)
    profile = load_profile(db_path)
    with closing(connect(db_path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        state = read_state(db)
        start, end, sessions = review_period(state)
        facts = weekly_facts(start, end, sessions)
        _check_week(envelope['week'], facts)
        payload = _payload_for_week(db, state, sessions, start, end, profile)
        revision = 'jhony-import:' + digest([envelope, records_signature(state), profile.get('version')])
        latest = max(sessions, key=lambda session: (session['date'], session['id']))
        existing = db.execute('SELECT id,payload FROM workout_analyses WHERE session_key=? AND revision=?',
                              (latest['id'], revision)).fetchone()
        if existing:
            body = json.loads(existing['payload'])
            return _result(body, existing['id'], db)
        proposal = validate_review(envelope['review'], payload)
        payload['coach_review'] = {'status': 'completed', 'review_scope': 'jhony_import', **envelope['review']}
        payload['jhony_import'] = {'summary': summary, 'week': facts}
        inserted = db.execute(
            "INSERT INTO workout_analyses(session_key,revision,status,created_at,payload,answer) VALUES (?,?,?,?,?,?)",
            (latest['id'], revision, 'completed', timestamp(), json.dumps(payload, ensure_ascii=False), summary),
        )
        proposal_ids = []
        if proposal is not None:
            store_proposal(db, inserted.lastrowid, proposal)
            proposal_ids = [row['id'] for row in db.execute(
                'SELECT id FROM training_proposals WHERE analysis_id=? ORDER BY id', (inserted.lastrowid,)).fetchall()]
        payload['jhony_import']['proposal_ids'] = proposal_ids
        db.execute('UPDATE workout_analyses SET payload=? WHERE id=?',
                   (json.dumps(payload, ensure_ascii=False), inserted.lastrowid))
        return _result(payload, inserted.lastrowid, db)


def _result(payload, analysis_id, db):
    proposal_ids = payload.get('jhony_import', {}).get('proposal_ids', [])
    if proposal_ids:
        pending = db.execute(
            'SELECT COUNT(*) FROM training_proposals WHERE analysis_id=? AND status=\'pending\'', (analysis_id,)
        ).fetchone()[0]
        if pending:
            status = 'proposal_pending'
            message = 'Conferido. Proposta pendente para aprovar ou rejeitar.'
        else:
            status = 'proposal_decided'
            message = 'A proposta desta resposta já foi decidida.'
    else:
        status = 'verified_no_changes'
        message = 'Conferido, sem mudanças.'
    return {'status': status, 'message': message, 'analysis_id': analysis_id,
            'summary': payload.get('jhony_import', {}).get('summary', ''),
            'week': payload.get('jhony_import', {}).get('week')}


def latest_import(db_path):
    with closing(connect(db_path)) as db:
        rows = db.execute('SELECT id,payload FROM workout_analyses ORDER BY id DESC LIMIT 100').fetchall()
        for row in rows:
            payload = json.loads(row['payload'])
            if 'jhony_import' in payload:
                return _result(payload, row['id'], db)
    return None
