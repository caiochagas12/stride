"""Fluxo de anotação e confirmação com dados fictícios em banco temporário."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from fitness_agent.logging_ui import LogServer, parse_note
from fitness_agent.storage import initialize
from fitness_agent.tools import list_sessions


NOTE = '''TREINO TESTE
Data: 21/10/2026
Alvo: 1–2 RIR nas séries de trabalho.
1. Exercício de teste
2 × 8–12 | Descanso: 3 min
Carga: por halter
S1: 6,5 kg | 10 reps | RIR 0
S2: 6,5 kg | 8 reps
S3: 6,5 kg | 6 reps | RIR ?
CARDIO
Caminhada: 13 min
OBSERVAÇÕES
Dor/desconforto: Não
'''


class TestNoteParser(unittest.TestCase):
    def test_simulated_header_rejected_with_clear_message(self):
        text = '''TREINO B — PERNAS E ABDÔMEN
DADOS SIMULADOS — SOMENTE PARA TESTE
Data simulada: 20/10/2026
Status: SIMULADO — não realizado

Todas as cargas, repetições e RIR abaixo são fictícios.
Não incluir no histórico real, nas análises de progresso ou no Fitness State.
As cargas não são recomendações de treino.'''
        with self.assertRaisesRegex(ValueError, 'somente treinos reais realizados'):
            parse_note(text, '2026-10-20')

    def test_fictional_markers_block_otherwise_valid_workout(self):
        for marker in ('DADOS SIMULADOS', 'Carga fictícia', 'Valores fictícios', 'Status: não realizado', 'Não incluir no histórico real'):
            with self.subTest(marker=marker), self.assertRaisesRegex(ValueError, 'nenhum treino foi salvo'):
                parse_note(NOTE + '\n' + marker)

    def test_actual_sets_decimal_load_and_unknown_rir(self):
        result = parse_note(NOTE)
        session = result['session']
        self.assertEqual(session['date'], '2026-10-21')
        self.assertEqual(session['origin'], 'real')
        self.assertEqual(session['exercises'][0]['load_convention'], 'por halter')
        self.assertEqual(len(session['exercises'][0]['sets']), 3)
        self.assertEqual(session['exercises'][0]['sets'][0], {'load_kg': 6.5, 'reps': 10, 'rir': 0})
        self.assertIsNone(session['exercises'][0]['sets'][1]['rir'])
        self.assertIn(NOTE.strip(), session['notes'])

    def test_missing_date_or_year_is_not_invented(self):
        for replacement in ('', 'Data: 21/10'):
            with self.assertRaisesRegex(ValueError, 'data'):
                parse_note(NOTE.replace('Data: 21/10/2026', replacement))

    def test_incomplete_or_unrecognized_sets_block_preview(self):
        for value in ('S2: 6 kg', 'S2: 6 kg | 8 reps | RIR -1', '6 kg | 8 reps', 'S4: 6 kg | 8 reps'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_note(NOTE.replace('S2: 6,5 kg | 8 reps', value))

    def test_empty_exercise_and_invalid_date_rejected(self):
        with self.assertRaises(ValueError):
            parse_note(NOTE + '\n2. Sem séries')
        with self.assertRaises(ValueError):
            parse_note(NOTE.replace('21/10/2026', '31/02/2026'))

    def test_explicit_fields_can_supply_date_and_routine(self):
        result = parse_note(NOTE.replace('TREINO TESTE\nData: 21/10/2026\n', ''), '2026-10-22', 'A')
        self.assertEqual(result['session']['date'], '2026-10-22')
        self.assertEqual(result['session']['routine'], 'A')

    def test_separate_sides_not_silently_parsed(self):
        with self.assertRaises(ValueError):
            parse_note(NOTE.replace('S1: 6,5 kg | 10 reps | RIR 0', 'S1: D 10 / E 8 reps | 6 kg'))


class TestLogHTTP(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / 'test.sqlite'
        initialize(self.db)
        self.server = LogServer(('127.0.0.1', 0), self.db)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop_server)
        self.url = f'http://127.0.0.1:{self.server.server_port}'

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def post(self, path, data, token=True):
        headers = {'Content-Type': 'application/json'}
        if token:
            headers['X-Log-Token'] = self.server.token
        request = Request(self.url+path, data=json.dumps(data).encode(), headers=headers)
        try:
            with urlopen(request, timeout=5) as response:
                return response.status, json.load(response)
        except HTTPError as exc:
            with exc:
                return exc.code, json.load(exc)

    def test_preview_does_not_write_and_confirmed_save_uses_server_draft(self):
        code, data = self.post('/api/preview', {'text': NOTE})
        self.assertEqual(code, 200)
        self.assertEqual(list_sessions(self.db, '2026-10-21', '2026-10-21')['sessions'], [])
        payload = {'draft_id': data['draft_id'], 'confirmed': False}
        self.assertEqual(self.post('/api/save', payload)[0], 400)
        payload.update(confirmed=True, session={'origin': 'simulated'})
        self.assertEqual(self.post('/api/save', payload)[0], 200)
        saved = list_sessions(self.db, '2026-10-21', '2026-10-21')['sessions']
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]['exercises'], [
            {**exercise, 'muscle': 'Other'} for exercise in data['session']['exercises']])
        self.assertEqual(self.post('/api/save', payload)[0], 400)

    def test_new_preview_for_same_day_routine_cannot_duplicate(self):
        for index in range(2):
            _, data = self.post('/api/preview', {'text': NOTE})
            code, _ = self.post('/api/save', {'draft_id': data['draft_id'], 'confirmed': True})
            self.assertEqual(code, 200 if index == 0 else 400)
        self.assertEqual(len(list_sessions(self.db, '2026-10-21', '2026-10-21')['sessions']), 1)

    def test_page_and_history_and_missing_token(self):
        with urlopen(self.url, timeout=5) as response:
            page = response.read().decode()
            self.assertIn('Salvar treino real', page)
            self.assertNotIn('__TOKEN__', page)
        with urlopen(self.url+'/api/history', timeout=5) as response:
            self.assertEqual(json.load(response)['sessions'], [])
        self.assertEqual(self.post('/api/preview', {'text': NOTE}, token=False)[0], 403)

    def test_simulated_note_cannot_create_draft_or_record(self):
        code, result = self.post('/api/preview', {
            'text': NOTE + '\nDADOS SIMULADOS — SOMENTE PARA TESTE',
            'date': '2026-10-21',
        })
        self.assertEqual(code, 400)
        self.assertIn('somente treinos reais realizados', result['error'])
        self.assertEqual(self.server.service.drafts, {})
        self.assertEqual(list_sessions(self.db, '2026-10-21', '2026-10-21')['sessions'], [])

