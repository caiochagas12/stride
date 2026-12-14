"""Servidor descartável para validar a tela, sem abrir fitness.db.

Executar na raiz: python -m tests.qa_server não é suportado sem pacote tests;
use python tests/qa_server.py. Os dados abaixo são sintéticos e isolados.
"""
import sys
import argparse
import tempfile
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fitness_agent.logging_ui import LogServer
from fitness_agent.profile import save_profile
from fitness_agent.tracker_storage import execute_command
from fitness_agent.analysis import AnalysisWorker, process_next


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--conflict', action='store_true', help='Cenário de exclusão para avaliar proposta ampla')
    parser.add_argument('--facts-preview', action='store_true', help='Proposta sintética fixa para conferir fatos e hipótese')
    args = parser.parse_args()
    if args.conflict and args.facts_preview:
        parser.error('Use --conflict ou --facts-preview separadamente.')
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix='qa-agent-', dir=root) as temporary:
        db = Path(temporary) / 'QA_ONLY.sqlite'
        server = LogServer(('127.0.0.1', 8767), db, root / 'frontend/dist')
        save_profile(db, {'goal': 'Cenário sintético de teste, sem dados pessoais.', 'available_days': 4,
            'excluded_exercises': ['Overhead triceps extension'] if args.conflict else [],
            'accepted_exercises': ['Triceps pushdown'] if args.conflict else [],
            'restrictions': 'Excluir overhead triceps extension; pushdown aceito.' if args.conflict else None}, confirmed=True)
        execute_command(db, {'action': 'addRoutine', 'routine': {
            'id': 'qa-routine', 'name': 'QA TEMPORÁRIO — NÃO É HISTÓRICO REAL', 'exercises': [{
                'exerciseId': 'custom-overhead' if args.conflict else 'bench',
                'name': 'Overhead triceps extension' if args.conflict else 'Barbell bench press',
                'muscle': 'Triceps' if args.conflict else 'Chest',
                'load_convention': 'Por halter' if args.conflict else 'Total bar + plates', 'sets': 2, 'minReps': 8, 'maxReps': 12,
                'targetRirMin': 1, 'targetRirMax': 2, 'restSeconds': 180}]}})
        worker = AnalysisWorker(db)
        if args.facts_preview:
            execute_command(db, {'action': 'addSession', 'session': {
                'id': 'qa-session', 'routineId': 'qa-routine', 'routine': 'QA TEMPORÁRIO — NÃO É HISTÓRICO REAL',
                'date': '2026-10-01', 'origin': 'real', 'notes': 'Dados fictícios de apresentação.',
                'exercises': [{'exerciseId': 'custom-overhead' if args.conflict else 'bench',
                    'name': 'Overhead triceps extension' if args.conflict else 'Barbell bench press',
                    'load_convention': 'Por halter' if args.conflict else 'Total bar + plates',
                    'sets': [{'load_kg': 10, 'reps': 10, 'rir': 1}, {'load_kg': 10, 'reps': 8, 'rir': None}]}]}})
            from fitness_agent.coach_review import DOMAINS
            response = {'decision': 'propose', 'assessment': {k: 'maintain' for k in DOMAINS},
                'hypothesis': 'Hipótese fictícia para demonstrar a apresentação. Nenhuma recomendação pessoal.',
                'uncertainties': ['Dados sintéticos; técnica e recuperação não avaliadas.'],
                'evidence_ids': ['history.progression', 'profile.goal'], 'reference_ids': [],
                'changes': [{'action': 'edit_exercise', 'routine_id': 'qa-routine',
                    'exercise_id': 'bench', 'values': {'targetRirMin': 2, 'targetRirMax': 3}}], 'schedule': None}
            process_next(db, backend=lambda *args: {'content': '{"suggestion_id":"maintain"}'},
                         reviewer=lambda *args: {'content': json.dumps(response)}, structured_review=False)
        else:
            worker.start()
        print('QA isolado: http://127.0.0.1:8767 | dados sintéticos; fitness.db não é usado.', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            worker.stop.set()
            if worker.thread.is_alive():
                worker.thread.join(timeout=10)
            server.server_close()


if __name__ == '__main__':
    main()
