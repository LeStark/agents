"""Independent synthetic integration tests for the V5 manuscript engine."""
from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import sys
import shutil
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(os.environ.get('TEST_ENGINE_SCRIPTS', ROOT / 'skills/lestark-manuscript-engine/scripts'))


def load(name):
    spec = importlib.util.spec_from_file_location('e2e_' + name, SCRIPTS / (name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


engine = load('engine')
planning = load('planning')
refinement = load('refinement')
evaluation = load('evaluation')


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.project = self.base / 'project'
        self.revision = json.loads((ROOT / 'src/evidence/example.json').read_bytes())
        self.revision['pendientes'] = 0
        self.revision['tesis'] = 'No existe una medición equivalente de tiempo en ambos formatos.'
        self.revision_path = self.write('original.json', self.revision)
        self.plan = planning.build_plan(self.revision)
        self.writing = {
            'revision_sha256': planning.digest(self.revision),
            'plan_sha256': planning.digest(self.plan),
            'resumen': 'La comparación ficticia carece de medidas equivalentes.',
            'abstract': 'The fictional comparison lacks equivalent measurements.',
            'apartados': [
                {'section_id': s['section_id'], 'texto': s['proposed_argument'],
                 'ids': s['evidence_ids']}
                for s in self.plan['sections']
            ]
        }
        self.paper = planning.compile_draft(self.revision, self.plan, self.writing)
        self.bundle = self.reviews(self.paper)
        engine.initialize(self.project, self.revision_path)

    def write(self, path, data):
        result = self.base / path
        result.write_text(json.dumps(data, ensure_ascii=False), encoding='utf8')
        return result

    def reviews(self, article, score=1):
        return {**{role: {
            'rol': role, 'evaluador': 'synthetic-' + role, 'modo': 'subagente',
            'manuscrito_sha256': evaluation.digest(article),
            'conclusion': 'Synthetic fixture: no real reviewer or human judgment.',
            'objeciones': [], 'puntuaciones': {d: score for d in evaluation.DOMAINS},
            'ubicaciones': {d: 'synthetic section' for d in evaluation.DOMAINS},
        } for role in ('metodo', 'estilo')}, 'decisiones': []}

    def complete(self, name, data):
        engine.begin(self.project, name)
        engine.complete(self.project, name, self.write(name + '.json', data))

    def draft_and_review(self):
        self.complete('plan', self.plan)
        self.complete('draft', self.paper)
        self.complete('review', self.bundle)

    def approval(self):
        return json.loads((self.project / 'approved_references.json').read_bytes())

    def validation(self, article, bundle, *, comparison=None):
        return evaluation.validate(self.revision, article,
            {r: bundle[r] for r in ('metodo', 'estilo')},
            self.approval(), responses=bundle['decisiones'], comparison=comparison, baseline=self.paper)

    def test_stage_failure_retry_stale_hash_and_mutations(self):
        engine.begin(self.project, 'plan')
        engine.fail(self.project, 'plan', 'Synthetic interruption')
        engine.retry(self.project, 'plan')
        wrong = deepcopy(self.plan)
        wrong['revision_sha256'] = '0' * 64
        with self.assertRaises(ValueError):
            engine.complete(self.project, 'plan', self.write('wrong.json', wrong))
        self.assertEqual(engine.status(self.project)['stages']['plan']['status'], 'running')
        engine.complete(self.project, 'plan', self.write('plan.json', self.plan))
        self.assertEqual(engine.status(self.project)['stages']['plan']['attempts'], 2)
        engine.begin(self.project, 'draft')
        # Resume after interruption (running checkpoint without completion).
        engine.retry(self.project, 'draft')
        engine.complete(self.project, 'draft', self.write('draft.json', self.paper))
        state = engine.verify(self.project)
        self.assertEqual(state['stages']['draft']['status'], 'complete')
        self.assertEqual(state['stages']['draft']['attempts'], 2)
        checkpoint = self.project / state['stages']['draft']['artifact']['path']
        checkpoint.write_bytes(checkpoint.read_bytes() + b' ')
        with self.assertRaises(ValueError):
            engine.verify(self.project)

    def test_refine_and_validation_recompute_not_trust_supplied_pass(self):
        self.draft_and_review()
        # The accepted draft can be revised with the same evidence and all fresh reviews.
        changed = deepcopy(self.writing)
        changed['resumen'] += ' La inferencia queda limitada.'
        changed['abstract'] += ' The inference remains limited.'
        candidate = planning.compile_draft(self.revision, self.plan, changed)
        bundle = self.reviews(candidate, score=2)
        assessed = refinement.evaluate_candidate(self.revision, self.paper, candidate, self.bundle, bundle)
        self.assertTrue(assessed['accepted'], assessed['bloqueos'])
        history = self.base / 'refinement-history'
        refinement.initialize(history, self.revision, self.paper, self.bundle)
        rejected = self.reviews(candidate, score=1)
        rejected['metodo']['puntuaciones']['evidencia'] = 0
        bad = refinement.propose(history, candidate, rejected)
        self.assertFalse(bad['accepted'])
        self.assertEqual(bad['state']['accepted_sha256'], evaluation.digest(self.paper))
        accepted = refinement.propose(history, candidate, bundle)
        self.assertTrue(accepted['accepted'], accepted['bloqueos'])
        refined = refinement.history_bundle(history)
        self.assertEqual(len(refined['history']), 3)
        self.complete('refine', refined)
        blocked = self.validation(candidate, bundle)  # no blind comparison supplied
        self.assertEqual(blocked['status'], 'blocked')
        forged = deepcopy(blocked)
        forged['status'] = 'pass'
        forged['blockers'] = []
        engine.begin(self.project, 'validate')
        with self.assertRaises(ValueError):
            engine.complete(self.project, 'validate', self.write('forged.json', forged))
        comparison = {'pairs': []}
        for role in ('metodo', 'estilo'):
            evaluator = 'synthetic-pair-' + role
            packet, key = evaluation.prepare_blind_pair(self.revision, self.paper, candidate, evaluator, seed=role)
            ratings = {
                'evaluador': evaluator, 'modo': 'subagente', 'reconocida': False,
                'packet_sha256': evaluation.digest(packet),
                'ratings': {label: {'puntuaciones': {d: 2 if version == 'candidate' else 1
                    for d in evaluation.DOMAINS}, 'ubicaciones': {d: 'synthetic section'
                    for d in evaluation.DOMAINS}, 'defectos_criticos': []}
                    for label, version in key['labels'].items()}
            }
            comparison['pairs'].append({'key': key, 'ratings': ratings})
        final = self.validation(candidate, bundle, comparison=comparison)
        self.assertEqual(final['status'], 'pass', final['blockers'])
        self.assertTrue(final['simulation_only'])
        engine.complete(self.project, 'validate', self.write('valid.json', final))
        self.assertEqual(engine.verify(self.project)['stages']['validate']['status'], 'complete')

    @unittest.skipUnless(importlib.util.find_spec('docx') and
                         (shutil.which('libreoffice') or shutil.which('soffice')),
                         'Local Word/PDF runtime is optional')
    def test_office_and_evidence_figure_exports(self):
        self.draft_and_review()
        self.complete('refine', {'manuscript': self.paper, 'review_bundle': self.bundle})
        final = self.validation(self.paper, self.bundle)
        self.assertEqual(final['status'], 'pass', final['blockers'])
        self.complete('validate', final)
        export = load('export')
        output = self.base / 'output-office'
        manifest = export.export_bundle(self.revision, self.paper, final, output,
            formats=('latex', 'docx', 'pdf'),
            figure_specs=[{'id': 'coverage', 'title': 'Fictional study counts',
                           'ids': ['R1', 'R2', 'R3', 'R4'], 'group_by': 'tema'}])
        files = {f['path'] for f in manifest['files']}
        self.assertTrue({'Articulo.docx', 'Articulo.pdf', 'manuscript.tex',
                         'figures/evidence-coverage.svg', 'figures/evidence-coverage.json'} <= files)
        engine.begin(self.project, 'export')
        state = engine.complete(self.project, 'export', output / 'export.json')
        self.assertTrue(all(s['status'] == 'complete' for s in state['stages'].values()))
        self.assertEqual(engine.verify(self.project), state)

    @unittest.skipUnless(importlib.util.find_spec('docx') and importlib.util.find_spec('PIL') and
                         importlib.util.find_spec('pypdf') and
                         (shutil.which('libreoffice') or shutil.which('soffice')),
                         'Office and image runtime required')
    def test_embedded_tables_and_diagrams_in_word_and_pdf(self):
        import zipfile
        from docx import Document
        from pypdf import PdfReader
        diagram = load('diagram')
        asset_dir = self.base / 'assets'
        asset_dir.mkdir()
        generated = diagram.create(self.revision, ['R1', 'R2'], asset_dir/'grafico.png', 'Cobertura de estudios')
        w = deepcopy(self.writing)
        para = w['apartados'][0]
        para['texto'] += ' Como se muestra en Tabla 1 y Figura 1.'
        para['elementos'] = [
            {'tipo':'tabla', 'ids':['R1','R2'], 'referencia':'Tabla 1',
             'fuente':'P1; P2', 'titulo':'Tabla 1. Estudios. Fuente: P1; P2',
             'filas':[['ID','Estudio'],['R1',self.revision['resultados'][0]['estudio']],
                      ['R2',self.revision['resultados'][1]['estudio']]]},
            {'tipo':'figura', 'ids':['R1','R2'], 'referencia':'Figura 1', 'fuente':'P1; P2',
             'leyenda':'Figura 1. Cobertura. Fuente: P1; P2', 'archivo':generated['archivo'],
             'sha256':generated['sha256']},
        ]
        article = planning.compile_draft(self.revision, self.plan, w)
        self.paper = article
        self.bundle = self.reviews(article)
        self.draft_and_review()
        self.complete('refine', {'manuscript': article, 'review_bundle': self.bundle})
        final = self.validation(article, self.bundle)
        self.assertEqual(final['status'], 'pass', final['blockers'])
        self.complete('validate', final)
        export = load('export')
        output = self.base/'visual-output'
        export.export_bundle(self.revision, article, final, output, formats=('docx','pdf','latex'), assets_root=asset_dir)
        doc = Document(output/'Articulo.docx')
        self.assertTrue(any('Estudio' in cell.text for table in doc.tables for row in table.rows for cell in row.cells))
        with zipfile.ZipFile(output/'Articulo.docx') as z:
            self.assertTrue(any(n.startswith('word/media/') for n in z.namelist()))
        extracted = ' '.join(p.extract_text() for p in PdfReader(output/'Articulo.pdf').pages)
        self.assertIn('Tabla 1', extracted)
        self.assertIn('Figura 1', extracted)
        engine.begin(self.project, 'export')
        engine.complete(self.project, 'export', output/'export.json')
        engine.verify(self.project)
        bad = deepcopy(article)
        visual = next(x for x in bad['cuerpo'] if x['tipo']=='tabla')
        visual['filas'][1][1] = 'invented'
        with self.assertRaises(ValueError):
            planning.validate_article(self.revision,self.plan,bad)

    def test_completed_export_and_tamper(self):
        self.draft_and_review()
        self.complete('refine', {'manuscript': self.paper, 'review_bundle': self.bundle})
        final = self.validation(self.paper, self.bundle)
        self.assertEqual(final['status'], 'pass', final['blockers'])
        self.complete('validate', final)
        export = load('export')
        # Export integration uses source only; no TeX compiler or remote service.
        # The V5 bundle must be generated and then verified against the accepted manuscript.
        output = self.base / 'output'

        manifest = export.export_bundle(self.revision, self.paper, final, output, formats=('latex',))
        self.assertIsInstance(manifest, dict)
        engine.begin(self.project, 'export')
        state = engine.complete(self.project, 'export', output / 'export.json')
        self.assertTrue(all(s['status'] == 'complete' for s in state['stages'].values()))
        verified = engine.verify(self.project)
        accepted_dir = (self.project / verified['stages']['export']['artifact']['path']).parent
        original = accepted_dir / manifest['files'][0]['path']
        original.write_bytes(original.read_bytes() + b'changed')
        with self.assertRaises(ValueError):
            engine.verify(self.project)


if __name__ == '__main__':
    unittest.main()
