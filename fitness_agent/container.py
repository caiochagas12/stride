"""Container entry point; the Windows CLI keeps its loopback-only listener."""
import os
from functools import partial
from pathlib import Path
from .api import create_app
from .storage import PERSONAL_DB


def create_container_app(*, env=None, frontend_dir=None):
    settings = os.environ if env is None else env
    port = int(settings.get('FITNESS_PUBLIC_PORT', '8767'))
    if not 1 <= port <= 65535:
        raise ValueError('FITNESS_PUBLIC_PORT deve estar entre 1 e 65535.')
    worker = settings.get('FITNESS_START_WORKER', '0')
    if worker not in ('0', '1'):
        raise ValueError('FITNESS_START_WORKER deve ser 0 ou 1.')
    frontend = Path(frontend_dir) if frontend_dir is not None else Path(__file__).resolve().parents[1] / 'frontend' / 'dist'
    url = settings.get('STRIDE_OPENBOT_WEBHOOK_URL')
    secret = settings.get('STRIDE_OPENBOT_WEBHOOK_SECRET')
    if bool(url) != bool(secret):
        raise ValueError('Configure o endereço e a chave do webhook do OpenBot juntos.')
    notifier = None
    if url and secret:
        from .openbot_webhook import notify_cycle_closed
        notifier = partial(notify_cycle_closed, url, secret)
    return create_app(settings.get('FITNESS_DB_PATH', PERSONAL_DB), frontend,
                      start_worker=worker == '1', port=port,
                      cycle_notifier=notifier,
                      private_host=settings.get('FITNESS_PRIVATE_HOST') or None)
