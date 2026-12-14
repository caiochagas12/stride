"""Read the Stride review packet through a local MCP tool."""
import json
import sys
from datetime import date
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fitness_agent.progression import compact_progress_history
from fitness_agent.scientific_library import search_references


server = FastMCP('Stride')
MAX_WORKOUT_QUERY_DAYS = 35


def read_stride(path: str) -> dict:
    try:
        with urlopen(f'http://127.0.0.1:8766{path}', timeout=10) as response:
            return json.load(response)
    except HTTPError as error:
        raise ValueError(f'Stride não preparou a revisão (HTTP {error.code}).') from error
    except (URLError, TimeoutError) as error:
        raise ValueError('Abra o Stride neste computador e tente novamente.') from error


@server.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
def read_stride_weekly_review() -> str:
    """Read the closed cycle, totals, response contract, and compact comparable history. Use full-history tools only when needed evidence is missing."""
    return read_stride('/api/jhony-review')['text']


@server.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
def read_stride_exercise_history(exercise_name: str) -> str:
    """Read a compact real history: oldest comparable baseline plus three recent exposures.

    Full records remain in Stride; use read_stride_workouts with exact dates when older
    session details are needed. This tool does not send the entire history to the model.
    """
    sessions = read_stride('/api/state')['sessions']
    history = compact_progress_history(
        [session for session in sessions if session.get('origin') == 'real'],
        exercise_name,
    )
    return json.dumps(history, ensure_ascii=False)


@server.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
def read_stride_workouts(start_date: date, end_date: date) -> str:
    """Read real workouts in an inclusive date range of at most 35 days, ordered by date."""
    if end_date < start_date or (end_date - start_date).days >= MAX_WORKOUT_QUERY_DAYS:
        raise ValueError('Informe um intervalo válido de até 35 dias.')
    start, end = start_date.isoformat(), end_date.isoformat()
    sessions = [
        session for session in read_stride('/api/state')['sessions']
        if session.get('origin') == 'real' and start <= session['date'] <= end
    ]
    sessions.sort(key=lambda session: (session['date'], session.get('createdAt', ''), session['id']))
    return json.dumps({
        'start_date': start, 'end_date': end, 'session_count': len(sessions),
        'sessions': sessions,
    }, ensure_ascii=False)


@server.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
def read_stride_volume(start_date: date, end_date: date) -> str:
    """Read real workout totals by exercise and primary muscle for inclusive dates."""
    path = f'/api/jhony-review/summary?start_date={start_date}&end_date={end_date}'
    return json.dumps(read_stride(path), ensure_ascii=False)


@server.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
def read_stride_approved_targets(start_date: date, end_date: date) -> str:
    """Read approved targets and their outcomes for inclusive dates."""
    path = f'/api/jhony-review/followups?start_date={start_date}&end_date={end_date}'
    return json.dumps(read_stride(path), ensure_ascii=False)


@server.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
def search_training_evidence(query: str = '', decision_domains: list[str] | None = None, limit: int = 3) -> str:
    """Search the reviewed scientific library for one training decision.

    Use this only when a coaching claim needs scientific support. Pass known
    domains such as set_rest, rir, volume, load_reps, or exercise_selection.
    The result is bounded and never searches the open web.
    """
    return json.dumps(search_references(query, decision_domains, limit), ensure_ascii=False)


@server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False))
def submit_stride_review(text: str) -> dict:
    """Submit the final JHONY review with its JSON block. Valid changes await human approval."""
    token = read_stride('/api/token')['token']
    request = Request('http://127.0.0.1:8766/api/jhony-review/submit',
                      data=json.dumps({'text': text}).encode(),
                      headers={'Content-Type': 'application/json', 'X-Log-Token': token})
    try:
        with urlopen(request, timeout=15) as response:
            result = json.load(response)
    except HTTPError as error:
        return {'status': 'rejected', 'message': json.load(error)['error']}
    return {key: result[key] for key in ('status', 'message')}


if __name__ == '__main__':
    server.run(transport='stdio')
