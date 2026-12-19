"""Offline review and editing regressions with a synthetic evidence fixture."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / 'src/evidence/example.json'


def load(skill, filename):
    p = ROOT / 'skills' / ('lestark-' + skill) / 'scripts' / (filename + '.py')
    spec = importlib.util.spec_from_file_location(filename, p)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


mapping = load('scientific-storytelling', 'mapa')
draft = load('review-article', 'manuscrito')
editor = load('journal-editor', 'dictamen')


class EditorialTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(SAMPLE.read_bytes())
        self.data['pendientes'] = 0
        self.data['tesis'] = 'Solo se midió el tiempo de uno de los dos formatos.'
        self.mapping = mapping.build(self.data)
        self.writing = dict(resumen='Valor simulado de −2,4 ± 0,5 mg/L durante 3 días.',
                            abstract='Simulated value of -2.4 ± 0.5 mg/L over 3 days.',
                            apartados=self.mapping['apartados'])
        self.article = draft.build(self.mapping, self.writing)

    def reports(self):
        return {role: dict(rol=role, evaluador=role + '-agent', modo='subagente',
                           manuscrito_sha256=editor.digest(self.article),
                           conclusion='Revisión ficticia', objeciones=[])
                for role in ('metodo', 'estilo')}

    def test_groups_and_overlap(self):
        self.assertEqual(self.mapping['solapes'], {'E1': ['P1', 'P2']})
        self.assertEqual(len(self.mapping['temas']), 3)
        self.assertEqual(self.mapping['n_estudios'], 3)
        self.assertEqual(self.mapping['n_publicaciones'], 4)
        self.assertEqual(self.article['referencias'][0], self.data['fuentes']['P1']['referencia'])
        self.assertIn('SIMULADO', self.article['titulo'])
        self.assertEqual(len(self.article['editorial']['afirmaciones']), 3)

    def test_unknown_evidence_or_duplicate_result(self):
        self.data['secciones'][1]['ids'] = ['R404']
        with self.assertRaises(ValueError):
            mapping.build(self.data)
        self.data['resultados'].append(self.data['resultados'][0])
        with self.assertRaisesRegex(ValueError, 'duplicado'):
            mapping.build(self.data)

    def test_screening_and_incomplete_claims(self):
        self.data['cribado'].append({'estado': 'Pendiente'})
        with self.assertRaises(ValueError):
            mapping.build(self.data)
        self.data['pendientes'] = 7
        self.writing['tipo_revision'] = 'sistemática'
        article = draft.build(mapping.build(self.data), self.writing)
        self.assertEqual(editor.assess(self.data, article)['decision'], 'revision_mayor')

    def test_missing_claims(self):
        self.writing['apartados'][0]['ids'] = ['unknown']
        with self.assertRaises(ValueError):
            draft.build(self.mapping, self.writing)

    def test_bilingual_change_and_citation_fabrication(self):
        checked = editor.assess(self.data, self.article)
        self.assertFalse(checked['bloqueos'])
        self.assertEqual(checked['decision'], 'revision_menor')
        for alteration in ('+2.4 ± 0.5 mg/L', '-2.4 ± 0.5 mg/kg', '-2.4 mg/L'):
            other = deepcopy(self.article)
            other['cuerpo'][1]['texto'] = alteration + ' over 3 days.'
            self.assertIn('Resumen', ' '.join(editor.assess(self.data, other)['bloqueos']))
        self.article['referencias'][0] += ' invented DOI'
        self.assertIn('inventada', ' '.join(editor.assess(self.data, self.article)['bloqueos']))

    def test_comparator_change_and_old_reviews(self):
        previous = deepcopy(self.article)
        reports = self.reports()
        self.article['editorial']['afirmaciones'][0]['comparador'] = 'control distinto'
        self.article['resumen'] = 'Modificado a 9 mg/L.'
        audit = editor.assess(self.data, self.article, reports, previous)
        text = ' '.join(audit['bloqueos'])
        self.assertIn('comparador', text)
        self.assertIn('otra versión', text)
        self.assertIn('cuantitativo', text)

    def test_reviewer_objection_requires_evidence(self):
        reports = self.reports()
        reports['metodo']['objeciones'] = [dict(id='M1', gravedad='mayor', ubicacion='tabla',
                                               evidencia='sin base', correccion='aclarar')]
        decision = dict(id='M1', accion='corregida', justificacion='Se comprobó la fuente.',
                        manuscrito_sha256=editor.digest(self.article))
        result = editor.assess(self.data, self.article, reports, responses=[decision])
        self.assertEqual(result['decision'], 'revision_mayor')
        decision['prueba'] = 'tabla corregida'
        result = editor.assess(self.data, self.article, reports, responses=[decision])
        self.assertTrue(result['objeciones'][0]['resuelta'])
        self.assertNotEqual(result['decision'], 'lectura_humana')  # simulated
        reports['metodo']['modo'] = 'secuencial'
        result = editor.assess(self.data, self.article, reports)
        self.assertIn('secuenciales', ' '.join(result['pendientes']))

    def test_no_auto_writing_for_unmarked_evidence(self):
        unmarked = deepcopy(self.mapping)
        unmarked['simulado'] = False
        with self.assertRaisesRegex(ValueError, 'redaccion'):
            draft.build(unmarked)

    def test_cli_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            m, paper, check = [Path(tmp)/name for name in ('mapa.json', 'paper.json', 'check.json')]
            for module, args, expected in ((mapping, [SAMPLE, m], 0), (draft, [m, paper], 0),
                                           (editor, [SAMPLE, paper, check, '--estricto'], 1)):
                run = subprocess.run([sys.executable, '-I', module.__file__, *args],
                                     cwd=tmp, capture_output=True, timeout=20)
                self.assertEqual(run.returncode, expected, run.stderr)
            self.assertEqual(json.loads(check.read_bytes())['decision'], 'revision_menor')
            if importlib.util.find_spec('docx'):
                renderer = load('scientific-report', 'articulo')
                metadata = renderer.render(paper, Path(tmp)/'word', pdf=False)
                self.assertIn('Articulo.docx', metadata['salidas'])


if __name__ == '__main__':
    unittest.main()
