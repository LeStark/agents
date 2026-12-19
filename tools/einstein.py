"""Resolve the Einstein release from an explicit file inventory."""
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]
AGENT = ROOT / 'agents/einstein'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def profile(path):
    """Serialize readable source TOML to the original portable wire format."""
    role = tomllib.loads(path.read_text('utf-8'))
    return ''.join(f'{key} = {json.dumps(v, ensure_ascii=False)}\n'
                   for key, v in role.items()).encode()


def resolve():
    agent = json.loads((AGENT / 'agent.json').read_bytes())
    modes = json.loads((AGENT / 'render-modes.json').read_bytes())
    expected = json.loads((AGENT / 'sources.lock.json').read_bytes())['files']
    data = {'agent.toml': profile(AGENT / 'codex' / (agent['coordinator'] + '.toml'))}
    for slug in agent['profiles']:
        data['team/' + slug + '.toml'] = profile(AGENT / 'codex' / (slug + '.toml'))
    for name in expected:
        rel = PurePosixPath(name)
        if rel.is_absolute() or '..' in rel.parts or ':' in name or '\\' in name:
            raise ValueError(f'Unsafe inventory path: {name}')
        if name in data:
            continue
        skill = rel.parts[0]
        if skill not in agent['skills']:
            raise ValueError(f'Unknown path: {name}')
        resource = '/'.join(rel.parts[1:])
        if skill in modes and resource == 'scripts/crear.py':
            shared = (ROOT / 'src/evidence/render.py').read_bytes()
            data[name] = shared.replace(b'__MODE__', modes[skill].encode())
        elif skill in modes and resource == 'assets/ejemplo.json':
            data[name] = (ROOT / 'src/evidence/example.json').read_bytes()
        else:
            folder = ROOT / ('skills' if skill.startswith('lestark-') else 'vendor') / skill
            path = folder / resource
            if not path.resolve().is_relative_to(folder.resolve()) or path.is_symlink():
                raise ValueError(f'Unexpected resource: {name}')
            data[name] = path.read_bytes()
    if set(data) != set(expected):
        raise ValueError('Unexpected inventory entries')
    for name, content in data.items():
        if sha(content) != expected[name]:
            raise ValueError(f'Unreviewed source change: {name}')
    return data


if __name__ == '__main__':
    print(f'Verified {len(resolve())} packaged files.')
