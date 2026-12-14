"""Ensaio semanal com Ollama real e SQLite descartável. Nunca usa o banco pessoal."""
import copy
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import test_planning
from fitness_agent.analysis import list_analyses, process_next
from fitness_agent.planning import list_proposals
from fitness_agent.tracker_storage import execute_command, load_state
from fitness_agent.weekly import list_weekly, schedule_weekly


def run():
    fixture = test_planning.TestPlanning(); fixture.setUp()
    try:
        routine, session = fixture.fixture()
        other = copy.deepcopy(routine); other.update(id='r2', name='Ficha B de teste')
        execute_command(fixture.db, {'action': 'addRoutine', 'routine': other})
        for index, (day, routine_id) in enumerate([('2026-09-17', 'r1'), ('2026-09-24', 'r1'),
                                                  ('2026-09-18', 'r2'), ('2026-09-25', 'r2'), ('2026-10-02', 'r2')]):
            item = copy.deepcopy(session)
            item.update(id=f'weekly-fiction-{index}', date=day, routineId=routine_id,
                        routine=routine['name'] if routine_id == 'r1' else other['name'])
            execute_command(fixture.db, {'action': 'addSession', 'session': item})
        before = load_state(fixture.db)
        schedule_weekly(fixture.db, datetime(2026, 10, 4, 23, tzinfo=timezone.utc))

        from contextlib import closing
        from fitness_agent.storage import connect
        with closing(connect(fixture.db)) as db, db:
            db.execute("UPDATE workout_analyses SET status='superseded' WHERE status='queued' AND revision NOT LIKE 'weekly:%'")
        while process_next(fixture.db): pass
        weekly = list_weekly(fixture.db)[0]
        analyses = [a for a in list_analyses(fixture.db) if a['evidence'].get('weekly_period')]
        checks = {
            'weekly_completed': weekly['status'] == 'completed',
            'both_routines_analyzed': len(analyses) == 2,
            'all_model_reviews_validated': all(a['review'] and a['review']['status'] == 'completed' for a in analyses),
            'weekly_totals_exact': weekly['summary']['sessions'] == 2 and weekly['summary']['working_sets'] == 4 and weekly['summary']['total_reps'] == 36,
            'personal_records_and_plan_unchanged': load_state(fixture.db) == before,
            'only_pending_proposals': all(p['status'] == 'pending' for p in list_proposals(fixture.db)),
        }
        report = {'model': 'qwen3:4b', 'origin': 'synthetic fixtures in disposable database',
                  'checks': checks, 'weekly': weekly,
                  'reviews': [{'routine': a['routine'], 'status': a['status'], 'review': a['review']} for a in analyses]}
        target = Path('docs/weekly-ollama-2026-10-21.json')
        target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(checks, ensure_ascii=False), flush=True)
        return all(checks.values())
    finally:
        fixture.doCleanups()


if __name__ == '__main__':
    raise SystemExit(0 if run() else 1)
