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

    def offline(self, expected=0, flag='--sin-internet'):
        with patch('sys.argv', [str(self.file), flag]), \
             patch('subprocess.run', side_effect=AssertionError('unexpected subprocess')), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(self.m['run'](), expected, output.getvalue())
        return output.getvalue()

    def test_macos_wheel_selection(self):
        select = self.m['platform_requirements']
        original = ['pymupdf==2.2', 'networkx==3.7']
        self.assertEqual(select(original, 'darwin', 'x86_64'), ['pymupdf==1.28.2', 'networkx==3.7'])
        self.assertEqual(select(original, 'darwin', 'arm64'), original)
        self.assertEqual(select(original, 'linux', 'x86_64'), original)

    def test_deterministic_build(self):
        self.assertEqual(self.data, build())

    def test_banner_color_and_terminal_fallbacks(self):
        class Terminal(io.StringIO):
            def __init__(self, encoding, tty):
                super().__init__()
                self._encoding = encoding
                self.tty = tty

            @property
            def encoding(self):
                return self._encoding

            def isatty(self):
                return self.tty

        banner = self.m['print_install_banner']
        plain = Terminal('utf-8', False)
        banner(plain)
        self.assertIn('╭━━━━━━━━━╮', plain.getvalue())
        self.assertNotIn('\x1b[', plain.getvalue())
        legacy = Terminal('ascii', False)
        banner(legacy)
        legacy.getvalue().encode('ascii')
        self.assertIn('Innovation Lab', legacy.getvalue())
        with patch.dict(os.environ, {'TERM': 'xterm'}, clear=True), patch('os.name', 'posix'):
            colored = Terminal('utf-8', True)
            banner(colored)
            self.assertIn('\x1b[96m', colored.getvalue())
            self.assertIn('\x1b[0m', colored.getvalue())
        with patch.dict(os.environ, {'NO_COLOR': '1', 'TERM': 'xterm'}, clear=True):
            no_color = Terminal('utf-8', True)
            banner(no_color)
            self.assertNotIn('\x1b[', no_color.getvalue())

    def test_clean_install_and_repeat(self):
        self.assertIn('Innovation Lab', self.offline())
        self.offline()
        self.assertEqual(len(list(self.skills.glob('*/SKILL.md'))), len(self.m['SKILLS']))
        self.assertEqual(len(list(self.agent.parent.glob('*.toml'))), 1 + len(self.m['PROFILES']))
        self.assertEqual(self.agent.read_bytes(), self.m['bundle']()[0])

    def test_v5_offline_installs_engine(self):
        self.offline()
        scripts = self.skills / 'lestark-manuscript-engine' / 'scripts'
        self.assertTrue((scripts.parent / 'SKILL.md').is_file())
        for script in ('engine.py', 'planning.py', 'refinement.py', 'evaluation.py', 'export.py'):
            self.assertTrue((scripts / script).is_file(), script)
        self.assertEqual(self.m['KNOWN']['e9de56fc4810a91f60a462a35bbfa376d2830e503fabd47598bc59bfc555fb77'], '4.0.0')
        self.offline(flag='--revertir')
        self.assertFalse(scripts.exists())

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
        report = self.skills / 'lestark-scientific-report'
        script = report / 'scripts/articulo.py'
        guide = report / 'references/articulo.md'
        self.agent.parent.mkdir(parents=True)
        previous = b'# simulated 3.0.1'
        self.m['KNOWN'][self.m['sha'](previous)] = 'v3-0-1'
        self.agent.write_bytes(previous)
        self.assertIn('3.0.1', self.offline())
        self.assertEqual(self.agent.read_bytes(), self.m['bundle']()[0])
        self.offline()
        self.assertEqual(self.agent.with_suffix('.toml.v3-0-1.bak').read_bytes(), previous)
        self.assertTrue(guide.is_file() and script.is_file())
        installed = script.read_bytes()
        script.write_bytes(b'# user version')
        self.offline(1)
        self.offline(1, '--revertir')
        self.assertTrue(guide.exists())
        self.assertEqual(script.read_bytes(), b'# user version')
        script.write_bytes(installed)
        self.offline(flag='--revertir')
        self.assertFalse(script.exists())
        self.assertEqual(self.agent.read_bytes(), previous)

    def test_restore_previous_skill_files_and_preserve_unowned_files(self):
        previous = b'# simulated 3.0.1 + HU04'
        original = b'# simulated original resource'
        self.m['KNOWN'][self.m['sha'](previous)] = 'v3-hu04'
        self.agent.parent.mkdir(parents=True)
        self.agent.write_bytes(previous)
        report = self.agent.parent.parent / 'skills/lestark-scientific-report'
        _, groups, _ = self.m['bundle']()
        for rel, body in groups[report.name].items():
            p = report / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(body)
        script = report / 'scripts/articulo.py'
        script.write_bytes(original)
        self.m['V3_FILES'][report.name + '/scripts/articulo.py'] = self.m['sha'](original)
        self.assertIn('3.0.1 + HU04', self.offline())
        self.assertNotEqual(script.read_bytes(), original)
        extra = self.skills / 'literature-review/custom.txt'
        extra.write_bytes(b'private')
        self.offline(flag='--revertir')
        self.assertEqual(self.agent.read_bytes(), previous)
        self.assertEqual(script.read_bytes(), original)
        self.assertEqual(extra.read_bytes(), b'private')
        self.assertTrue((report/'SKILL.md').is_file())
        self.offline(1, '--revertir')

    def test_clean_removal_and_path_injection(self):
        import json
        self.offline()
        marker = self.m['RECEIPT']
        old = marker.read_bytes()
        receipt = json.loads(old)
        receipt['changes']['user/../../evil'] = None
        marker.write_text(json.dumps(receipt), encoding='utf-8')
        self.offline(1, '--revertir')
        self.assertTrue(self.agent.exists())
        marker.write_bytes(old)
        self.offline(flag='--revertir')
        self.assertFalse(self.agent.exists())
        self.assertFalse(any(self.skills.iterdir()))

    def test_update_query_is_opt_in_and_ignores_other_agents_and_drafts(self):
        updates = io.BytesIO(b'[{"tag_name":"einstein-v4.9.0"},'
                             b'{"tag_name":"einstein-v4.10.0"},'
                             b'{"tag_name":"einstein-v9.0.0","draft":true},'
                             b'{"tag_name":"einstein-v7.0.0","prerelease":true},'
                             b'{"tag_name":"other-v10.0.0"}]')
        with patch('urllib.request.urlopen', return_value=updates) as urlopen:
            text = self.offline(flag='--buscar-actualizaciones')
            urlopen.assert_called_once()
            self.assertEqual(urlopen.call_args[0][0].full_url,
                             'https://api.github.com/repos/LeStark/agents/releases?per_page=100')
            self.assertIn('4.10.0', text)
            self.assertNotIn('9.0.0', text)
            self.assertNotIn('7.0.0', text)
            self.assertFalse(self.agent.exists())
            self.offline()
            urlopen.assert_called_once()

    def test_revert_failure_undoes_partial_removal(self):
        self.offline()
        original = Path.unlink

        def fail(path, *args, **kwargs):
            if path == self.agent:
                raise OSError('simulated failure')
            return original(path, *args, **kwargs)

        with patch.object(Path, 'unlink', fail):
            self.offline(1, '--revertir')
        self.assertTrue(self.m['RECEIPT'].exists())
        self.assertEqual(self.m['plan'](*self.m['bundle']()), {})
        self.offline(flag='--revertir')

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
        self.assertFalse(self.skills.exists() and any(self.skills.iterdir()))
