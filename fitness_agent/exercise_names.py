"""Nomes em inglês para apresentação, sem reescrever o histórico original."""

ENGLISH_NAMES = {
    'Machine Row': 'Row - Plate-loaded',
    'Plate-Loaded Row': 'Row - Plate-loaded',
    'Dumbbell Shoulder Press': 'Shoulder Press - Dumbbell',
    'Seated Dumbbell Shoulder Press': 'Shoulder Press - Dumbbell',
    'Weighted Crunch': 'Machine Crunch',
    'Supino na máquina com anilhas': 'Plate-Loaded Bench Press',
    'Supino horizontal deitado na máquina': 'Plate-Loaded Bench Press',
    'Remada na máquina c/ apoio para o peito': 'Row - Plate-loaded',
    'Remada na máquina com apoio para o peito': 'Row - Plate-loaded',
    'Puxada alta com barra longa': 'Lat Pulldown',
    'Elevação lateral com halteres': 'Lateral Raise',
    'Rosca Scott com halter': 'Preacher Curl',
    'Tríceps na polia com corda': 'Rope Pushdown',
    'Extensão de punho com halter': 'Reverse Wrist Curl',
    'Agachamento no Smith': 'Smith Machine Squat',
    'Flexora sentada': 'Leg Curl',
    'Cadeira extensora': 'Leg Extension',
    'Panturrilha na máquina em pé': 'Standing Machine Calf Raise',
    'Abdominal na máquina': 'Machine Crunch',
    'Supino inclinado com halteres': 'Incline Dumbbell Press',
    'Peck deck para peito': 'Pec Deck',
    'Crucifixo inverso na máquina': 'Reverse Fly',
    'Rosca com halteres no banco inclinado': 'Incline Dumbbell Curl',
    'RDL — levantamento romeno com barra': 'Barbell Romanian Deadlift',

    'Chest-Supported Machine Row': 'Row - Plate-loaded',
    'Lat Pulldown (Long Bar)': 'Lat Pulldown',
    'Dumbbell Lateral Raise': 'Lateral Raise',
    'Dumbbell Preacher Curl': 'Preacher Curl',
    'Rope Triceps Pushdown': 'Rope Pushdown',
    'Dumbbell Wrist Extension': 'Reverse Wrist Curl',
    'Seated Leg Curl': 'Leg Curl',
    'Pec Deck Fly': 'Pec Deck',
    'Pec deck fly': 'Pec Deck',
    'Reverse Pec Deck Fly': 'Reverse Fly',
    'Reverse fly': 'Reverse Fly',
    'Preacher curl': 'Preacher Curl',
    'Leg curl': 'Leg Curl',
    'Lateral raise': 'Lateral Raise',
    'Rope triceps pushdown': 'Rope Pushdown',
}


def english_exercise_name(name):
    return ENGLISH_NAMES.get(name, name)
