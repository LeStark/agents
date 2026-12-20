"""Build the Einstein installer entirely offline from reviewed inputs."""
import ast
import base64
import io
import json
import re
import zipfile

if __package__:
    from .einstein import ROOT, AGENT, resolve, sha
else:
    from einstein import ROOT, AGENT, resolve, sha

NAME = 'Instalar-Lestark-Einstein-V5.0.1.py'


def build():
    manifest = json.loads((AGENT / 'agent.json').read_bytes())
    requirements = (AGENT / 'requirements.txt').read_text('utf8').splitlines()
    if not all(re.fullmatch(r'[\w.-]+==[\d.]+', r) for r in requirements):
        raise ValueError('Pin each direct Python dependency')
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as archive:
        for key, data in sorted(resolve().items()):
            info = zipfile.ZipInfo(key, (2026, 12, 15, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_STORED if key.endswith('.zip') else zipfile.ZIP_BZIP2
            archive.writestr(info, data)
    payload = stream.getvalue()
    text = (AGENT / 'installer.py.in').read_text('utf8')
    for marker, value in {
        '__VERSION__': repr(manifest['version']),
        '__SKILLS__': repr(tuple(manifest['skills'])),
        '__PROFILES__': repr(tuple(manifest['profiles'])),
        '__DEPS__': repr(requirements),
        '__DIGEST__': sha(payload),
        '__PAYLOAD__': base64.encodebytes(payload).decode('ascii').rstrip(),
    }.items():
        if text.count(marker) != 1:
            raise ValueError(f'Bad template marker {marker}')
        text = text.replace(marker, value)
    ast.parse(text)
    return text.encode('utf-8')


if __name__ == '__main__':
    path = ROOT / 'dist' / NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    data = build()
    path.write_bytes(data)
    line = f'{sha(data)}  {NAME}\n'
    (path.parent / 'SHA256SUMS').write_bytes(line.encode('ascii'))
    print(line, end='')
