import contextlib
import io
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

from tools.build import NAME, build


class InstallerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = build()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'Prueba á'
        self.root.mkdir()
        self.file = self.root / NAME
        self.file.write_bytes(self.data)
        with patch.dict(os.environ, HOME=str(self.root), USERPROFILE=str(self.root),
                        CODEX_HOME=str(self.root / '.codex')):
            self.m = runpy.run_path(str(self.file))
        self.agent = self.m['AGENT']
        self.skills = self.m['SKILLS_HOME']
        self.assertTrue(self.skills.is_relative_to(self.root))
        self.assertTrue(self.agent.is_relative_to(self.root))

    def offline(self, expected=0):
        with patch('sys.argv', [str(self.file), '--sin-internet']), \
             patch('subprocess.run', side_effect=AssertionError('unexpected subprocess')), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(self.m['run'](), expected, output.getvalue())

    def test_macos_wheel_selection(self):
        select = self.m['platform_requirements']
        original = ['pymupdf==2.2', 'networkx==3.7']
        self.assertEqual(select(original, 'darwin', 'x86_64'), ['pymupdf==1.28.2', 'networkx==3.7'])
        self.assertEqual(select(original, 'darwin', 'arm64'), original)
        self.assertEqual(select(original, 'linux', 'x86_64'), original)

    def test_deterministic_build(self):
        self.assertEqual(self.data, build())

    def test_clean_install_and_repeat(self):
        self.offline()
        self.offline()
        self.assertEqual(len(list(self.skills.glob('*/SKILL.md'))), 15)
        self.assertEqual(len(list(self.agent.parent.glob('*.toml'))), 9)
        self.assertEqual(self.agent.read_bytes(), self.m['bundle']()[0])

    def test_existing_v3_backfills_notices_without_moving_skills(self):
        self.offline()
        license_file = self.skills / 'literature-review' / 'LICENSE-K-Dense.md'
        license_file.unlink()
        legacy = self.agent.parent.parent / 'skills' / 'literature-review'
        legacy.parent.mkdir()
        license_file.parent.rename(legacy)
        archive = self.skills / 'venue-templates' / 'assets' / 'elsarticle.zip'
        archive.unlink()
        with patch('sys.argv', [str(self.file), '--comprobar']), \
             patch.dict(self.m['main'].__globals__, ready=lambda: True), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(self.m['run'](), 2)
            self.assertIn('Solo faltan archivos complementarios', output.getvalue())
            self.assertFalse(archive.exists())
        self.offline()
        self.assertTrue((legacy / license_file.name).is_file())
        self.assertTrue(archive.is_file())
        self.assertFalse(license_file.parent.exists())

    def test_customizations_stop_before_writes(self):
        self.offline()
        existing = self.agent.parent / 'einstein-edicion.toml'
        existing.write_bytes(b'# my changes')
        missing = self.agent.parent / 'einstein-critica.toml'
        missing.unlink()
        self.offline(1)
        self.assertEqual(existing.read_bytes(), b'# my changes')
        self.assertFalse(missing.exists())

    def test_article_backfill_is_reversible_and_respects_local_edits(self):
        self.offline()
        report = self.skills / 'lestark-scientific-report'
        script = report / 'scripts/articulo.py'
        guide = report / 'references/articulo.md'
        original = self.agent.read_bytes()
        # Simulate the previous coordinator without duplicating the entire profile.
        previous = original.replace(next(line for line in original.split(b'\\n')
                                          if line.startswith(b'- Para un art')), b'')
        previous = previous.replace(b'\\n\\n- Conserva el estilo', b'\\n- Conserva el estilo')
        self.assertEqual(self.m['KNOWN'][self.m['sha'](previous)], 'v3-0-1')
        self.agent.write_bytes(previous)
        script.unlink()
        guide.unlink()
        self.offline()
        self.assertEqual(self.agent.read_bytes(), original)
        self.assertEqual(self.agent.with_suffix('.toml.v3-0-1.bak').read_bytes(), previous)
        self.assertTrue(guide.is_file() and script.is_file())
        script.write_bytes(b'# user version')
        self.offline(1)
        self.assertEqual(script.read_bytes(), b'# user version')

    def test_unknown_agent_is_protected(self):
        self.agent.parent.mkdir(parents=True)
        self.agent.write_bytes(b'# do not change')
        self.offline(1)
        self.assertFalse(self.skills.exists())
        self.assertEqual(self.agent.read_bytes(), b'# do not change')

    def test_corrupt_payload(self):
        self.m['bundle'].__globals__['PAYLOAD'] = b'AAAA'
        self.offline(1)
        self.assertFalse(self.agent.exists())
        self.assertFalse(self.skills.exists())

    def test_write_failure_rolls_back_new_files(self):
        original = Path.open
        def fail(path, *args, **kwargs):
            if path.name == 'einstein-edicion.toml':
                raise OSError('simulated write failure')
            return original(path, *args, **kwargs)
        with patch.object(Path, 'open', fail):
            self.offline(1)
        self.assertFalse(list(self.agent.parent.glob('*.toml')))
        self.assertFalse(list(self.skills.iterdir()))
