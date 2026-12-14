import unittest
from fitness_agent.progression import convention_key

class TestPlatesOnlyConvention(unittest.TestCase):
    def test_excluding_bar_matches_total_plates_but_not_bar_plus_plates(self):
        value = convention_key('Total loaded plates (both sides, excluding bar)')
        self.assertEqual(value, convention_key('Total de anilhas dos dois lados'))
        self.assertNotEqual(value, convention_key('Total bar + plates'))
        self.assertNotEqual(value, convention_key('Anilhas por lado'))
