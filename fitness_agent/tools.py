"""Ferramentas somente de leitura disponíveis ao modelo."""
import re
import unicodedata
from contextlib import closing
from datetime import date, timedelta
from .storage import connect, validate_origin
from .exercise_muscles import exercise_muscle
from .recording_analysis import working_sets
from .recording import read_cardio, read_preparation



MONTHS = {name: i for i, name in enumerate(
    ('janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro').split(), 1)}
DATE_TEXT = r'(?:\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}(?:/\d{4})?|\d{1,2} de (?:' + '|'.join(MONTHS) + r')(?: de \d{4})?)'


def resolve_period(question, today=None):
    """Resolve datas explícitas sem usar o relógio; semanas vão de segunda a domingo.

    Datas sem ano precisam de esclarecimento. Retorna None se não há período
    reconhecido, preservando perguntas gerais do agente.
    """
    text = ''.join(c for c in unicodedata.normalize('NFD', question.lower())
                   if unicodedata.category(c) != 'Mn')

    def parse(value):
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
            return date.fromisoformat(value)
        if '/' in value:
            parts = value.split('/')
            if len(parts) != 3:
                raise ValueError('Informe o ano do período solicitado.')
            day, month, year = map(int, parts)
        else:
            parts = value.split(' de ')
            if len(parts) != 3:
                raise ValueError('Informe o ano do período solicitado.')
            day, month, year = int(parts[0]), MONTHS[parts[1]], int(parts[2])
        return date(year, month, day)


    match = re.search(r'(?<!\w)(' + DATE_TEXT + r')\s+(?:a|ate|e)\s+(' + DATE_TEXT + r')(?!\w)', text)
    if match:
        start, end = map(parse, match.groups())
    else:

        match = re.search(r'\b(?:de|entre) (\d{1,2}) (?:a|ate|e) (\d{1,2}) de (' + '|'.join(MONTHS) + r') de (\d{4})\b', text)
        if match:
            first, last, month, year = match.groups()
            start, end = date(int(year), MONTHS[month], int(first)), date(int(year), MONTHS[month], int(last))
        else:
            match = re.search(r'\bsemana (?:de|do dia) (' + DATE_TEXT + r')(?!\w)', text)
            if match:
                anchor = parse(match.group(1))
                start = anchor - timedelta(days=anchor.weekday())
            elif re.search(r'\b(?:semana passada|ultima semana|esta semana|essa semana|semana atual)\b', text):
                reference = today if today is not None else date.today()
                start = reference - timedelta(days=reference.weekday())
                if re.search(r'\b(?:semana passada|ultima semana)\b', text):
                    start -= timedelta(days=7)
            elif re.search(
                    r'\bsemana\s+(?:de|do dia\s+)?(?:\d{1,2}/\d{1,2}\b|\d{1,2} de (?:' + '|'.join(MONTHS) + r')\b)', text):
                raise ValueError('Período não reconhecido. Informe a semana com ano ou um intervalo completo.')
            else:
                return None
            end = start + timedelta(days=6)
    if end < start or (end - start).days > 366:
        raise ValueError('Intervalo inválido ou maior que 366 dias.')
    return start.isoformat(), end.isoformat()


def _parse_date(value):
    if not isinstance(value, str):
        raise ValueError('Data obrigatória no formato YYYY-MM-DD.')
    return date.fromisoformat(value)


def list_sessions(db_path, start_date, end_date, origin='real'):
    start, end = _parse_date(start_date), _parse_date(end_date)
    if end < start or (end-start).days > 366:
        raise ValueError('Intervalo inválido ou maior que 366 dias.')
    validate_origin(db_path, origin)
    with closing(connect(db_path)) as db, db:
        rows = db.execute('''SELECT id, performed_on, routine, notes FROM sessions
                             WHERE performed_on BETWEEN ? AND ? AND origin=?
                             ORDER BY performed_on, id''',
                          (str(start), str(end), origin)).fetchall()
        sessions = []
        for row in rows:
            session = dict(row)
            exercises = db.execute('''SELECT id, name, load_convention, superset_group, warmup_done, preparation_done, equipment FROM exercises
                                      WHERE session_id=? ORDER BY position''', (row['id'],)).fetchall()
            session['exercises'] = []
            for exercise in exercises:
                sets = db.execute('''SELECT load_kg, reps, rir, set_type FROM work_sets
                                     WHERE exercise_id=? ORDER BY position''', (exercise['id'],)).fetchall()
                equipment = {'equipment': exercise['equipment']} if exercise['equipment'] is not None else {}
                session['exercises'].append({'name': exercise['name'], 'load_convention': exercise['load_convention'],
                                             'muscle': exercise_muscle(exercise['name']), **equipment, **read_preparation(exercise),
                                             'sets': [{k: v for k, v in dict(s).items() if k != 'set_type' or v != 'working'} for s in sets],
                                             **({'superset_group': exercise['superset_group']} if exercise['superset_group'] else {})})
            cardio = read_cardio(db, row['id'])
            if cardio:
                session['cardio'] = cardio
            del session['id']
            sessions.append(session)
    return {'origin': origin, 'start_date': str(start), 'end_date': str(end), 'sessions': sessions}


