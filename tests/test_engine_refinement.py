"""Synthetic, offline tests of evidence-guarded refinement."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


def load(skill, name):
    spec = importlib.util.spec_from_file_location(
        name, ROOT / 'skills' / ('lestark-' + skill) / 'scripts' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


refine = load('manuscript-engine', 'refinement')
mapper = load('scientific-storytelling', 'mapa')
compiler = load('review-article', 'manuscrito')


class RefinementTests(unittest.TestCase):
    def setUp(self):
        self.revision = json.loads((ROOT / 'src/evidence/example.json').read_bytes())
        self.revision['pendientes'] = 0
        self.revision['tesis'] = 'La medición de tiempo no fue comparable.'
        writing = {'resumen': 'Valor simulado de -2,4 mg/L.',
                   'abstract': 'Simulated value of -2.4 mg/L.',
                   'apartados': mapper.build(self.revision)['apartados']}
        self.baseline = compiler.build(mapper.build(self.revision), writing)
        self.candidate = deepcopy(self.baseline)
        self.candidate['titulo'] += ': alcance de medición'
        self.before = self.reviews(self.baseline, 1)
        self.after = self.reviews(self.candidate, 2)

    def reviews(self, manuscript, improved):
        return {role: {'rol': role, 'evaluador': 'fixture-' + role, 'modo': 'subagente',
                       'manuscrito_sha256': refine.editor.digest(manuscript),
                       'conclusion': 'Dictamen de prueba ficticio.',
                       'objeciones': [],
                       'puntuaciones': {d: improved if d in ('sintesis', 'resumen') else 2
                                        for d in refine.DOMAINS},
                       'ubicaciones': {d: 'Ejemplo simulado, párrafo de prueba'
                                       for d in refine.DOMAINS}}
                for role in refine.ROLES} | {'decisiones': []}

    def evaluate(self, candidate=None, after=None, before=None, revision=None):
        return refine.evaluate_candidate(revision or self.revision, self.baseline,
                                         self.candidate if candidate is None else candidate,
                                         self.before if before is None else before,
                                         self.after if after is None else after)

    def test_improvement_accepted_as_simulation(self):
        result = self.evaluate()
        self.assertTrue(result['accepted'], result['bloqueos'])
        self.assertTrue(result['simulado'])
        self.assertEqual(result['decision'], 'accepted')

    def test_regression_not_compensated_by_other_scores(self):
        self.after['metodo']['puntuaciones']['evidencia'] = 1
        result = self.evaluate()
        self.assertFalse(result['accepted'])
        self.assertIn('Regresión metodo/evidencia', ' '.join(result['bloqueos']))

    def test_stale_reports_and_scores(self):
        self.after['estilo']['manuscrito_sha256'] = self.before['estilo']['manuscrito_sha256']
        self.assertFalse(self.evaluate()['accepted'])
        self.after = self.reviews(self.candidate, 2)
        self.after['estilo']['puntuaciones']['evidencia'] = True
        self.assertFalse(self.evaluate()['accepted'])
        self.after = self.reviews(self.candidate, 2)
        del self.after['estilo']['ubicaciones']['metodo']
        self.assertFalse(self.evaluate()['accepted'])

    def test_two_independent_named_reviewers_required(self):
        self.after['estilo']['evaluador'] = self.after['metodo']['evaluador']
        self.assertFalse(self.evaluate()['accepted'])
        self.after = self.reviews(self.candidate, 2)
        self.after['estilo']['modo'] = 'secuencial'
        self.assertFalse(self.evaluate()['accepted'])
        self.after = self.reviews(self.candidate, 2)
        self.after['estilo']['evaluador'] = 'nuevo-revisor'
        self.assertFalse(self.evaluate()['accepted'])

    def test_numeric_or_comparator_changes_blocked(self):
        self.candidate['resumen'] = 'Valor simulado de -9,4 mg/L.'
        self.candidate['cuerpo'][1]['texto'] = 'Simulated value of -9.4 mg/L.'
        result = self.evaluate(after=self.reviews(self.candidate, 2))
        self.assertFalse(result['accepted'])
        self.assertIn('cuantitativo', ' '.join(result['bloqueos']))
        self.candidate = deepcopy(self.baseline)
        self.candidate['editorial']['afirmaciones'][0]['comparador'] = 'nuevo comparador'
        self.assertFalse(self.evaluate(after=self.reviews(self.candidate, 2))['accepted'])

    def test_numeric_migration_between_blocks_blocked(self):
        for index, text in enumerate(('Valor de 11 unidades.', 'Valor de 22 unidades.')):
            claim = self.baseline['editorial']['afirmaciones'][index]
            claim['texto'] += ' ' + text
            self.baseline['cuerpo'][claim['bloque']]['texto'] = claim['texto']
        self.candidate = deepcopy(self.baseline)
        first, second = self.candidate['editorial']['afirmaciones'][:2]
        first['texto'] = first['texto'].replace('11 unidades', '22 unidades')
        second['texto'] = second['texto'].replace('22 unidades', '11 unidades')
        for claim in (first, second):
            self.candidate['cuerpo'][claim['bloque']]['texto'] = claim['texto']
        result = self.evaluate(before=self.reviews(self.baseline, 1), after=self.reviews(self.candidate, 2))
        self.assertFalse(result['accepted'])
        self.assertIn('firma cuantitativa del bloque', ' '.join(result['bloqueos']))

    def test_prior_objection_cannot_silently_disappear(self):
        self.before['metodo']['objeciones'] = [
            {'id': 'M-1', 'gravedad': 'mayor', 'ubicacion': 'Introducción',
             'evidencia': 'Falta límite.', 'correccion': 'Explicitar límite.'}]
        result = self.evaluate()
        self.assertFalse(result['accepted'])
        self.assertIn('objeción anterior', ' '.join(result['bloqueos']))
        self.after['decisiones_anteriores'] = [{
            'id': 'M-1', 'accion': 'corregida', 'justificacion': 'Se explicitó el alcance.',
            'prueba': 'Título revisado.', 'manuscrito_sha256': refine.editor.digest(self.candidate)}]
        result = self.evaluate()
        self.assertTrue(result['accepted'], result['bloqueos'])

    def test_no_improvement_no_acceptance(self):
        self.assertFalse(self.evaluate(after=self.reviews(self.candidate, 1))['accepted'])
        self.assertFalse(self.evaluate(candidate=self.baseline,
                                       after=self.reviews(self.baseline, 2))['accepted'])

    def test_frozen_revision_and_reference_integrity(self):
        revision = deepcopy(self.revision)
        revision['pregunta'] += ' cambiada'
        with self.assertRaisesRegex(ValueError, 'matriz cambió'):
            self.evaluate(revision=revision)
        self.candidate['referencias'][0] += ' DOI inventado'
        self.assertFalse(self.evaluate(after=self.reviews(self.candidate, 2))['accepted'])

    def test_checkpoint_reject_preserves_baseline_and_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'refinement'
            state = refine.initialize(path, self.revision, self.baseline, self.before, max_iterations=2)
            self.assertEqual(state['accepted_iteration'], 0)
            result = refine.propose(path, self.candidate, self.reviews(self.candidate, 1))
            self.assertFalse(result['accepted'])
            self.assertEqual(result['state']['accepted_sha256'], refine.editor.digest(self.baseline))
            result = refine.propose(path, self.candidate, self.after)
            self.assertTrue(result['accepted'])
            self.assertEqual(refine.status(path)['accepted_iteration'], 2)
            self.assertEqual(refine.status(path)['remaining'], 0)
            with self.assertRaisesRegex(ValueError, 'agotaron'):
                refine.propose(path, self.candidate, self.after)
            self.assertTrue((path / '0001.json').exists())
            self.assertTrue((path / '0002.json').exists())

    def test_portable_history_replays_and_binds_original_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'refinement'
            refine.initialize(path, self.revision, self.baseline, self.before)
            refine.propose(path, self.candidate, self.reviews(self.candidate, 1))
            refine.propose(path, self.candidate, self.after)
            bundle = refine.history_bundle(path)
            verified = refine.verify_history(bundle['history'], self.revision,
                                             self.baseline, self.before)
            self.assertEqual(verified['accepted_iteration'], 2)
            self.assertEqual(verified['manuscript'], bundle['manuscript'])
            self.assertEqual(verified['review_bundle'], bundle['review_bundle'])
            with self.assertRaisesRegex(ValueError, 'no corresponde'):
                refine.verify_history(bundle['history'], self.revision,
                                      self.baseline, self.after)
            records = bundle['history']
            records[-1]['payload']['result']['accepted'] = False
            records[-1] = refine._record(records[-1]['payload'])
            with self.assertRaisesRegex(ValueError, 'inconsistente'):
                refine.verify_history(records, self.revision, self.baseline, self.before)

    def test_tampered_log_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'refinement'
            refine.initialize(path, self.revision, self.baseline, self.before)
            refine.propose(path, self.candidate, self.after)
            entry = path / '0001.json'
            record = json.loads(entry.read_bytes())
            record['payload']['result']['accepted'] = False
            entry.write_text(json.dumps(record), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'Huella'):
                refine.status(path)


if __name__ == '__main__':
    unittest.main()
