"""PDF verification accepts real float reading order without losing content."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest


@unittest.skipUnless(all(importlib.util.find_spec(name) for name in
                         ('reportlab', 'PIL', 'pypdf')), 'PDF dependencies unavailable')
class LatexFloatVerificationTests(unittest.TestCase):
    def test_float_between_paragraph_fragments_and_missing_text(self):
        from PIL import Image
        from reportlab.pdfgen.canvas import Canvas
        path = Path(__file__).resolve().parents[1] / 'skills/lestark-manuscript-engine/scripts/latex_pipeline.py'
        spec = importlib.util.spec_from_file_location('latex_float_pipeline', path)
        pipeline = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pipeline)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            image = root / 'figure.png'
            Image.new('RGB', (10, 10), 'red').save(image)
            pdf = root / 'article.pdf'
            canvas = Canvas(str(pdf))
            canvas.drawString(40, 800, 'Manuscript title')
            canvas.drawString(40, 760, 'The studies confirm the evidence reported by')
            canvas.drawString(300, 30, '1')
            canvas.showPage()
            canvas.drawString(40, 800, 'Figure 1: Study coverage')
            canvas.drawImage(str(image), 40, 650, width=80, height=80)
            canvas.drawString(40, 600, 'the research team in the published review.')
            canvas.save()
            paragraph = ('The studies confirm the evidence reported by the research team '
                         'in the published review.')
            article = {'titulo': 'Manuscript title', 'resumen': '',
                       'cuerpo': [paragraph, {'tipo': 'figura', 'leyenda': 'Study coverage'}],
                       'referencias': []}
            self.assertEqual(pipeline._verify_pdf(pdf, article), 2)
            article['cuerpo'][0] = paragraph.replace('research team', 'external research team')
            with self.assertRaisesRegex(ValueError, 'text or table'):
                pipeline._verify_pdf(pdf, article)
            article['cuerpo'][0] = paragraph
            article['cuerpo'][1]['leyenda'] = 'Study coverage with missing information'
            with self.assertRaisesRegex(ValueError, 'text or table'):
                pipeline._verify_pdf(pdf, article)

    def test_table_between_paragraph_fragments_rejects_missing_cell(self):
        from reportlab.pdfgen.canvas import Canvas
        path = Path(__file__).resolve().parents[1] / 'skills/lestark-manuscript-engine/scripts/latex_pipeline.py'
        spec = importlib.util.spec_from_file_location('latex_table_pipeline', path)
        pipeline = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pipeline)
        with TemporaryDirectory() as tmp:
            pdf = Path(tmp) / 'article.pdf'
            canvas = Canvas(str(pdf))
            for i, line in enumerate(['Manuscript title', 'The evidence comes from',
                                      'Table 1: Study overview', 'Identifier Study',
                                      'R1 Example study', 'the published review.']):
                canvas.drawString(40, 800 - i * 30, line)
            canvas.save()
            table = {'tipo': 'tabla', 'titulo': 'Study overview',
                     'filas': [['Identifier', 'Study'], ['R1', 'Example study']]}
            article = {'titulo': 'Manuscript title', 'resumen': '',
                       'cuerpo': ['The evidence comes from the published review.', table],
                       'referencias': []}
            self.assertEqual(pipeline._verify_pdf(pdf, article), 1)
            table['filas'][1][1] = 'Missing study'
            with self.assertRaisesRegex(ValueError, 'text or table'):
                pipeline._verify_pdf(pdf, article)