def weekly_summary(db_path, week_start, origin='real'):
    monday = _parse_date(week_start)
    if monday.weekday() != 0:
        raise ValueError('week_start deve ser uma segunda-feira.')
    return period_summary(db_path, str(monday), str(monday + timedelta(days=6)), origin)


def period_summary(db_path, start_date, end_date, origin='real'):
    results = list_sessions(db_path, start_date, end_date, origin=origin)
    exercise_stats = {}
    muscle_stats = {}
    total_sets = 0
    for session in results['sessions']:
        for exercise in session['exercises']:
            label = exercise['name']
            muscle = exercise['muscle']
            stats = exercise_stats.setdefault(label, {'muscle': muscle, 'sets': 0, 'reps': 0, 'recorded_rir': 0, 'missing_rir': 0})
            group = muscle_stats.setdefault(muscle, {'sets': 0, 'reps': 0, 'recorded_rir': 0, 'missing_rir': 0})
            for working_set in working_sets(exercise):
                total_sets += 1
                stats['sets'] += 1
                stats['reps'] += working_set['reps']
                group['sets'] += 1
                group['reps'] += working_set['reps']
                if working_set['rir'] is None:
                    stats['missing_rir'] += 1
                    group['missing_rir'] += 1
                else:
                    stats['recorded_rir'] += 1
                    group['recorded_rir'] += 1
    return {'origin': origin, 'week_start': start_date, 'week_end': end_date,
            'session_count': len(results['sessions']), 'working_sets': total_sets,
            'by_exercise': exercise_stats, 'by_muscle': muscle_stats, 'has_data': bool(results['sessions'])}


TOOL_SCHEMAS = [
    {'type': 'function', 'function': {
        'name': 'intervention_followups',
        'description': 'Acompanha metas aprovadas ativas de carga e repetições, execuções e RIR. Não atribui eficácia nem altera a ficha.',
        'parameters': {'type': 'object', 'required': ['start_date', 'end_date'],
                       'properties': {'start_date': {'type': 'string', 'description': 'YYYY-MM-DD'},
                                      'end_date': {'type': 'string', 'description': 'YYYY-MM-DD'}}}}},
    {'type': 'function', 'function': {
        'name': 'exercise_progress',
        'description': 'Compara evolução registrada de um exercício específico por datas. Separa convenções de carga e sinaliza diferenças de séries, ordem, cargas e RIR desconhecido. Não diagnostica platô.',
        'parameters': {'type': 'object', 'required': ['exercise_name', 'start_date', 'end_date'],
                       'properties': {'exercise_name': {'type': 'string'},
                                      'start_date': {'type': 'string', 'description': 'YYYY-MM-DD'},
                                      'end_date': {'type': 'string', 'description': 'YYYY-MM-DD'}}}}},
    {'type': 'function', 'function': {
        'name': 'list_sessions',
        'description': 'Consulta treinos registrados num intervalo, com grupo muscular principal em muscle. Não escreve dados. Retorna RIR ausente como null.',
        'parameters': {'type': 'object', 'required': ['start_date', 'end_date'],
                       'properties': {'start_date': {'type': 'string', 'description': 'YYYY-MM-DD'},
                                      'end_date': {'type': 'string', 'description': 'YYYY-MM-DD'}}}}},
    {'type': 'function', 'function': {
        'name': 'weekly_summary',
        'description': 'Calcula sessões, séries, repetições e RIR informado/ausente da semana, por exercício e grupo muscular principal (by_muscle). Não conta músculos secundários.',
        'parameters': {'type': 'object', 'required': ['week_start'],
                       'properties': {'week_start': {'type': 'string', 'description': 'Segunda-feira YYYY-MM-DD'}}}}},
]


def call_tool(name, args, db_path, origin='real', *, profile=None):
    if not isinstance(args, dict):
        raise ValueError('Argumentos da ferramenta inválidos.')
    if name == 'intervention_followups':
        from .followups import intervention_report
        return intervention_report(db_path, args['start_date'], args['end_date'], origin, profile=profile)
    if name == 'exercise_progress':
        from .progression import exercise_progress
        return exercise_progress(db_path, args['exercise_name'], args['start_date'], args['end_date'], origin)
    if name == 'list_sessions':
        return list_sessions(db_path, args['start_date'], args['end_date'], origin=origin)
    if name == 'weekly_summary':
        return weekly_summary(db_path, args['week_start'], origin=origin)
    raise ValueError('Ferramenta não autorizada: ' + name)
