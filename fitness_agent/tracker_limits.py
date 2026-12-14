"""Shared tracker limits without transport or database dependencies."""
LIMITS = {'text': 80, 'muscle': 40, 'notes': 50000, 'exercises': 30, 'sets': 20,
          'sessionId': 120, 'safeInteger': 9007199254740991, 'rir': 15,
          'loadExclusive': 10000, 'plannedLoad': 2000, 'plannedReps': 100,
          'loadStep': 5}
