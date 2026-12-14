"""Copia um banco SQLite com consistência, inclusive quando ele está em uso."""
import argparse
import sqlite3
from pathlib import Path


def copy_database(source: Path, destination: Path) -> None:
    source = source.resolve()
    destination = destination.resolve()
    if not source.is_file():
        raise FileNotFoundError(f'Banco não encontrado: {source}')
    if source == destination:
        raise ValueError('A origem e o destino precisam ser arquivos diferentes.')
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + '.tmp')
    temporary.unlink(missing_ok=True)
    try:
        source_db = sqlite3.connect(source)
        destination_db = sqlite3.connect(temporary)
        try:
            source_db.backup(destination_db)
            result = destination_db.execute('PRAGMA integrity_check').fetchone()[0]
        finally:
            destination_db.close()
            source_db.close()
        if result != 'ok':
            raise ValueError(f'A cópia SQLite falhou na verificação: {result}')
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    copy_database(args.source, args.destination)
    print(args.destination.resolve())


if __name__ == '__main__':
    main()
