"""Equipment identity and local coaching knowledge, without load conversion."""
import re

EQUIPMENT = ('cable', 'dumbbell', 'machine', 'barbell', 'bodyweight', 'unknown')


def equipment_of(exercise):
    if exercise.get('equipment') in EQUIPMENT:
        return exercise['equipment']
    from .exercise_names import english_exercise_name
    name = english_exercise_name(exercise.get('name', '')).casefold()
    convention = exercise.get('load_convention', '').casefold()
    if 'cable' in name or 'cabo' in convention or 'rope pushdown' in name:
        return 'cable'
    if 'dumbbell' in name or 'halter' in convention or 'dumbbell' in convention:
        return 'dumbbell'
    if 'barbell' in name:
        return 'barbell'
    if any(word in name for word in ('machine', 'plate-loaded', 'smith', 'pec deck')):
        return 'machine'
    return 'unknown'


def movement_key(exercise):
    from .exercise_names import english_exercise_name
    from .progression import normalized
    name = english_exercise_name(exercise['name'])
    name = re.sub(r'\b(?:dumbbell|machine|plate-loaded)\b', '', name, flags=re.I)
    return normalized(re.sub(r'\s+', ' ', name).strip(' -'))


def same_variant(first, second):
    if first.get('equipment') == 'unknown' or second.get('equipment') == 'unknown':
        return False
    return movement_key(first) == movement_key(second) and equipment_of(first) == equipment_of(second)


def validate_equipment(exercise):
    if 'equipment' in exercise and exercise['equipment'] not in EQUIPMENT:
        raise ValueError('Equipamento inválido.')


EQUIPMENT_GUIDE = (
    'Equipamento é um fato separado do nome e da convenção de carga. '
    'cable: resistência na direção do cabo, dependente da posição da polia; não implica torque muscular constante. '
    'dumbbell: peso livre sob gravidade, dificuldade depende da posição e do braço de momento. '
    'machine: trajetória guiada por alavancas; pode usar anilhas ou torre, com geometria própria. '
    'barbell e bodyweight não são halteres nem máquinas. unknown significa não confirmado. '
    'Mesmo movimento em cabo, halter e máquina são variantes diferentes. Não transfira carga, referência, '
    'meta aprovada ou progresso entre equipamentos/convenções; quilogramas iguais não provam resistência '
    'equivalente entre duas máquinas. Não há conversão válida geral nem equipamento universalmente superior. '
    'Estudos de máquinas versus pesos livres e de elevação lateral cabo versus halter não demonstram '
    'superioridade universal ou equivalência de toda remada. Substituição exige justificativa, nova calibração '
    'de carga e aprovação; não aplicar automaticamente. Em troca de máquina para halter, cabo ou outro equipamento, '
    'a conclusão é separar as variantes, nunca afirmar que são registros comparáveis. '
    'Sem equipamento confirmado, explicite a limitação.'
)


def equipment_facts(value):
    """Read-only index for model context; original records remain unchanged."""
    equipment = set()
    def collect(item):
        if isinstance(item, list):
            for child in item:
                collect(child)
        elif isinstance(item, dict):
            if isinstance(item.get('name'), str) and 'load_convention' in item:
                equipment.add((item['name'], item['load_convention'], equipment_of(item)))
            for child in item.values():
                collect(child)
    collect(value)
    return [dict(zip(('name', 'load_convention', 'equipment'), row)) for row in sorted(equipment)]
