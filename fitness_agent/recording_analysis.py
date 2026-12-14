"""Strength calculation boundaries for explicitly recorded techniques."""


def working_sets(exercise):
    return [s for s in exercise['sets'] if s.get('set_type', 'working') != 'warmup']


def special_technique(exercise):
    sets = exercise.get('sets', [])
    return bool(exercise.get('superset_group') or isinstance(sets, list) and any(s.get('set_type') == 'drop' for s in sets))


def strength_session(session):
    return {**session, 'exercises': [{**e, 'sets': working_sets(e)} for e in session['exercises']]}


def recording_context(session):
    warmups = sum(s.get('set_type') == 'warmup' for e in session['exercises'] for s in e['sets'])
    drops = sum(s.get('set_type') == 'drop' for e in session['exercises'] for s in e['sets'])
    groups = sorted({e['superset_group'] for e in session['exercises'] if e.get('superset_group')})
    preparation = [{'exercise': e['name'], **({'exercise_id': e['exerciseId']} if e.get('exerciseId') else {}),
                    **{field: e[field] for field in ('warmup_done', 'preparation_done') if field in e}}
                   for e in session['exercises'] if 'warmup_done' in e or 'preparation_done' in e]
    if not (warmups or drops or groups or preparation or session.get('cardio')):
        return None
    return {'warmup_sets_excluded': warmups, 'drop_entries_counted_as_work': drops,
            **({'exercise_preparation': preparation} if preparation else {}),
            'superset_groups': groups, 'cardio': session.get('cardio', []),
            'limitation': 'Aquecimentos e cardio não entram nos totais de trabalho. Etapas de drop set contam como entradas de trabalho, não como séries normais equivalentes. Drop sets e superséries não fundamentam progressão automática. Sinalizar aquecimento ou preparação feito/não feito é autorrelato; ausência é desconhecida. Essas respostas não comprovam prontidão, fadiga ou necessidade de ajustar carga.'}
