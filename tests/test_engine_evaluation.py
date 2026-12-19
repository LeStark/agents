"""Fictional, offline tests for citation metrics and editorial/paired comparison gates."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load(skill, module):
    path = ROOT / 'skills' / ('lestark-' + skill) / 'scripts' / (module + '.py')
    spec = importlib.util.spec_from_file_location(module, path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


evaluation = load('manuscript-engine', 'evaluation')
mapa = load('scientific-storytelling', 'mapa')
manuscrito = load('review-article', 'manuscrito')


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.revision = json.loads((ROOT / 'src/evidence/example.json').read_bytes())
        self.revision.update(pendientes=0, tesis='Alcance de las comparaciones de ejemplo.')
        self.map = mapa.build(self.revision)
        self.writing = dict(resumen='Comparación simulada limitada a los datos.',
                            abstract='Simulated comparison limited to the data.', apartados=self.map['apartados'])
        self.before = manuscrito.build(self.map, self.writing)
        self.writing['resumen'] = 'Comparación simulada limitada por diferencias de medición.'
        self.writing['abstract'] = 'Simulated comparison limited by measurement differences.'
        self.after = manuscrito.build(self.map, self.writing)
        self.approved = {'revision_sha256': evaluation.digest(self.revision),
                         'ids': sorted(self.revision['fuentes']), 'required_ids': ['P1']}

    def rubric(self, summary=1):
        scores = dict.fromkeys(evaluation.DOMAINS, 1)
        scores['resumen'] = summary
        return {'puntuaciones': scores, 'ubicaciones': dict.fromkeys(evaluation.DOMAINS, 'Ejemplo: párrafo simulado'),
                'defectos_criticos': []}

    def reviews(self, article):
        return {role: dict(rol=role, evaluador=role + '-fixture', modo='subagente',
                           manuscrito_sha256=evaluation.digest(article), conclusion='Dictamen de prueba simulado',
                           objeciones=[], **self.rubric(2)) for role in ('metodo', 'estilo')}

    def comparison(self):
        pairs = []
        for reviewer in ('ciego-fixture-1', 'ciego-fixture-2'):
            packet, key = evaluation.prepare_blind_pair(self.revision, self.before, self.after, reviewer, seed='test')
            ratings = {'evaluador': reviewer, 'modo': 'subagente', 'packet_sha256': evaluation.digest(packet),
                       'reconocida': False, 'ratings': {label: self.rubric(1 if name == 'baseline' else 2)
                                                       for label, name in key['labels'].items()}}
            pairs.append({'key': key, 'ratings': ratings})
        return {'pairs': pairs}

    def validate(self, article=None, **kwargs):
        article = self.before if article is None else article
        return evaluation.validate(self.revision, article, kwargs.pop('reviews', self.reviews(article)),
                                   kwargs.pop('approved', self.approved), **kwargs)

    def test_citation_metrics(self):
        metrics = evaluation.citation_metrics(self.revision, self.before, self.approved)
        self.assertEqual((metrics['precision'], metrics['recall'], metrics['f1']), (1, 1, 1))
        updated = deepcopy(self.before)
        updated['editorial']['ids_referencias'] = ['P1', 'P404']
        metrics = evaluation.citation_metrics(self.revision, updated, self.approved)
        self.assertEqual(metrics['precision'], .5)
        self.assertEqual(metrics['recall'], .25)
        self.assertAlmostEqual(metrics['f1'], 1/3)
        self.assertEqual(metrics['outside_approved'], ['P404'])

    def test_approved_ref_integrity_and_required(self):
        bad = dict(self.approved, revision_sha256='wrong')
        self.assertEqual(self.validate(approved=bad)['status'], 'blocked')
        bad = dict(self.approved, ids=['P1', 'P1'])
        self.assertEqual(self.validate(approved=bad)['status'], 'blocked')
        bad = dict(self.approved, ids=['P1'])
        self.assertIn('fuera', ' '.join(self.validate(approved=bad)['blockers']))
        changed = deepcopy(self.before)
        changed['editorial']['ids_referencias'].remove('P1')
        self.assertEqual(evaluation.citation_metrics(self.revision, changed, self.approved)['missing_required'], ['P1'])

    def test_simulated_valid_and_hashes(self):
        audit = self.validate(baseline=self.before)
        self.assertEqual(audit['status'], 'pass', audit)
        self.assertTrue(audit['simulation_only'])
        self.assertEqual(audit['revision_sha256'], evaluation.digest(self.revision))
        self.assertEqual(audit['inputs']['approved_reference_set'], self.approved)
        self.assertEqual(audit['dictamen']['decision'], 'revision_menor')

    def test_stale_review_defect_and_rubric_error(self):
        bad = self.reviews(self.before)
        bad['estilo']['puntuaciones']['evidencia'] = True
        self.assertEqual(self.validate(reviews=bad)['status'], 'blocked')
        bad = self.reviews(self.before)
        bad['estilo']['puntuaciones']['evidencia'] = 0
        self.assertEqual(self.validate(reviews=bad)['status'], 'blocked')
        bad = self.reviews(self.before)
        bad['metodo']['objeciones'] = [dict(id='m1', gravedad='mayor', ubicacion='tabla de prueba',
                                            evidencia='prueba ficticia', correccion='verificar')]
        self.assertIn('Objeción', ' '.join(self.validate(reviews=bad)['blockers']))
        self.assertEqual(self.validate(self.after, reviews=self.reviews(self.before))['status'], 'blocked')
        bad = self.reviews(self.before)
        bad['estilo']['evaluador'] = bad['metodo']['evaluador'].upper()
        self.assertEqual(self.validate(reviews=bad)['status'], 'blocked')
        bad = self.reviews(self.before)
        bad['metodo']['modo'] = 'secuencial'
        self.assertEqual(self.validate(reviews=bad)['status'], 'blocked')

    def test_blind_packet_and_success(self):
        packet, key = evaluation.prepare_blind_pair(self.revision, self.before, self.after, 'fixture', seed=123)
        self.assertEqual((packet, key), evaluation.prepare_blind_pair(self.revision, self.before, self.after, 'fixture', seed=123))
        self.assertNotIn('labels', packet)
        self.assertNotIn('editorial', packet['phase_two']['manuscripts']['A'])
        self.assertNotIn('secciones', packet['phase_two']['evidence'])
        self.assertNotIn('titulo', packet['phase_one']['abstracts'])
        result = self.validate(self.after, baseline=self.before, comparison=self.comparison())
        self.assertEqual(result['status'], 'pass', result)
        self.assertTrue(result['comparison']['recommended'])

    def test_changed_draft_requires_blind_comparison(self):
        result = self.validate(self.after, baseline=self.before)
        self.assertEqual(result['status'], 'blocked')
        self.assertIn('ciega', ' '.join(result['blockers']))

    def test_blind_regression_critical_unblinded_and_tampered(self):
        for error in ('regression', 'tie', 'defect', 'recognized', 'hash', 'duplicate', 'single'):
            with self.subTest(error=error):
                compare = self.comparison()
                pair = compare['pairs'][0]
                label = next(k for k,v in pair['key']['labels'].items() if v == 'candidate')
                reached = pair['ratings']['ratings'][label]
                if error == 'regression':
                    reached['puntuaciones']['evidencia'] = 0
                elif error == 'tie':
                    reached['puntuaciones']['resumen'] = 1
                elif error == 'defect':
                    reached['defectos_criticos'] = ['Defecto simulado']
                elif error == 'recognized':
                    pair['ratings']['reconocida'] = True
                elif error == 'hash':
                    pair['ratings']['packet_sha256'] = 'tampered'
                elif error == 'duplicate':
                    compare['pairs'][1] = deepcopy(pair)
                else:
                    compare['pairs'].pop()
                self.assertEqual(self.validate(self.after, baseline=self.before, comparison=compare)['status'], 'blocked')

    def test_integrity_overrides_positive_ratings(self):
        altered = deepcopy(self.after)
        altered['referencias'][0] += ' invented DOI'
        self.assertEqual(self.validate(altered, baseline=self.before, comparison=self.comparison())['status'], 'blocked')

    def test_cli_isolated(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = [Path(tmp) / f'{name}.json' for name in ('revision','article','reviews','references','audit')]
            for path, data in zip(paths, (self.revision, self.before, self.reviews(self.before), self.approved)):
                path.write_text(json.dumps(data), encoding='utf-8')
            proc = subprocess.run([sys.executable, '-I', evaluation.__file__, 'validate', *map(str, paths)],
                                  cwd=tmp, capture_output=True, timeout=10)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(json.loads(paths[-1].read_text())['status'], 'pass')


if __name__ == '__main__':
    unittest.main()
