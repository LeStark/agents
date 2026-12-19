import base64
from copy import deepcopy
from hashlib import sha256
import importlib.util
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    'engine_export', ROOT/'skills/lestark-manuscript-engine/scripts/export.py')
EXPORT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(EXPORT)


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.revision = json.loads((ROOT/'src/evidence/example.json').read_text())
        self.article = {
            'titulo': r'Ficticio: 70% & \\input{secret}',
            'resumen': 'Datos simulados; cobertura de resultados.',
            'claves': ['Datos A_B', 'Prueba'],
            'cuerpo': [
                {'tipo': 'h1', 'texto': 'Introducción'},
                {'tipo': 'texto', 'texto': r'No ejecutar \\write18{comando}. 50% y $100.'},
                {'tipo': 'tabla', 'titulo': 'Ejemplo',
                 'filas': [['A & B', '3%'], [r'\\input{x}', 2]]},
            ],
            'referencias': ['Autor (2024). Ejemplo simulado.'],
            'editorial': {'revision_sha256': EXPORT.digest(self.revision),
                          'cribado': {'estado': 'cerrado declarado'}},
        }
        self.spec = {'id': 'temas', 'title': '<script>alert(1)</script>',
                     'group_by': 'tema', 'ids': ['R1', 'R2', 'R3']}
        self.validation = self.approval()

    def approval(self):
        return {'stage': 'validate', 'status': 'pass', 'blockers': [],
                'revision_sha256': EXPORT.digest(self.revision),
                'manuscript_sha256': EXPORT.digest(self.article)}

    def export(self, **kwargs):
        return EXPORT.export_bundle(self.revision, self.article, self.validation,
                                    self.root/'bundle', **kwargs)

    def verify(self):
        return EXPORT.verify_bundle(self.root/'bundle', self.article,
                                    self.validation, self.revision)

    def test_latex_and_determinism(self):
        manifest = self.export()
        self.assertEqual(self.verify(), manifest)
        source = (self.root/'bundle/manuscript.tex').read_text()
        self.assertIn(r'70\% \& \textbackslash{}', source)
        self.assertNotIn(r'\write18{', source)
        self.assertNotIn(r'\input{', source)
        self.assertIn(r'\begin{tabular}', source)
        self.assertEqual(manifest['latex_compilation'], 'source_only')
        second = EXPORT.export_bundle(self.revision, self.article, self.validation, self.root/'second')
        self.assertEqual(manifest, second)
        self.assertEqual((self.root/'second/manuscript.tex').read_bytes(),
                         (self.root/'bundle/manuscript.tex').read_bytes())
        with self.assertRaises(ValueError):
            self.export()

    def test_tamper_and_extra_files(self):
        self.export()
        path = self.root/'bundle/manuscript.tex'
        path.write_text('bad')
        # Even regenerating hashes cannot excuse changed deterministic content.
        manifest = json.loads((self.root/'bundle/export.json').read_text())
        manifest['files'] = list(EXPORT.verified_inventory(self.root/'bundle').values())
        (self.root/'bundle/export.json').write_text(json.dumps(manifest))
        with self.assertRaises(ValueError):
            self.verify()

    def test_unexpected_files(self):
        self.export()
        (self.root/'bundle/secret.txt').write_text('unexpected')
        with self.assertRaises(ValueError):
            self.verify()

    def test_validation_is_bound(self):
        for key, val in [('status','blocked'), ('blockers',['critical']),
                         ('manuscript_sha256','a'*64), ('revision_sha256','a'*64)]:
            with self.subTest(key=key):
                candidate = dict(self.validation, **{key:val})
                with self.assertRaises(ValueError):
                    EXPORT.export_bundle(self.revision, self.article, candidate, self.root/'out')
        self.assertFalse((self.root/'out').exists())
        with self.assertRaises(ValueError):
            EXPORT.export_bundle(dict(self.revision,titulo='changed'), self.article,
                                 self.validation,self.root/'out')

    def test_figure_counts_not_effects(self):
        manifest = self.export(figure_specs=[self.spec])
        data = json.loads((self.root/'bundle/figures/evidence-temas.json').read_text())
        rows = {r['label']: r for r in data['categories']}
        self.assertEqual(rows['Pantalla']['count'], 1)
        self.assertEqual(rows['Pantalla']['evidence_ids'], ['R1','R2'])
        svg = (self.root/'bundle/figures/evidence-temas.svg').read_text()
        ET.fromstring(svg)
        self.assertNotIn('<script>', svg)
        self.assertIn('&lt;script&gt;', svg)
        self.assertIn('SIMULATED', svg)
        self.assertEqual(self.verify(), manifest)

    def test_figure_rejects_unknown_and_unsafe_specs(self):
        for spec in [dict(self.spec,ids=['not evidence']),dict(self.spec,ids=['R1','R1']),
                     dict(self.spec,id='../secret'),dict(self.spec,group_by='resultado'),
                     dict(self.spec,number=99)]:
            with self.subTest(spec=spec):
                with self.assertRaises(ValueError):
                    self.export(figure_specs=[spec])
                self.assertFalse((self.root/'bundle').exists())

    def test_referenced_figures_are_bound(self):
        png = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j0xkAAAAASUVORK5CYII=')
        (self.root/'source.png').write_bytes(png)
        block = {'tipo':'figura','archivo':'source.png','leyenda':'Figura simulada',
                 'sha256':sha256(png).hexdigest()}
        self.article['cuerpo'].append(block)
        self.validation = self.approval()
        manifest = self.export(assets_root=self.root)
        self.assertIn('figures/author-004.png', [f['path'] for f in manifest['files']])
        self.assertIn(r'\includegraphics[width=\linewidth]{figures/author-004.png}',
                      (self.root/'bundle/manuscript.tex').read_text())
        self.verify()
        block['sha256'] = '0'*64
        with self.assertRaises(ValueError):
            EXPORT.export_bundle(self.revision,self.article,self.approval(),self.root/'new',
                                 assets_root=self.root)
        block['archivo'] = '../source.png'
        with self.assertRaises(ValueError):
            EXPORT.export_bundle(self.revision,self.article,self.approval(),self.root/'new',
                                 assets_root=self.root)

    def test_symlink_refused(self):
        (self.root/'secret.txt').write_text('secret')
        try:
            (self.root/'link.png').symlink_to(self.root/'secret.txt')
        except OSError:
            self.skipTest('Symlinks not available')
        self.article['cuerpo'].append({'tipo':'figura','archivo':'link.png','leyenda':'Unsafe',
                                       'sha256': '0'*64})
        self.validation = self.approval()
        with self.assertRaises(ValueError):
            self.export(assets_root=self.root)

    def rehash_office(self):
        bundle = self.root/'bundle'
        metadata = json.loads((bundle/'formato.json').read_text())
        for key in metadata['salidas']:
            metadata['salidas'][key] = sha256((bundle/key).read_bytes()).hexdigest()
        (bundle/'formato.json').write_text(json.dumps(metadata))
        artifact = json.loads((bundle/'export.json').read_text())
        artifact['files'] = list(EXPORT.verified_inventory(bundle).values())
        (bundle/'export.json').write_text(json.dumps(artifact))

    @unittest.skipUnless(importlib.util.find_spec('docx'), 'Existing Word renderer unavailable')
    def test_word_injection_even_if_rehashed(self):
        self.export(formats=['docx'])
        from docx import Document
        path = self.root/'bundle/Articulo.docx'
        doc = Document(path)
        doc.add_paragraph('Injected, unreviewed manuscript claim')
        doc.save(path)
        self.rehash_office()
        with self.assertRaises(ValueError):
            self.verify()

    @unittest.skipUnless(importlib.util.find_spec('pypdf') and importlib.util.find_spec('docx')
                         and (shutil.which('soffice') or shutil.which('libreoffice')),
                         'PDF conversion dependencies unavailable')
    def test_pdf_reopen_and_reject_blank_rehashed_pdf(self):
        self.export(formats=['pdf'])
        self.verify()
        from pypdf import PdfWriter
        writer = PdfWriter()
        writer.add_blank_page(612, 792)
        with (self.root/'bundle/Articulo.pdf').open('wb') as stream:
            writer.write(stream)
        self.rehash_office()
        with self.assertRaises(ValueError):
            self.verify()

    @unittest.skipUnless(importlib.util.find_spec('docx'), 'Existing Word renderer unavailable')
    def test_docx_adapter(self):
        manifest = self.export(formats=['docx','latex'])
        self.assertIn('Articulo.docx', [f['path'] for f in manifest['files']])
        self.assertEqual(self.verify(), manifest)
        self.assertFalse((self.root/'bundle/Articulo.pdf').exists())


if __name__ == '__main__':
    unittest.main()
