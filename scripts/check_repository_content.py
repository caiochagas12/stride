"""Check indexed files before publishing. This is not a general secret scanner."""
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

PRIVATE_PARTS = {'.venv', '.test-tmp', '.verification-runs', 'backups', 'registros',
                 'outputs', '__pycache__', 'node_modules', 'dist', '.training-tests', '.vite'}
ROOT_FILES = {'dockerfile', 'compose.yaml', 'compose.production.yaml', '.docker.env.example', '.dockerignore', '.gitignore', '.gitattributes', 'readme.md', 'contributing.md', 'agents.md',
              'requirements.txt', 'requirements-dev.txt', 'requirements-lock.txt',
              'abrir fitness agent.cmd', 'license'}
SOURCE_DIRS = {'.agents', '.github', 'demo', 'docs', 'fitness_agent', 'frontend', 'scripts', 'tests'}
TEXT_RULES = {
    'GitHub credential': re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b'),
    'private key': re.compile(r'-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----'),
    'machine-specific user path': re.compile(r'(?i)(?:[a-z]:[\\/]+|file:///)[^\r\n"<>]*?users[\\/]+[^\s\\/"<>]+'),
}


def violations(path, data, private_markers=()):
    parts = PurePosixPath(path.replace('\\', '/')).parts
    lower = tuple(part.casefold() for part in parts)
    name = lower[-1]
    blocked = (bool(PRIVATE_PARTS.intersection(lower)) or name == 'remote-access.json'
               or name == '.env' or name.startswith('.env.') and name != '.env.example'
               or re.search(r'\.(?:db|sqlite|sqlite3)(?:-|$)|\.(?:log|pem|key|pyc)$', name)
               or lower[0] not in SOURCE_DIRS and path.casefold() not in ROOT_FILES
               or lower[0] == 'docs' and (len(lower) < 3 or lower[1] != 'public')
               or len(lower) == 2 and lower[0] == 'frontend' and name.endswith('.png'))
    result = [f'{path}: excluded local or generated file'] if blocked else []
    if name.endswith(('.png', '.ttf')):
        return result
    try:
        text = data.decode('utf8')
    except UnicodeDecodeError:
        return result
    for number, line in enumerate(text.splitlines(), 1):
        for rule, pattern in TEXT_RULES.items():
            if pattern.search(line):
                result.append(f'{path}:{number}: {rule}')
        if any(marker and marker in line for marker in private_markers):
            result.append(f'{path}:{number}: private machine hostname')
    return result


def git(*arguments):
    result = subprocess.run(['git', *arguments], capture_output=True)
    if result.returncode:
        raise RuntimeError('Could not read the Git index.')
    return result.stdout


def main():
    root = Path(git('rev-parse', '--show-toplevel').decode().strip())
    files = [entry.decode('utf8') for entry in git('-C', str(root), 'ls-files', '--cached', '-z').split(b'\0') if entry]
    if not files:
        print('No indexed files to check. Stage the intended source first.', file=sys.stderr)
        return 1
    markers = ()
    config = root / 'remote-access.json'
    if config.is_file():
        host = json.loads(config.read_text(encoding='utf8')).get('tailscale_host')
        if isinstance(host, str):
            markers = (host,)
    failures = [issue for path in files for issue in violations(path, git('-C', str(root), 'show', ':' + path), markers)]
    if failures:
        print('\n'.join(failures), file=sys.stderr)
        return 1
    print(f'Repository content check passed for {len(files)} indexed files.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
