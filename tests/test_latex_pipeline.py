"""LaTeX export integration uses only simulated research and no model calls."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'skills/lestark-manuscript-engine/scripts'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


pipeline = load('latex_pipeline_test', SCRIPTS / 'latex_pipeline.py')
e2e = load('latex_existing_e2e', ROOT / 'tests/test_engine_e2e.py')


class LatexPipelineTests(unittest.TestCase):
    def setUp(self):
        self.fixture = e2e.PipelineTests('test_completed_export_and_tamper')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.f = self.fixture
        self.out = self.f.base / 'latex-bundle'

    def ready(self):
        self.f.draft_and_review()
        self.f.complete('refine', {'manuscript': self.f.paper, 'review_bundle': self.f.bundle})
        validated = self.f.validation(self.f.paper, self.f.bundle)
        self.assertEqual(validated['status'], 'pass', validated['blockers'])
        self.f.complete('validate', validated)
        return validated

    def test_requires_completed_validation_and_never_overwrites(self):
        with self.assertRaisesRegex(ValueError, 'validation checkpoint'):
            pipeline.prepare(self.f.project, self.out)
        self.assertFalse(self.out.exists())
        self.ready()
        manifest = pipeline.prepare(self.f.project, self.out)
        self.assertEqual(manifest['revision_sha256'], pipeline._module('export').digest(self.f.revision))
        self.assertEqual(pipeline.verify_bundle(self.out), manifest)
        with self.assertRaisesRegex(ValueError, 'new output'):
            pipeline.prepare(self.f.project, self.out)

    def test_detects_rehashed_malicious_tex(self):
        self.ready()
        pipeline.prepare(self.f.project, self.out)
        tex = self.out / 'manuscript.tex'
        tex.write_text(r'\\input{/etc/passwd}', encoding='utf-8')
        metadata = self.out / 'provenance.json'
        manifest = json.loads(metadata.read_text('utf-8'))
        manifest['files']['manuscript.tex'] = pipeline._sha(tex.read_bytes())
        metadata.write_bytes(pipeline._json(manifest))
        with self.assertRaisesRegex(ValueError, 'not the escaped'):
            pipeline.verify_bundle(self.out)

    def test_compilation_failure_preserves_bundle_and_no_pdf(self):
        self.ready()
        pipeline.prepare(self.f.project, self.out)
        output = self.f.base / 'final.pdf'
        with patch.object(pipeline, '_sandbox_command', return_value=['bwrap']), \
             patch.object(pipeline.subprocess, 'run', return_value=subprocess.CompletedProcess(['bwrap'], 1, b'not permitted')):
            with self.assertRaisesRegex(RuntimeError, 'source bundle retained'):
                pipeline.compile_sandbox(self.out, output)
        self.assertFalse(output.exists())
        pipeline.verify_bundle(self.out)

    def test_sandbox_command_requires_network_isolation_and_no_shell(self):
        if sys.platform != 'linux' or not Path('/usr/bin/pdflatex').is_file():
            self.skipTest('Linux pdflatex not available')
        with TemporaryDirectory() as td, patch.object(pipeline.shutil, 'which', return_value='/usr/bin/bwrap'):
            args = pipeline._sandbox_command(Path(td), Path(td))
        self.assertIn('--unshare-all', args)
        self.assertIn('-no-shell-escape', args)
        self.assertIn('--ro-bind', args)
        self.assertNotIn('--share-net', args)

    def test_pdf_validation_rejects_missing_text_table_or_figure(self):
        from types import SimpleNamespace
        article = {'titulo': 'Example title', 'resumen': 'Example summary',
                   'cuerpo': [{'tipo': 'texto', 'texto': 'Evidence description'},
                              {'tipo': 'tabla', 'titulo': 'Table one', 'filas': [['Yield', '42']]},
                              {'tipo': 'figura', 'leyenda': 'Figure one'}],
                   'referencias': ['Author 2025']}
        all_text = 'Example title Example summary Evidence description Table one Yield 42 Figure one Author 2025'
        class Page:
            images = [object()]
            def extract_text(self):
                return all_text
        reader = SimpleNamespace(is_encrypted=False, pages=[Page()])
        with patch.dict(sys.modules, {'pypdf': SimpleNamespace(PdfReader=lambda _: reader)}):
            self.assertEqual(pipeline._verify_pdf(Path('fake.pdf'), article), 1)
            Page.images = []
            with self.assertRaisesRegex(ValueError, 'missing figure'):
                pipeline._verify_pdf(Path('fake.pdf'), article)
            Page.images = [object()]
            Page.extract_text = lambda self: 'Example title Example summary'
            with self.assertRaisesRegex(ValueError, 'text or table'):
                pipeline._verify_pdf(Path('fake.pdf'), article)

    @unittest.skipUnless(importlib.util.find_spec('PIL'), 'Pillow needed for fixture')
    def test_latex_bundle_embeds_table_figure_and_sources(self):
        diagram = load('latex_bundle_diagram', SCRIPTS / 'diagram.py')
        assets = self.f.base / 'images'
        assets.mkdir()
        figure = diagram.create(self.f.revision, ['R1','R2'], assets/'chart.png', 'Study coverage')
        writing = deepcopy(self.f.writing)
        paragraph = writing['apartados'][0]
        paragraph['texto'] += ' See Table 1 and Figure 1.'
        paragraph['elementos'] = [
            {'tipo':'tabla', 'ids':['R1','R2'], 'referencia':'Table 1',
             'fuente':'P1; P2', 'titulo':'Table 1. Digestión anaerobia. Source: P1; P2',
             'filas':[['Identifier','Study'],['R1','Example study'],['R2','Example study']]},
            {'tipo':'figura', 'ids':['R1','R2'], 'referencia':'Figure 1', 'fuente':'P1; P2',
             'leyenda':'Figure 1. Cobertura de digestión anaerobia. Source: P1; P2', 'archivo':figure['archivo'],
             'sha256':figure['sha256']}]
        self.f.paper = e2e.planning.compile_draft(self.f.revision, self.f.plan, writing)
        self.f.bundle = self.f.reviews(self.f.paper)
        self.ready()
        manifest = pipeline.prepare(self.f.project, self.out, assets)
        source = (self.out/'manuscript.tex').read_text('utf-8')
        self.assertIn('\\begin{tabular}', source)
        self.assertIn('\\includegraphics', source)
        self.assertIn('Source: P1; P2', source)
        self.assertTrue(any(name.endswith('.png') for name in manifest['files']))
        self.assertEqual(pipeline.verify_bundle(self.out), manifest)
        (assets/'chart.png').write_bytes(b'invalid')
        with self.assertRaises(ValueError):
            pipeline.prepare(self.f.project, self.f.base/'other', assets)

    @unittest.skipUnless(importlib.util.find_spec('reportlab') and importlib.util.find_spec('PIL')
                         and importlib.util.find_spec('pypdf'), 'PDF inspection dependencies unavailable')
    def test_inspects_real_pdf_for_text_tables_and_image(self):
        from reportlab.pdfgen.canvas import Canvas
        from PIL import Image
        image = self.f.base/'figure.png'
        Image.new('RGB', (12, 12), 'red').save(image)
        pdf = self.f.base/'inspection.pdf'
        canvas = Canvas(str(pdf))
        for i, line in enumerate(['Manuscript title', 'Summary text', 'Table 1 studies',
                                  'Reference example', 'Figure 1 coverage']):
            canvas.drawString(40, 800-30*i, line)
        canvas.drawImage(str(image), 40, 550, width=90, height=90)
        canvas.save()
        article = {'titulo':'Manuscript title', 'resumen':'Summary text',
                   'cuerpo':[{'tipo':'tabla', 'titulo':'Table 1 studies',
                              'filas':[['Reference example']]},
                             {'tipo':'figura', 'leyenda':'Figure 1 coverage'}],
                   'referencias':[]}
        self.assertEqual(pipeline._verify_pdf(pdf, article), 1)
        article['cuerpo'][0]['filas'][0][0] = 'fabricated extra cell'
        with self.assertRaisesRegex(ValueError, 'text or table'):
            pipeline._verify_pdf(pdf, article)

    @unittest.skipUnless(__import__('shutil').which('pdflatex') and
                         importlib.util.find_spec('PIL') and importlib.util.find_spec('pypdf'),
                         'pdflatex, Pillow, pypdf needed for synthetic rendering')
    def test_generated_figures_tables_and_citations_compile_synthetic_fixture(self):
        kpse = __import__('shutil').which('kpsewhich')
        if not kpse or any(subprocess.run([kpse, *args], capture_output=True).returncode != 0
                           for args in (('-engine=pdftex', '-format=fmt', 'pdflatex.fmt'),
                                        ('article.cls',))):
            self.skipTest('Installed TeX engine lacks format or article class')
        diagram = load('latex_test_diagram', SCRIPTS / 'diagram.py')
        assets = self.f.base / 'assets'
        assets.mkdir()
        figure = diagram.create(self.f.revision, ['R1', 'R2'], assets/'graphic.png', 'Study coverage')
        writing = deepcopy(self.f.writing)
        paragraph = writing['apartados'][0]
        paragraph['texto'] += ' Table 1 and Figure 1.'
        paragraph['elementos'] = [
            {'tipo':'tabla', 'ids':['R1','R2'], 'referencia':'Table 1',
             'fuente':'P1; P2', 'titulo':'Table 1. Digestión anaerobia. Source: P1; P2',
             'filas':[['Identifier','Study'],['R1','Example study'],['R2','Example study']]},
            {'tipo':'figura', 'ids':['R1','R2'], 'referencia':'Figure 1', 'fuente':'P1; P2',
             'leyenda':'Figure 1. Cobertura de digestión anaerobia. Source: P1; P2', 'archivo':figure['archivo'],
             'sha256':figure['sha256']}]
        self.f.paper = e2e.planning.compile_draft(self.f.revision, self.f.plan, writing)
        self.f.bundle = self.f.reviews(self.f.paper)
        self.ready()
        pipeline.prepare(self.f.project, self.out, assets)
        # This test uses an exclusively synthetic generated fixture in a temporary
        # directory, not the production compilation path or user-controlled TeX.
        for _ in range(2):
            run = subprocess.run([__import__('shutil').which('pdflatex'), '-no-shell-escape',
                                  '-halt-on-error', '-interaction=nonstopmode', 'manuscript.tex'],
                                 cwd=self.out, capture_output=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stdout.decode(errors='replace')[-3000:])
        self.assertGreater(pipeline._verify_pdf(self.out/'manuscript.pdf', self.f.paper), 0)

    def test_real_sandbox_when_available(self):
        if sys.platform != 'linux' or not __import__('shutil').which('bwrap'):
            self.skipTest('Linux bubblewrap unavailable')
        if not Path('/usr/bin/pdflatex').is_file() or not __import__('shutil').which('kpsewhich'):
            self.skipTest('Sandbox TeX compiler unavailable')
        if importlib.util.find_spec('pypdf') is None:
            self.skipTest('pypdf unavailable for PDF verification')
        for args in (('-engine=pdftex', '-format=fmt', 'pdflatex.fmt'), ('article.cls',)):
            check = subprocess.run(['kpsewhich', *args], capture_output=True)
            if check.returncode or not check.stdout.strip():
                self.skipTest('Sandbox TeX distribution incomplete')
        # An externally restricted executor may forbid network namespaces.
        probe = subprocess.run(['bwrap', '--unshare-all', '--ro-bind', '/usr', '/usr',
                                '--ro-bind', '/lib', '/lib', '--ro-bind', '/lib64', '/lib64',
                                '--proc', '/proc', '--dev', '/dev', '/usr/bin/true'],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if probe.returncode:
            self.skipTest('Bubblewrap network isolation is blocked by this executor')
        if importlib.util.find_spec('PIL') is None:
            self.skipTest('Pillow unavailable for figure generation')
        diagram = load('latex_sandbox_diagram', SCRIPTS / 'diagram.py')
        assets = self.f.base / 'sandbox-assets'
        assets.mkdir()
        figure = diagram.create(self.f.revision, ['R1', 'R2'], assets / 'graphic.png', 'Study coverage')
        writing = deepcopy(self.f.writing)
        paragraph = writing['apartados'][0]
        paragraph['texto'] += ' Table 1 and Figure 1.'
        paragraph['elementos'] = [
            {'tipo': 'tabla', 'ids': ['R1', 'R2'], 'referencia': 'Table 1',
             'fuente': 'P1; P2', 'titulo': 'Table 1. Digestión anaerobia. Source: P1; P2',
             'filas': [['Identifier', 'Study'], ['R1', 'Example study'], ['R2', 'Example study']]},
            {'tipo': 'figura', 'ids': ['R1', 'R2'], 'referencia': 'Figure 1',
             'fuente': 'P1; P2', 'leyenda': 'Figure 1. Cobertura de digestión anaerobia. Source: P1; P2',
             'archivo': figure['archivo'], 'sha256': figure['sha256']}]
        self.f.paper = e2e.planning.compile_draft(self.f.revision, self.f.plan, writing)
        self.f.bundle = self.f.reviews(self.f.paper)
        self.ready()
        pipeline.prepare(self.f.project, self.out, assets)
        output = self.f.base / 'result.pdf'
        result = pipeline.compile_sandbox(self.out, output)
        self.assertTrue(output.read_bytes().startswith(b'%PDF-'))
        self.assertEqual(result['sandbox'], 'bubblewrap-linux')
        self.assertGreater(pipeline._verify_pdf(output, self.f.paper), 0)


if __name__ == '__main__':
    unittest.main()
