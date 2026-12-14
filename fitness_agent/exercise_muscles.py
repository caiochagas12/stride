"""Classificação principal aprovada pelo usuário, sem inferir exercícios novos."""
from .exercise_names import english_exercise_name

APPROVED_GROUPS = {
    'Chest': ('Plate-Loaded Bench Press', 'Barbell Bench Press', 'Incline Dumbbell Press',
              'Cable Chest Fly', 'Pec Deck', 'Flat Dumbbell Press', 'Machine Chest Press'),
    'Back': ('Row - Plate-loaded', 'Machine Row', 'Plate-Loaded Row', 'Seated Cable Row', 'Lat Pulldown', 'Barbell Row'),
    'Shoulders': ('Shoulder Press - Dumbbell', 'Dumbbell Shoulder Press', 'Frontal Raises', 'Lateral Raise', 'Reverse Fly'),
    'Biceps': ('Preacher Curl', 'Incline Dumbbell Curl', 'Barbell Curl', 'Hammer Curl'),
    'Triceps': ('Rope Pushdown', 'Triceps Pushdown', 'Overhead Triceps Extension'),
    'Forearms': ('Reverse Curl', 'Wrist Curl', 'Reverse Wrist Curl'),
    'Quads': ('Smith Machine Squat', 'Hack Squat', 'Leg Extension', 'Barbell Squat', 'Leg Press'),
    'Hamstrings': ('Leg Curl', 'Barbell Romanian Deadlift'),
    'Calves': ('Calf Raise', 'Standing Machine Calf Raise'),
    'Abs': ('Machine Crunch', 'Weighted Crunch'),
}
MUSCLE_BY_NAME = {name.casefold(): group for group, names in APPROVED_GROUPS.items() for name in names}


def exercise_muscle(name, recorded='Other'):
    return MUSCLE_BY_NAME.get(english_exercise_name(name).strip().casefold(), recorded)
