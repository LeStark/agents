"""Isolated template tests. Run with the installed scientific dependencies."""
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

try:
    from docx import Document
    from docx.shared import Inches, Pt
except ModuleNotFoundError:
    Document = None


@unittest.skipUnless(Document, 'Run with python-docx in the installer smoke test')
class ArticleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import os
        location = Path(__file__).resolve().parents[1] / 'skills/lestark-scientific-report/scripts/articulo.py'
        spec = importlib.util.spec_from_file_location('articulo', os.getenv('TEST_ARTICLE_SCRIPT', location))
        cls.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.module)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.src = self.base / 'artículo.json'
        self.template = self.base / 'revista.docx'
        self.data = dict(titulo='Ensayo ficticio', resumen='Síntesis de prueba.',
                         claves=['proyecto', 'maqueta'],
                         cuerpo=[dict(tipo='h1', texto='Método'), 'Valor de prueba 0,3 ± 0,1 (A, 2020).',
                                 dict(tipo='tabla', titulo='Tabla 1', filas=[['A'], ['0,3 ± 0,1']])],
                         referencias=['A (2020). Ficción. https://example.org/1'])
        self.target = self.base / 'destino'
        self.mock = patch.object(self.module, 'to_pdf')
        self.convert = self.mock.start()
        self.addCleanup(self.mock.stop)

    def render(self, template=None, dest=None):
        self.src.write_text(json.dumps(self.data), encoding='utf-8')
        return self.module.render(self.src, dest or self.target, template, pdf=False)

    def test_default(self):
        self.data.update(highlights=['Uno.', 'Dos.', 'Tres.'], contribuciones='Muestra confirmada.')
        meta = self.render()
        self.assertEqual(meta['origen'], 'predeterminada')
        article = self.target / 'Articulo.docx'
        d = Document(article)
        self.assertEqual(d.sections[0].page_width, Inches(8.5))
        self.assertEqual(d.sections[0].left_margin, Inches(1))
        self.assertIn('w:restart="continuous"', d.sections[0]._sectPr.xml)
        self.assertEqual(d.paragraphs[0].style.font.size, Pt(14))
        self.assertEqual(d.styles['Einstein texto'].paragraph_format.line_spacing, 2)
        self.assertEqual(d.styles['Einstein texto'].font.name, 'Times New Roman')
        self.assertEqual(d.styles['Einstein texto'].font.size, Pt(12))
        texts = [p.text for p in d.paragraphs]
        self.assertIn('Resumen', texts)
        self.assertIn('1. Método', texts)
        self.assertIn(self.data['referencias'][0], texts)
        self.assertEqual(d.tables[0].cell(1,0).text, '0,3 ± 0,1')
        self.assertNotIn('Muestra confirmada.', texts)
        self.assertEqual(set(meta['salidas']), {'Articulo.docx','Highlights.docx','Author Statement.docx'})
        self.assertEqual(json.loads((self.target/'formato.json').read_bytes()), meta)

    def test_custom_then_default(self):
        template = Document()
        template.sections[0].left_margin = Inches(1.75)
        template.add_paragraph('IGNORE SAMPLE')
        template.add_paragraph('{{titulo}}', 'Title').runs[0].font.size = Pt(23)
        for name in ['claves', 'resumen', 'cuerpo', 'referencias']:
            template.add_paragraph('{{' + name + '}}')
        template.styles['Normal'].font.name = 'Arial'
        template.save(self.template)
        before = self.template.read_bytes()
        meta = self.render(self.template)
        self.assertEqual(meta['sha256'], sha256(before).hexdigest())
        self.assertEqual(before, self.template.read_bytes())
        doc = Document(self.target/'Articulo.docx')
        self.assertEqual(doc.sections[0].left_margin, Inches(1.75))
        self.assertEqual(doc.paragraphs[0].runs[0].font.size, Pt(23))
        self.assertEqual(doc.styles['Normal'].font.name, 'Arial')
        self.assertIn('Palabras clave', doc.paragraphs[1].text)
        with zipfile.ZipFile(self.target/'Articulo.docx') as z:
            xml = z.read('word/document.xml')
            for value in (b'IGNORE SAMPLE', b'{{', b'lnNumType'):
                self.assertNotIn(value, xml)
        self.assertEqual(self.render(dest=self.base/'next')['origen'], 'predeterminada')

    def test_sample_only(self):
        template = Document()
        template.add_paragraph('Sample Title').runs[0].font.size = Pt(19)
        template.save(self.template)
        self.data.update(muestras={'titulo':1}, estilos={'texto':'Quote'})
        self.render(self.template)
        d = Document(self.target/'Articulo.docx')
        self.assertEqual(d.paragraphs[0].runs[0].font.size, Pt(19))
        self.assertIn('Quote', [p.style.name for p in d.paragraphs])

    def test_fail_closed(self):
        self.template.write_bytes(b'not a docx')
        with self.assertRaisesRegex(ValueError, '--predeterminada'):
            self.render(self.template)
        self.assertFalse(self.target.exists())
        d = Document()
        d.add_paragraph('{{titulo}}')
        d.add_paragraph('{{cuerpo}}')
        d.save(self.template)
        with self.assertRaisesRegex(ValueError, 'resumen'):
            self.render(self.template)
        self.assertFalse(self.target.exists())

    def test_limits_are_scoped(self):
        self.data['claves'] = ['x']*7
        self.data['limites_revista'] = {'claves': 4}
        with self.assertRaisesRegex(ValueError, 'seis'):
            self.render()
        Document().save(self.template)
        self.assertIn('claves', self.render(self.template)['conflictos_revista'][0])

    def test_validate_the_pdf_sibling_not_the_word_file(self):
        from reportlab.pdfgen import canvas
        def convert(docx):
            out = canvas.Canvas(str(docx.with_suffix('.pdf')))
            out.drawString(50, 700, 'Synthetic manuscript')
            out.showPage()
            out.drawString(50, 700, 'Synthetic bibliography')
            out.save()
        self.src.write_text(json.dumps(self.data), encoding='utf-8')
        self.convert.side_effect = convert
        result = self.module.render(self.src, self.target)
        self.assertEqual(result['conteos']['paginas_pdf'], 2)
        self.assertIn('Articulo.pdf', result['salidas'])
        self.assertIn('Articulo.docx', result['salidas'])

    def test_failed_conversion_does_not_publish_half_output(self):
        self.src.write_text(json.dumps(self.data), encoding='utf-8')
        self.convert.side_effect = ValueError('conversion')
        with self.assertRaisesRegex(ValueError, 'conversion'):
            self.module.render(self.src, self.target)
        self.assertFalse(self.target.exists())

    def test_protect_existing_directory(self):
        self.render()
        with self.assertRaisesRegex(ValueError, 'nueva'):
            self.render()


if __name__ == '__main__':
    unittest.main()
