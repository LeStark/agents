"""Run the built distribution as an isolated user. Downloads packages, never calls a model."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from build import AGENT, NAME, ROOT
from einstein import sha

if __name__ == '__main__':
    asset = ROOT / 'dist' / NAME
    expected = (AGENT / 'SHA256SUMS').read_bytes()
    if (asset.parent / 'SHA256SUMS').read_bytes() != expected or sha(asset.read_bytes()) != expected.decode().split()[0]:
        raise SystemExit('Unexpected build digest. Review the change before release.')
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        env = dict(os.environ, HOME=tmp, USERPROFILE=tmp, CODEX_HOME=str(base / '.codex'),
                   MPLBACKEND='Agg', PYTHONUTF8='1')
        for args in [[], ['--comprobar'], ['--demo', str(base / 'demo')]]:
            subprocess.run([sys.executable, str(asset), *args], env=env, check=True, cwd=tmp)
        py = base / '.codex/lestark-einstein' / f'python-{sys.version_info.major}.{sys.version_info.minor}'
        py /= 'Scripts/python.exe' if os.name == 'nt' else 'bin/python'
        subprocess.run([str(py), str(ROOT / 'tools/check_demo.py'), str(base / 'demo')],
                       cwd=tmp, env=env, check=True)
        article = base / '.agents/skills/lestark-scientific-report/scripts/articulo.py'
        subprocess.run([str(py), str(ROOT / 'tests/test_article.py'), '-v'],
                       cwd=tmp, env=dict(env, TEST_ARTICLE_SCRIPT=str(article)), check=True)
