import unittest
from fitness_agent.exercise_names import english_exercise_name
from fitness_agent.progression import exercise_key, convention_key
from fitness_agent.exercise_muscles import exercise_muscle
class ConfirmedNames(unittest.TestCase):
 def test_confirmed_aliases(self):
  for names,target,muscle in [(['Machine Row','Plate-Loaded Row','Remada na máquina com apoio para o peito'],'Row - Plate-loaded','Back'),(['Dumbbell Shoulder Press','Seated Dumbbell Shoulder Press'],'Shoulder Press - Dumbbell','Shoulders')]:
   for name in names:
    self.assertEqual(english_exercise_name(name),target)
    self.assertEqual(exercise_key(name),exercise_key(target))
    self.assertEqual(exercise_muscle(name),muscle)
 def test_conventions_preserve_real_differences(self):
  self.assertEqual(convention_key('Weight per side'),convention_key('Anilhas por lado'))
  self.assertNotEqual(convention_key('Por halter; por braço, sem valores D/E separados'),convention_key('Weight per dumbbell'))
  self.assertNotEqual(convention_key('Weight per side'),convention_key('Total loaded plates (both sides)'))
if __name__ == '__main__': unittest.main()
