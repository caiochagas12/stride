import json, sys, time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.error import URLError
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fitness_agent.analysis import list_analyses, process_next
from fitness_agent.coach_review import DOMAINS
run = Path(sys.argv[1]).resolve()
assert run.parent == ROOT / '.verification-runs' and run.name.startswith('run-')
manifest = json.loads((run / 'instance.json').read_text(encoding='utf-8'))
db = Path(manifest['db']).resolve()
assert db == run / 'scratch' / 'verification.sqlite'
def gate(name):
    deadline = time.monotonic() + 600
    while not (run / name).exists():
        if time.monotonic() > deadline: raise TimeoutError(name)
        time.sleep(.2)
def save(name):
    (run / 'evidence' / (name + '.json')).write_text(json.dumps({'simulation': True, 'analyses': list_analyses(db)}, ensure_ascii=False, indent=2), encoding='utf-8')
    (run / (name + '-ready')).touch()
gate('demo-fail')
now = datetime.now(timezone.utc)
def outage(*args): raise URLError('SIMULATED Ollama unavailable. No real model request.')
process_next(db, backend=outage, now=now)
save('demo-waiting')
gate('demo-recover')
calls = 0
def reviewer(*args):
    global calls
    calls += 1
    if calls == 1: return {'content': '{}'}
    return {'content': json.dumps({'decision': 'maintain', 'assessment': {key: 'maintain' for key in DOMAINS}, 'hypothesis': 'Manter o planejamento e acompanhar as próximas execuções.', 'uncertainties': ['Recuperação e execução não foram medidas.'], 'evidence_ids': ['session.effort'], 'reference_ids': [], 'changes': [], 'schedule': None})}
process_next(db, backend=lambda *args: {'content': '{"suggestion_id":"maintain"}'}, reviewer=reviewer, structured_review=False, now=now + timedelta(seconds=61))
save('demo-recovered')
