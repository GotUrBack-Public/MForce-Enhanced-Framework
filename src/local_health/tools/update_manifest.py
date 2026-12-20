"""Check or regenerate src/local_health/manifest.json.

The dashboard's "Dateiintegrität" check compares its program files with this
manifest. After an intended change to one of those files (for example a
dependency bump in requirements.txt), run:

    python3 src/local_health/tools/update_manifest.py --write

and commit the updated manifest together with the change. Without --write the
script only reports differences and exits with status 1 if there are any.
"""
import argparse
import ast
import hashlib
import json
import sys
from pathlib import Path

DASHBOARD = Path(__file__).resolve().parents[1]
MANIFEST = DASHBOARD / 'manifest.json'


def program_files(root=DASHBOARD):
    """Read the FILES tuple from start.py without importing its dependencies."""
    tree = ast.parse((root / 'start.py').read_text(encoding='utf-8'))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == 'FILES' for target in node.targets):
            value = ast.literal_eval(node.value)
            if not isinstance(value, tuple) or not all(isinstance(name, str) for name in value):
                raise ValueError('FILES in start.py must be a tuple of file names')
            return value
    raise ValueError('FILES not found in start.py')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def expected_manifest(root=DASHBOARD):
    return {name: digest(root / name) for name in program_files(root)}


def differences(root=DASHBOARD):
    """Return a sorted list of human-readable manifest mismatches."""
    current = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    wanted = expected_manifest(root)
    problems = []
    for name in sorted(set(current) | set(wanted)):
        if name not in wanted:
            problems.append(f'{name}: listed in manifest.json but not in start.py FILES')
        elif name not in current:
            problems.append(f'{name}: missing from manifest.json')
        elif current[name] != wanted[name]:
            problems.append(f'{name}: hash differs from file content')
    return problems


def render(manifest):
    return json.dumps(manifest, indent=2) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--write', action='store_true', help='rewrite manifest.json from the current files')
    args = parser.parse_args(argv)
    if args.write:
        MANIFEST.write_text(render(expected_manifest()), encoding='utf-8')
        print(f'Updated {MANIFEST.name} for {len(program_files())} files.')
        return 0
    problems = differences()
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        print('Run with --write after reviewing the changes.', file=sys.stderr)
        return 1
    print('manifest.json matches all program files.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
