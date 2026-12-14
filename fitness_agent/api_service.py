"""Casos de uso HTTP, reaproveitando regras e transações da Fase 1."""
import logging
import secrets
import threading
from contextlib import closing
from pathlib import Path

from .analysis import list_analyses, retry_analysis, schedule_review
from .automatic_backup import snapshot_database
from .planning import decide, list_proposals
from .profile import initialize_profile, load_profile, save_profile
from .measurements import initialize_measurements, load_measurements, save_measurement
from .storage import connect, import_payload
from .tracker_storage import (execute_command, initialize_tracker, load_state,
                              pending_openbot_deliveries, mark_openbot_delivery_attempt,
                              mark_openbot_delivery_failed, mark_openbot_delivery_sent)


class ApiService:
    def __init__(self, db_path):
        self.db_path = Path(db_path).resolve()
        self.token = secrets.token_urlsafe(32)
        self.lock = threading.Lock()
        self.delivery_lock = threading.Lock()
        self.drafts = {}

    def initialize(self, *, cycle_notifier=None):
        initialize_tracker(self.db_path)
        initialize_profile(self.db_path)
        initialize_measurements(self.db_path)
        from .nutrition import initialize_nutrition
        initialize_nutrition(self.db_path)
        if cycle_notifier:
            self.flush_openbot_deliveries(cycle_notifier)

    def flush_openbot_deliveries(self, notifier):
        """Entrega avisos pendentes; o mesmo ciclo gera sempre o mesmo delivery ID."""

        with self.delivery_lock:
            for delivery in pending_openbot_deliveries(self.db_path):
                cycle_id = delivery['cycle_id']
                mark_openbot_delivery_attempt(self.db_path, cycle_id)
                try:
                    notifier(cycle_id)
                except (OSError, ValueError) as error:
                    mark_openbot_delivery_failed(self.db_path, cycle_id, error)
                    logging.getLogger(__name__).warning(
                        'Falha ao avisar o OpenBot; entrega pendente para nova tentativa: %s', cycle_id)
                else:
                    mark_openbot_delivery_sent(self.db_path, cycle_id)

    def measurements(self):
        with self.lock:
            return load_measurements(self.db_path)

    def record_measurement(self, kind, day, value):
        with self.lock:
            return save_measurement(self.db_path, kind, day, value)

    def state(self):
        with self.lock:
            return load_state(self.db_path)

    def command(self, data, *, cycle_notifier=None):
        with self.lock:
            notify = cycle_notifier is not None and data.get('action') == 'addSession'
            result = execute_command(self.db_path, data)
            if data.get('action') in ('addSession', 'updateSession'):
                snapshot_database(self.db_path)
        if notify:
            self.flush_openbot_deliveries(cycle_notifier)
        return result

    def profile(self):
        return load_profile(self.db_path)

    def update_profile(self, profile, confirmed):
        with self.lock:
            result = save_profile(self.db_path, profile, confirmed)
            schedule_review(self.db_path, trigger='profile_update')
            return result

    def analyses(self):
        return {'analyses': list_analyses(self.db_path)}

    def retry(self, analysis_id):
        retry_analysis(self.db_path, analysis_id)
        return self.analyses()

    def proposals(self):
        return {'proposals': list_proposals(self.db_path)}

    def jhony_history(self, report, start_date, end_date):
        from datetime import date
        from .followups import intervention_report
        from .tools import period_summary

        start, end = date.fromisoformat(start_date), date.fromisoformat(end_date)
        if end < start or (end - start).days > 366:
            raise ValueError('Informe um intervalo válido de até 366 dias.')
        reports = {'period_summary': period_summary, 'intervention_followups': intervention_report}
        with self.lock:
            return reports[report](self.db_path, start.isoformat(), end.isoformat(), origin='real')

    def jhony_review(self):
        from .jhony_review import build_packet
        with self.lock:
            return build_packet(self.db_path)

    def import_jhony_review(self, text, *, automatic=False):
        from .jhony_import import import_response
        with self.lock:
            try:
                result = import_response(self.db_path, text)
            except ValueError as error:
                if not automatic:
                    raise
                result = {'status': 'rejected', 'message': str(error)}
            message = result['message'] if result['status'] == 'rejected' else ''
            with closing(connect(self.db_path)) as db, db:
                db.execute('CREATE TABLE IF NOT EXISTS jhony_delivery_error (id INTEGER PRIMARY KEY, message TEXT NOT NULL)')
                db.execute('INSERT OR REPLACE INTO jhony_delivery_error VALUES (1, ?)', (message,))
            return result

    def jhony_import_status(self):
        from .jhony_import import latest_import
        with self.lock:
            with closing(connect(self.db_path)) as db:
                table = db.execute("SELECT 1 FROM sqlite_master WHERE name='jhony_delivery_error'").fetchone()
                error = db.execute('SELECT message FROM jhony_delivery_error WHERE id=1').fetchone() if table else None
            if error and error[0]:
                return {'status': 'rejected', 'message': error[0]}
            return latest_import(self.db_path)

    def decision(self, proposal_id, decision):
        with self.lock:
            decide(self.db_path, proposal_id, decision)
        return self.proposals()

    def history(self):
        with closing(connect(self.db_path)) as db:
            rows = db.execute("SELECT performed_on, routine FROM sessions WHERE origin='real' "
                              'ORDER BY performed_on DESC, id DESC LIMIT 20').fetchall()
        return {'sessions': [dict(row) for row in rows]}

    def ask(self, question):
        from .agent import run_agent
        if not question.strip():
            raise ValueError('Escreva uma pergunta de até 10 mil caracteres.')
        return run_agent(question, self.db_path, verbose=False, origin='real', verified_only=True)

    def preview(self, text, day, routine):

        from .logging_ui import parse_note
        draft = parse_note(text, day, routine)
        draft_id = secrets.token_urlsafe(24)
        with self.lock:
            if len(self.drafts) >= 100:
                self.drafts.pop(next(iter(self.drafts)))
            self.drafts[draft_id] = draft['session']
        return {**draft, 'draft_id': draft_id}

    def save(self, draft_id, confirmed):
        if confirmed is not True:
            raise ValueError('Confira a prévia e confirme o treino antes de salvar.')
        with self.lock:
            session = self.drafts.get(draft_id)
            if session is None:
                raise ValueError('Prévia expirada ou já salva. Organize a anotação novamente.')
            result = import_payload(self.db_path, {'sessions': [session]}, reject_existing=True)
            snapshot_database(self.db_path)
            del self.drafts[draft_id]
        return {'message': 'Treino real salvo.', **result}
