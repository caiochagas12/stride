"""Interface de linha de comando educativa."""
import argparse
import json
import sys
from pathlib import Path
from .agent import run_agent
from .storage import PERSONAL_DB, import_json, initialize, validate_origin
from .tools import weekly_summary


def main(argv=None):
    parser = argparse.ArgumentParser(description='FITNESS COACH AGENT 0.1 (local, gratuito, somente leitura para o agente)')
    parser.add_argument('--db', default=str(PERSONAL_DB), help='Caminho do banco SQLite (padrão: banco pessoal, somente real)')
    parser.add_argument('--model', default='qwen3:4b', help='Nome do modelo no Ollama')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('init', help='Cria o banco vazio')
    p_serve = commands.add_parser('serve', help='Abre a tela local para colar e registrar treinos')
    p_serve.add_argument('--no-browser', action='store_true', help='Inicia sem abrir o navegador')
    p_serve.add_argument('--port', type=int, default=8765)
    p_import = commands.add_parser('import', help='Importação EXPLÍCITA de JSON')
    p_import.add_argument('json_file')
    p_week = commands.add_parser('weekly', help='Resumo determinístico (sem IA)')
    p_week.add_argument('monday', help='Segunda-feira YYYY-MM-DD')
    p_week.add_argument('--origin', choices=['real', 'simulated'], default='real')
    p_ask = commands.add_parser('ask', help='Pergunta ao agente local que pode chamar ferramentas')
    p_ask.add_argument('question')
    p_ask.add_argument('--origin', choices=['real', 'simulated'], default='real')
    args = parser.parse_args(argv)
    try:
        if args.command == 'serve':
            from .logging_ui import serve
            serve(port=args.port, open_browser=not args.no_browser, db_path=args.db)
            return 0
        if args.command in ('weekly', 'ask'):
            validate_origin(args.db, args.origin)
        initialize(args.db)
        if args.command == 'init':
            print(f'Banco inicializado: {Path(args.db).resolve()} (nenhum dado real importado)')
        elif args.command == 'import':
            print(json.dumps(import_json(args.db, args.json_file), ensure_ascii=False, indent=2))
        elif args.command == 'weekly':
            print(json.dumps(weekly_summary(args.db, args.monday, origin=args.origin), ensure_ascii=False, indent=2))
        elif args.command == 'ask':
            result = run_agent(args.question, args.db, model=args.model, origin=args.origin)
            print('\n=== RESPOSTA DO AGENTE ===\n' + result['answer'])
    except (ValueError, RuntimeError, OSError, KeyError, json.JSONDecodeError) as exc:
        print(f'ERRO: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
