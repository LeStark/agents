"""Derive the public catalog using only Python 3.11+."""
import argparse
import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def validate(entry, schema):
    if set(entry) != set(schema['required']):
        raise ValueError(f"Unexpected or missing fields: {set(entry) ^ set(schema['required'])}")
    for k, spec in schema['properties'].items():
        value = entry[k]
        if spec['type'] == 'array':
            if not isinstance(value, list) or len(set(value)) != len(value):
                raise ValueError(f"Expected a list of unique {k}")
            values, spec = value, spec['items']
        else:
            values = [value]
        for item in values:
            if not isinstance(item, str) or not item.strip():
                raise ValueError(f"Empty or invalid {k}")
            if 'pattern' in spec and not re.fullmatch(spec['pattern'], item):
                raise ValueError(f"Invalid {k}: {item}")
            if 'enum' in spec and item not in spec['enum']:
                raise ValueError(f"Unsupported {k}: {item}")


def catalog(root=ROOT):
    schema = json.loads((root / 'schemas/agent.schema.json').read_bytes())
    used, entries = set(), []
    for path in sorted((root / 'agents').glob('*/agent.json')):
        agent = json.loads(path.read_bytes())
        validate(agent, schema)
        if agent['id'] != path.parent.name:
            raise ValueError(f"ID differs from directory: {path}")
        for name in [agent['coordinator'], *agent['profiles']]:
            profile = path.parent / agent['runtime'] / (name + '.toml')
            role = tomllib.loads(profile.read_text('utf8'))
            names = {name.casefold(), role['name'].casefold()}
            if names & used or not all(role[k].strip() for k in ('name', 'description', 'developer_instructions')):
                raise ValueError(f"Duplicate or incomplete role: {name}")
            used.update(names)
        for skill in agent['skills']:
            files = [root / folder / skill / 'SKILL.md' for folder in ('skills', 'vendor')]
            existing = [p for p in files if p.is_file()]
            if len(existing) != 1 or 'name: ' + skill not in existing[0].read_text('utf8').splitlines():
                raise ValueError(f"Missing, ambiguous or invalid skill: {skill}")
        entries.append({**agent, 'manifest': path.relative_to(root).as_posix()})
    return json.dumps({'schema_version': 1, 'agents': entries}, ensure_ascii=False, indent=2) + '\n'


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    dst = ROOT / 'catalog.json'
    expected = catalog().encode()
    if parser.parse_args().write:
        dst.write_bytes(expected)
    if not dst.exists() or dst.read_bytes() != expected:
        raise SystemExit('Stale catalog. Run python tools/catalog.py --write')
    print('Catalog verified.')
