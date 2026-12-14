"""Evolução nutricional calculada localmente; ausência nunca significa zero."""
import json
import hashlib
import math
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import mean

from .measurements import read_measurements
from .profile import load_profile
from .storage import connect, validate_origin

LOCAL = timezone(timedelta(hours=-3), 'America/Recife')
PROTOCOL = 'Ao acordar, antes de comer; idealmente após ir ao banheiro.'


def local_today(now=None):
    return (now or datetime.now(timezone.utc)).astimezone(LOCAL).date()


def day_value(value, today=None):
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValueError('Informe uma data local YYYY-MM-DD.') from None
    if parsed.isoformat() != value or parsed > (today or local_today()):
        raise ValueError('Data inválida ou futura.')
    return parsed


def number(value, name, low, high, optional=False):
    if value is None and optional:
        return None
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f'{name}: informe um número entre {low} e {high}.')
    return value


def initialize_nutrition(db_path):
    """Só adiciona tabelas; backup SQLite consistente antes da primeira extensão."""
    with closing(connect(db_path)) as db:
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE name='nutrition_journal'").fetchone()
        has_data = db.execute("SELECT 1 FROM sqlite_master WHERE name='body_measurements'").fetchone()
        if exists:
            return
        if has_data:
            backup = Path(str(db_path) + '.before-nutrition.sqlite')
            if backup.exists():
                backup = Path(str(db_path) + '.before-nutrition-' + datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f') + '.sqlite')
            with closing(connect(backup)) as target:
                db.backup(target)
        with db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS nutrition_profile (
                    version INTEGER PRIMARY KEY, created_at TEXT NOT NULL, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS nutrition_journal (
                    id INTEGER PRIMARY KEY, origin TEXT NOT NULL CHECK(origin IN ('real','simulated')),
                    kind TEXT NOT NULL CHECK(kind IN ('weight','waist','food')),
                    day TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS nutrition_journal_day ON nutrition_journal(origin,kind,day,id);
            ''')


def exists_table(db, name):
    return db.execute('SELECT 1 FROM sqlite_master WHERE type=\'table\' AND name=?', (name,)).fetchone() is not None


def nutrition_profile(db_path, origin='real'):
    if origin != 'real':
        return {}
    with closing(connect(db_path)) as db:
        row = db.execute('SELECT payload FROM nutrition_profile ORDER BY version DESC LIMIT 1').fetchone() if exists_table(db, 'nutrition_profile') else None
    if row:
        return json.loads(row[0])
    old = load_profile(db_path)['profile']
    return {'age': old.get('age'), 'height_cm': old.get('height_cm'), 'equation_sex': None,
            'goal': old.get('goal'), 'reference_weight_kg': None, 'reference_waist_cm': None,
            'reference_date': None, 'protocol': PROTOCOL}


def save_nutrition_profile(db_path, data):
    allowed = {'age', 'height_cm', 'equation_sex', 'goal', 'reference_weight_kg',
               'reference_waist_cm', 'reference_date', 'protocol'}
    if not isinstance(data, dict) or set(data) - allowed:
        raise ValueError('Campos do perfil nutricional inválidos.')
    value = nutrition_profile(db_path) | data
    for key, low, high in [('age', 18, 120), ('height_cm', 100, 250),
                           ('reference_weight_kg', 20, 400), ('reference_waist_cm', 30, 250)]:
        number(value.get(key), key, low, high, optional=True)
    if value.get('age') is not None and type(value['age']) is not int:
        raise ValueError('Idade deve ser um inteiro.')
    if value.get('equation_sex') not in (None, 'male', 'female'):
        raise ValueError('Sexo para a equação deve ser male, female ou não informado.')
    if value.get('reference_date') is not None:
        day_value(value['reference_date'])
    for key in ('goal', 'protocol'):
        if value.get(key) is not None and (not isinstance(value[key], str) or len(value[key]) > 3000):
            raise ValueError(f'Texto inválido: {key}.')
    with closing(connect(db_path)) as db, db:
        db.execute('INSERT INTO nutrition_profile(created_at,payload) VALUES (?,?)',
                   (datetime.now(timezone.utc).isoformat(), json.dumps(value, ensure_ascii=False, allow_nan=False)))
    return value


def entries(db_path, origin):
    validate_origin(db_path, origin)
    with closing(connect(db_path)) as db:
        db.execute('BEGIN')
        values = {}
        if origin == 'real':
            for kind, rows in read_measurements(db).items():
                for row in rows:
                    values[(kind, row['date'])] = {'kind': kind, 'date': row['date'], 'value': row['value'],
                        'location': None, 'source': 'legacy', 'origin': origin, 'protocol': None}
        if exists_table(db, 'nutrition_journal'):
            for row in db.execute('SELECT kind,day,payload FROM nutrition_journal WHERE origin=? ORDER BY id', (origin,)):
                item = json.loads(row['payload'])
                key = (row['kind'], row['day'])

                if row['kind'] != 'food' and key in values and values[key]['value'] != item['value']:
                    continue
                values[key] = item
    return sorted(values.values(), key=lambda item: (item['date'], item['kind']))


def save_entry(db_path, data, origin='real', *, today=None):
    validate_origin(db_path, origin)
    allowed = {'kind', 'date', 'value', 'location', 'protocol', 'kcal', 'protein_g', 'carbs_g', 'fat_g',
               'source', 'note', 'correct', 'confirm_suspect'}
    if not isinstance(data, dict) or set(data) - allowed:
        raise ValueError('Campos do registro inválidos.')
    kind, day = data.get('kind'), data.get('date')
    measured = day_value(day, today)
    if kind not in ('weight', 'waist', 'food'):
        raise ValueError('Tipo de registro inválido.')
    for flag in ('correct', 'confirm_suspect'):
        if flag in data and type(data[flag]) is not bool:
            raise ValueError(f'{flag} deve ser booleano.')
    source = data.get('source')
    if source not in ('user', 'imported', 'estimated', 'test') or (origin == 'real' and source == 'test'):
        raise ValueError('Informe uma fonte válida; testes exigem origem simulated.')
    for key in ('note', 'protocol'):
        if key in data and (not isinstance(data[key], str) or len(data[key]) > 3000):
            raise ValueError(f'Texto inválido: {key}.')
    item = {'kind': kind, 'date': day, 'source': source, 'origin': origin, 'note': data.get('note', ''),
            'correction_confirmed': data.get('correct', False), 'suspect_confirmed': data.get('confirm_suspect', False)}
    rows = entries(db_path, origin)
    prior = next((row for row in rows if row['kind'] == kind and row['date'] == day), None)
    if prior is not None and data.get('correct') is not True:
        raise ValueError('Já existe um registro nesse dia. Confirme a correção para substituí-lo com histórico.')
    if kind == 'food':
        if any(key in data for key in ('value', 'location', 'protocol')):
            raise ValueError('Alimentação não aceita campos de medição corporal.')
        for key, maximum in [('kcal', 20000), ('protein_g', 1500), ('carbs_g', 3000), ('fat_g', 1500)]:
            item[key] = number(data.get(key), key, 0, maximum, optional=True)
        macros = [item[key] for key in ('protein_g', 'carbs_g', 'fat_g')]
        if item['kcal'] is not None and all(v is not None for v in macros):
            energy = 4 * macros[0] + 4 * macros[1] + 9 * macros[2]
            if abs(energy - item['kcal']) > max(100, item['kcal'] * .2) and data.get('confirm_suspect') is not True:
                raise ValueError('Calorias e macronutrientes inconsistentes. Confira e confirme o valor suspeito.')
    else:
        if any(key in data for key in ('kcal', 'protein_g', 'carbs_g', 'fat_g')):
            raise ValueError('Medição corporal não aceita campos de alimentação.')
        item['value'] = number(data.get('value'), kind, 20 if kind == 'weight' else 30, 400 if kind == 'weight' else 250)
        item['location'] = data.get('location') if kind == 'waist' else None
        if kind == 'waist':
            if not isinstance(item['location'], str) or not item['location'].strip() or len(item['location']) > 100:
                raise ValueError('Informe o local anatômico exato, por exemplo umbigo.')
            item['location'] = item['location'].strip().casefold()
            if item['location'] == 'outro':
                raise ValueError('Descreva o local anatômico; outro não identifica um ponto comparável.')
        item['protocol'] = data.get('protocol')
        if suspicious_measurement(rows, kind, measured, item['value'], item['location']) and data.get('confirm_suspect') is not True:
            raise ValueError('Oscilação suspeita. Confira a unidade e confirme o valor antes de salvar.')
    with closing(connect(db_path)) as db, db:
        if prior is not None and not db.execute('SELECT 1 FROM nutrition_journal WHERE origin=? AND kind=? AND day=?', (origin, kind, day)).fetchone():
            db.execute('INSERT INTO nutrition_journal(origin,kind,day,payload,created_at) VALUES (?,?,?,?,?)',
                       (origin, kind, day, json.dumps(prior, ensure_ascii=False, allow_nan=False), datetime.now(timezone.utc).isoformat()))
        db.execute('INSERT INTO nutrition_journal(origin,kind,day,payload,created_at) VALUES (?,?,?,?,?)',
                   (origin, kind, day, json.dumps(item, ensure_ascii=False, allow_nan=False), datetime.now(timezone.utc).isoformat()))
        if kind != 'food' and origin == 'real':
            db.execute('INSERT INTO body_measurements(kind,date,value) VALUES (?,?,?) ON CONFLICT(kind,date) DO UPDATE SET value=excluded.value',
                       (kind, day, item['value']))
    return item


def suspicious_measurement(rows, kind, measured, value, location):
    return any(row['kind'] == kind and row.get('location') == location
               and abs((measured - date.fromisoformat(row['date'])).days) <= 2
               and abs(row['value'] - value) > (5 if kind == 'weight' else 8) for row in rows)


def record_body_measurement(db_path, data, *, confirmed=False, expected=None, today=None):
    """Confirma substituições com o valor atual do banco, sem aprovar uma edição posterior."""
    kind, day = data['kind'], data['date']
    if kind not in ('weight', 'waist'):
        raise ValueError('Escolha peso ou cintura.')
    measured = day_value(day, today)
    value = number(data['value'], kind, 20 if kind == 'weight' else 30, 400 if kind == 'weight' else 250)
    rows = entries(db_path, 'real')
    current = next((row for row in rows if row['kind'] == kind and row['date'] == day), None)
    with closing(connect(db_path)) as db:
        revision = db.execute("SELECT MAX(id) FROM nutrition_journal WHERE origin='real' AND kind=? AND day=?", (kind, day)).fetchone()[0]
    token = hashlib.sha256(json.dumps([current, revision], sort_keys=True, ensure_ascii=False).encode()).hexdigest() if current else None
    location = data.get('location', 'umbigo').strip().casefold() if kind == 'waist' else None
    suspect = suspicious_measurement(rows, kind, measured, value, location)
    if confirmed and expected != token or not confirmed and (current is not None or suspect):
        return {'status': 'confirmation_required', 'current': current['value'] if current else None,
                'token': token, 'suspect': suspect, 'changed': confirmed and expected != token}
    save_entry(db_path, {**data, 'source': 'user', 'correct': current is not None,
                        'confirm_suspect': confirmed}, today=today)
    return {'status': 'saved'}


def resting_energy(weight_kg, height_cm, age, equation_sex):
    number(weight_kg, 'peso kg', 20, 400)
    number(height_cm, 'altura cm', 100, 250)
    number(age, 'idade', 18, 120)
    if equation_sex not in ('male', 'female'):
        raise ValueError('Sexo utilizado pela equação não informado.')
    return 10 * weight_kg + 6.25 * height_cm - 5 * age + (5 if equation_sex == 'male' else -161)


def report(db_path, *, reference=None, origin='real', minimum=4):
    reference = reference or local_today()
    if type(minimum) is not int or not 1 <= minimum <= 7:
        raise ValueError('Cobertura mínima deve estar entre 1 e 7.')
    rows = [row for row in entries(db_path, origin) if row['date'] <= reference.isoformat()]
    profile = nutrition_profile(db_path, origin)
    weights = [row for row in rows if row['kind'] == 'weight']
    def window(end):
        start = end - timedelta(days=6)
        values = [row['value'] for row in weights if start.isoformat() <= row['date'] <= end.isoformat()]
        return {'start': start.isoformat(), 'end': end.isoformat(), 'days': len(values), 'required': minimum,
                'mean_kg': mean(values) if values else None, 'sufficient': len(values) >= minimum}
    windows = [window(reference - timedelta(days=7 * i)) for i in range(4)]
    recent, previous = windows[:2]
    sufficient = recent['sufficient'] and previous['sufficient']
    delta = recent['mean_kg'] - previous['mean_kg'] if sufficient else None
    waists = [row for row in rows if row['kind'] == 'waist']
    latest_waist = waists[-1] if waists else None
    older = [] if not latest_waist or not latest_waist['location'] else [row for row in waists[:-1]
        if row['location'] == latest_waist['location'] and date.fromisoformat(row['date']).isocalendar()[:2] != date.fromisoformat(latest_waist['date']).isocalendar()[:2]]
    waist_delta = latest_waist['value'] - older[-1]['value'] if older else None
    reference_weight = profile.get('reference_weight_kg') if not profile.get('reference_date') or profile['reference_date'] <= reference.isoformat() else None
    weight = weights[-1]['value'] if weights else reference_weight
    ree = None
    if all(profile.get(k) is not None for k in ('age', 'height_cm', 'equation_sex')) and weight is not None:
        ree = resting_energy(weight, profile['height_cm'], profile['age'], profile['equation_sex'])
    food = [row for row in rows if row['kind'] == 'food' and recent['start'] <= row['date'] <= recent['end']]
    food_days = sum(row['kcal'] is not None for row in food)
    facts = [f"Cobertura recente: {recent['days']}/7 pesagens; anterior: {previous['days']}/7."]
    if weights:
        facts.append(f"Último peso: {weight:g} kg em {weights[-1]['date']}.")
    facts.append(f"Variação entre médias: {delta:+.2f} kg." if sufficient else 'Dados insuficientes para comparar as médias de peso.')
    if waist_delta is not None:
        facts.append(f"Variação medida de cintura: {waist_delta:+g} cm, de {older[-1]['date']} a {latest_waist['date']}, no mesmo local anatômico.")
    if latest_waist:
        facts.append(f"Última cintura: {latest_waist['value']:g} cm em {latest_waist['date']}; local: {latest_waist['location'] or 'não informado'}.")
    hypotheses = []
    if delta is not None and abs(delta) < .1 and waist_delta is not None and waist_delta < 0:
        hypotheses.append('Possível mudança de composição corporal; as medidas não comprovam ganho muscular ou perda de gordura.')
    plateau_ready = all(w['sufficient'] for w in windows)
    next_data = ['Manter condições de medição consistentes.']
    if plateau_ready and max(w['mean_kg'] for w in windows) - min(w['mean_kg'] for w in windows) < .2:
        next_data.append('Quatro janelas com médias próximas: revisar dados e rotina. Estes registros não permitem prescrever alterações calóricas.')
    warnings = ['REE é uma estimativa incerta de repouso, não TDEE nem meta de ingestão.',
                'Variações da balança não medem gordura; água, alimentação e rotina afetam o peso.']
    if any(row['location'] is None for row in waists):
        warnings.append('Há cinturas antigas com local não informado; não foram comparadas às medidas no umbigo.')
    return {'reference_date': reference.isoformat(), 'timezone': 'America/Recife', 'origin': origin,
            'profile': profile, 'latest_weight': weights[-1] if weights else None,
            'recent': recent, 'previous': previous, 'delta_kg': delta,
            'delta_percent': 100 * delta / previous['mean_kg'] if delta is not None else None,
            'latest_waist': latest_waist, 'previous_waist': older[-1] if older else None,
            'waist_delta_cm': waist_delta, 'ree_kcal_day': ree,
            'ree_input': {'weight_kg': weight, 'weight_date': weights[-1]['date'] if weights else profile.get('reference_date'),
                          'source': weights[-1]['source'] if weights else 'undated_reference' if profile.get('reference_date') is None else 'reference'},
            'ree_method': 'Mifflin–St Jeor simplificada', 'tdee_kcal_day': None, 'calorie_target': None,
            'food_coverage_days': food_days, 'food_entries': food, 'four_week_coverage': windows,
            'facts': facts, 'hypotheses': hypotheses, 'next_data': next_data, 'warnings': warnings}


def body_measurement_context(db_path, *, reference=None, origin='real', days=30):
    """Registros corporais recentes, sem preencher dias ou inferir valores."""
    validate_origin(db_path, origin)
    if type(days) is not int or not 1 <= days <= 365:
        raise ValueError('Período de medições deve ter entre 1 e 365 dias.')
    reference = reference or local_today()
    start = reference - timedelta(days=days - 1)
    recent = [row for row in entries(db_path, origin)
              if row['kind'] in ('weight', 'waist') and start.isoformat() <= row['date'] <= reference.isoformat()]
    weight = [{'date': row['date'], 'kg': row['value']} for row in recent if row['kind'] == 'weight']
    waist = [{'date': row['date'], 'cm': row['value'], 'location': row.get('location')} for row in recent if row['kind'] == 'waist']
    available_dates = [row['date'] for row in recent]
    return {'origin': origin, 'period': {'start': start.isoformat(), 'end': reference.isoformat(), 'requested_days': days,
            'available_start': min(available_dates) if available_dates else None},
            'weight': weight, 'waist': waist}


def body_measurement_context_text(value):
    lines = ['BODY MEASUREMENTS', f"Period: {value['period']['start']} to {value['period']['end']}",
             'Only registered values are included. Missing dates mean no record.', '', 'Weight (kg):']
    lines.extend(f"- {item['date']}: {item['kg']:g} kg" for item in value['weight'])
    if not value['weight']:
        lines.append('- No registered values.')
    lines.extend(['', 'Waist (cm):'])
    lines.extend(f"- {item['date']}: {item['cm']:g} cm" + (f" ({item['location']})" if item['location'] else '')
                 for item in value['waist'])
    if not value['waist']:
        lines.append('- No registered values.')
    return '\n'.join(lines)


def report_text(value):
    metrics = []
    for label, window in [('Média recente', value['recent']), ('Média anterior', value['previous'])]:
        if window['mean_kg'] is not None:
            metrics.append(f"{label}: {window['mean_kg']:.2f} kg, {window['start']} a {window['end']}.")
    if value['ree_kcal_day'] is not None:
        metrics.append(f"REE estimado: {value['ree_kcal_day']:.2f} kcal/dia. Não é meta de ingestão.")
    return '\n'.join(['Resumo de evolução até ' + value['reference_date'],
        'Fatos', *value['facts'], *metrics, 'Hipóteses', *(value['hypotheses'] or ['Nenhuma hipótese sustentada.']),
        'Próximos dados', *value['next_data'], 'Limites', *value['warnings']])


def export_data(db_path):
    with closing(connect(db_path)) as db:
        revisions = [dict(row) | {'payload': json.loads(row['payload'])} for row in
                     db.execute("SELECT id,kind,day,payload,created_at FROM nutrition_journal WHERE origin='real' ORDER BY id")]
        profiles = [dict(row) | {'payload': json.loads(row['payload'])} for row in
                    db.execute('SELECT version,created_at,payload FROM nutrition_profile ORDER BY version')]
    return {'report': report(db_path), 'entries': entries(db_path, 'real'), 'revisions': revisions, 'profiles': profiles}
