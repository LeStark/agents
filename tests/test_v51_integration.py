"""Independent V5.1 integration tests with fictional evidence, never a model call."""
from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
from hashlib import sha256
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(os.environ.get('TEST_ENGINE_SCRIPTS', ROOT / 'skills/lestark-manuscript-engine/scripts'))


def load(name):
    spec = importlib.util.spec_from_file_location('v51_test_' + name, SCRIPTS / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def fixture():
    revision = json.loads((ROOT / 'src/evidence/example.json').read_bytes())
    revision.update(pendientes=0, tesis='No existe medición equivalente de tiempo en ambos formatos.')
    # Fictional values, not an estimate of an effect. R1 and R2 report the same E1 study.
    revision['resultados'][0].update(valor=7, unidad='respuestas correctas de 10')
    revision['resultados'][2].update(valor=8, unidad='respuestas correctas de 10')
    return revision


def writing(revision, plan, elements=()):
    reg = {
        'revision_sha256': planning.digest(revision),
        'plan_sha256': planning.digest(plan),
        'resumen': 'La comparación ficticia carece de medidas equivalentes.',
        'abstract': 'The fictional comparison lacks equivalent measurements.',
        'apartados': [{'section_id': s['section_id'], 'texto': s['proposed_argument'],
                       'ids': s['evidence_ids']} for s in plan['sections']],
    }
    if elements:
        reg['apartados'][0]['elementos'] = list(elements)
        reg['apartados'][0]['texto'] += ' Véanse ' + ', '.join(x['referencia'] for x in elements) + '.'
    return reg


planning = load('planning')
tables = load('scientific_tables')
visual_plan = load('visual_plan')
workflow = load('visual_workflow')
figures = load('scientific_figures')
engine = load('engine')
evaluation = load('evaluation')

TABLE_SPEC = {'ids': ['R1', 'R3'], 'fields': ['id','publicacion','estudio','resultado','unidad','localizador'],
              'referencia': 'Tabla 1', 'titulo': 'Resultados de comprensión'}


class ScientificIntegrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.revision = fixture()
        self.plan = planning.build_plan(self.revision)

    def test_table_derivation_and_adversarial_mutation(self):
        artifact = tables.build_table(self.revision, TABLE_SPEC)
        self.assertTrue(tables.verify_table(self.revision, TABLE_SPEC, artifact))
        element = artifact['elemento']
        self.assertEqual(element['filas'][1], [
            'R1','P1','E1','7 de 10 respuestas correctas.',
            'respuestas correctas de 10','Tabla simulada 1'])
        self.assertEqual(element['filas'][2][3], '8 de 10 respuestas correctas.')
        self.assertEqual(len(artifact['procedencia']['celdas']), 12)
        tampered = deepcopy(artifact)
        tampered['elemento']['filas'][1][3] = '70 de 10 respuestas correctas.'
        tampered['procedencia']['elemento_sha256'] = tables.digest(tampered['elemento'])
        with self.assertRaises(ValueError):
            tables.verify_table(self.revision, TABLE_SPEC, tampered)
        changed = deepcopy(TABLE_SPEC)
        changed['ids'].append('R404')
        with self.assertRaises(ValueError):
            tables.build_table(self.revision, changed)
        # Verify the actual drafting gate, not just the standalone table helper.
        embedded = tables.attach_table(self.revision, TABLE_SPEC)
        planning.compile_draft(self.revision, self.plan,
                               writing(self.revision, self.plan, [embedded]))
        embedded['filas'][1][3] = '700 de 10 respuestas correctas.'
        bare = {k: v for k, v in embedded.items() if k != 'scientific'}
        embedded['scientific']['procedencia']['elemento_sha256'] = tables.digest(bare)
        with self.assertRaises(ValueError):
            planning.compile_draft(self.revision, self.plan,
                                   writing(self.revision, self.plan, [embedded]))

    def test_visual_plan_proposal_is_frozen_and_section_scoped(self):
        visual = visual_plan.build_visual_plan(self.revision)
        self.assertEqual(visual['revision_sha256'], planning.digest(self.revision))
        self.assertEqual(visual['manuscript_plan_sha256'], planning.digest(self.plan))
        self.assertTrue(visual['entries'])
        self.assertTrue(all(entry['state'] == 'propuesta' for entry in visual['entries']))
        visual_plan.validate_visual_plan(self.revision, visual)
        bad = deepcopy(visual)
        bad['entries'][0]['section_id'] = self.plan['sections'][-1]['section_id']
        with self.assertRaises(ValueError):
            visual_plan.validate_visual_plan(self.revision, bad)
        bad = deepcopy(visual)
        bad['revision_sha256'] = '0' * 64
        with self.assertRaises(ValueError):
            visual_plan.validate_visual_plan(self.revision, bad)

    def test_coverage_counts_studies_not_publications(self):
        spec = {'id':'coverage', 'kind':'coverage', 'title':'Cobertura',
                'ids':['R1','R2','R3','R4'], 'group_by':'tema'}
        data = figures.prepare(self.revision, spec)
        counts = {r['categoria']: r['estudios_unicos'] for r in data['rows']}
        self.assertEqual(counts, {'Papel': 1, 'Pantalla': 2})
        self.assertTrue(data['simulado'])
        self.assertEqual(data['revision_sha256'], planning.digest(self.revision))
        with self.assertRaises(ValueError):
            figures.prepare(self.revision, {**spec, 'ids':['R1','R404']})
        with self.assertRaises(ValueError):
            figures.prepare(self.revision, {**spec, 'id':'../unsafe'})

    def test_comparison_refuses_incommensurable_outcomes_or_units(self):
        spec = {'id':'comparison', 'kind':'comparison','title':'Comparación',
                'ids':['R1','R4']}
        with self.assertRaises(ValueError):
            figures.prepare(self.revision, spec)
        with self.assertRaises(ValueError):
            figures.prepare(self.revision, {**spec, 'ids':['R1','R2']})
        changed = deepcopy(self.revision)
        changed['resultados'][2]['unidad'] = 'porcentaje'
        with self.assertRaises(ValueError):
            figures.prepare(changed, {**spec, 'ids':['R1','R3']})

    def test_comparison_requires_explicit_compatible_measurements_never_pools(self):
        spec = {'id':'comparison','kind':'comparison','title':'Resultados individuales',
                'ids':['R1','R3']}
        # The original fictional studies have different questionnaires; equal
        # units alone cannot justify comparison.
        with self.assertRaises(ValueError):
            figures.prepare(self.revision, spec)
        comparable = deepcopy(self.revision)
        for row in comparable['resultados']:
            if row['id'] in spec['ids']:
                row['base_medicion'] = 'Cuestionario ficticio de diez ítems idénticos'
                row['condiciones_comparables'] = 'Escenario ficticio de prueba'
        data = figures.prepare(comparable, spec)
        self.assertEqual([r['valor'] for r in data['rows']], [7, 8])
        self.assertEqual([r['localizador'] for r in data['rows']],
                         ['Tabla simulada 1','Tabla simulada 3'])
        self.assertNotIn('mean', data)
        self.assertNotIn('effect', data)
        self.assertIn('no se calcula un efecto agrupado', data['note'])

    def test_prisma_reconciles_only_complete_explicit_record_states(self):
        rev = deepcopy(self.revision)
        spec = {'id':'prisma','kind':'prisma','title':'Flujo de registros'}
        with self.assertRaises(ValueError):
            figures.prepare(rev, spec)
        states = ['duplicado','excluido_titulo_resumen','no_recuperado',
                  'excluido_texto_completo','incluido']
        rev['registros_prisma'] = [
            {'id': f'fake{i}', 'estado': state, 'fuente': 'Base ficticia',
             'localizador': f'Fila de prueba {i}'}
            for i,state in enumerate(states)]
        rev['cribado'] = [{'id':r['id'], 'estado':r['estado']}
                         for r in rev['registros_prisma'] if r['estado'] != 'duplicado']
        data = figures.prepare(rev, spec)
        self.assertEqual([r['n'] for r in data['rows']], [5,1,4,1,3,1,2,1,1])
        bad = deepcopy(rev)
        bad['pendientes'] = 1
        with self.assertRaises(ValueError):
            figures.prepare(bad, spec)
        bad = deepcopy(rev)
        bad['cribado'][0]['estado'] = 'incluido'
        with self.assertRaises(ValueError):
            figures.prepare(bad, spec)

    @unittest.skipUnless(importlib.util.find_spec('matplotlib'), 'matplotlib required')
    def test_prisma_handoff_is_embedded_from_reconciled_screening(self):
        rev = deepcopy(self.revision)
        states = ['duplicado','excluido_titulo_resumen','no_recuperado',
                  'excluido_texto_completo','incluido']
        rev['registros_prisma'] = [
            {'id': f'fake{i}', 'estado': state, 'fuente': 'Base ficticia',
             'localizador': f'Fila de prueba {i}'}
            for i,state in enumerate(states)]
        rev['cribado'] = [{'id':r['id'], 'estado':r['estado']}
                         for r in rev['registros_prisma'] if r['estado'] != 'duplicado']
        visual = visual_plan.build_visual_plan(rev)
        self.assertEqual(visual['prisma']['status'], 'conciliado')
        entry = next(e for e in visual['entries']
                     if e['role'] == 'figura' and e['spec']['kind'] == 'prisma')
        entry['state'] = 'aprobada'
        handoff_dir = self.base / 'prisma-handoff'
        item, = workflow.materialize(rev, visual, handoff_dir)['items']
        self.assertEqual(item['estado'], 'lista_para_redaccion')
        element = item['elemento']
        self.assertEqual(element['fuente'], 'Registro de cribado')
        self.assertEqual(element['scientific']['revision_sha256'], planning.digest(rev))
        plan = planning.build_plan(rev)
        article = planning.compile_draft(rev, plan, writing(rev, plan, [element]))
        self.assertTrue(any(block.get('tipo') == 'figura' and block['scientific']['spec']['kind'] == 'prisma'
                            for block in article['cuerpo'] if isinstance(block, dict)))
        invalid = deepcopy(rev)
        invalid['cribado'][0]['estado'] = 'incluido'
        invalid_visual = visual_plan.build_visual_plan(invalid)
        self.assertEqual(invalid_visual['prisma']['status'], 'pendiente')
        self.assertFalse(any(e.get('spec', {}).get('kind') == 'prisma'
                             for e in invalid_visual['entries']))
        invalid_plan = planning.build_plan(invalid)
        stale = deepcopy(element)
        stale['scientific']['revision_sha256'] = planning.digest(invalid)
        with self.assertRaises(ValueError):
            planning.compile_draft(invalid, invalid_plan, writing(invalid, invalid_plan, [stale]))

    def test_source_identity_exact_not_substring(self):
        element = tables.build_table(self.revision, TABLE_SPEC)['elemento']
        element['fuente'] = 'P10; P30'
        element['titulo'] = 'Tabla 1. Fuente: P10; P30'
        with self.assertRaises(ValueError):
            planning.compile_draft(self.revision, self.plan,
                                   writing(self.revision, self.plan, [element]))

    def write(self, name, data):
        path = self.base / name
        path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf8')
        return path

    def reviews(self, article):
        return {**{role: {
            'rol': role, 'evaluador': 'synthetic-' + role, 'modo': 'subagente',
            'manuscrito_sha256': evaluation.digest(article),
            'conclusion': 'Fictional fixture only; no reviewer or human judgment.',
            'objeciones': [], 'puntuaciones': {d: 1 for d in evaluation.DOMAINS},
            'ubicaciones': {d: 'synthetic section' for d in evaluation.DOMAINS}
        } for role in ('metodo','estilo')}, 'decisiones': []}

    def complete(self, project, phase, artifact):
        engine.begin(project, phase)
        engine.complete(project, phase, self.write(phase + '.json', artifact))

    def validate_project(self, article):
        project = self.base / 'project'
        engine.initialize(project, self.write('revision.json', self.revision))
        bundle = self.reviews(article)
        self.complete(project, 'plan', self.plan)
        self.complete(project, 'draft', article)
        self.complete(project, 'review', bundle)
        self.complete(project, 'refine', {'manuscript': article, 'review_bundle': bundle})
        approved = json.loads((project / 'approved_references.json').read_bytes())
        validation = evaluation.validate(self.revision, article,
            {r: bundle[r] for r in ('metodo','estilo')}, approved,
            responses=bundle['decisiones'], baseline=article)
        self.assertEqual(validation['status'], 'pass', validation['blockers'])
        self.complete(project, 'validate', validation)
        return project, validation


    @unittest.skipUnless(all(importlib.util.find_spec(m) for m in ('matplotlib', 'PIL', 'docx', 'pypdf'))
                         and (shutil.which('libreoffice') or shutil.which('soffice')),
                         'Scientific and local office runtime required')
    def test_full_evidence_to_word_pdf_and_latex(self):
        from docx import Document
        from pypdf import PdfReader
        export = load('export')
        latex = load('latex_pipeline')
        visual = visual_plan.build_visual_plan(self.revision)
        handoff_dir = self.base / 'handoff'
        with self.assertRaises(ValueError):
            workflow.materialize(self.revision, visual, handoff_dir)
        self.assertFalse(handoff_dir.exists())
        # Select one table and one coverage graphic from the proposed plan.
        # Explicitly approve the replacement table spec, not any other visual.
        table_entry = next(e for e in visual['entries'] if e['role'] == 'tabla')
        figure_entry = next(e for e in visual['entries'] if e['role'] == 'figura')
        table_entry['spec'] = deepcopy(TABLE_SPEC)
        table_entry['state'] = figure_entry['state'] = 'aprobada'
        handoff = workflow.materialize(self.revision, visual, handoff_dir)
        self.assertEqual(visual_plan.digest(visual), handoff['plan_sha256'])
        self.assertEqual(planning.digest(self.revision), handoff['revision_sha256'])
        self.assertEqual(len(handoff['items']), 2)
        tab_item, fig_item = handoff['items']
        table = tab_item['elemento']
        self.assertTrue(tables.verify_embedded(self.revision, table))
        figure = fig_item['elemento']
        spec = fig_item['spec']
        manifest_path = handoff_dir / fig_item['manifest']
        manifest = json.loads(manifest_path.read_bytes())
        assets = handoff_dir / 'assets'
        png = assets / manifest['figure_png']
        vector = manifest_path.parent / manifest['figure_pdf']
        self.assertTrue(png.is_file())
        self.assertTrue(vector.read_bytes().startswith(b'%PDF-'))
        data = json.loads((manifest_path.parent / (spec['id'] + '.data.json')).read_bytes())
        self.assertEqual(data, figures.prepare(self.revision, spec))
        self.assertEqual(figure, manifest['elemento_figura'])
        self.assertEqual(figure['sha256'], sha256(png.read_bytes()).hexdigest())
        self.assertEqual(figure['ids'], spec['ids'])
        self.assertEqual(figure['fuente'], 'P1; P2; P3; P4')
        self.assertTrue((manifest_path.parent / (spec['id'] + '.data.csv')).is_file())
        self.assertEqual(sha256(png.read_bytes()).hexdigest(),
                         sha256((manifest_path.parent / manifest['figure_png']).read_bytes()).hexdigest())
        self.assertEqual(figure['scientific']['revision_sha256'], planning.digest(self.revision))
        self.assertEqual(figure['scientific']['spec'], spec)
        invalid_figure = deepcopy(figure)
        invalid_figure['scientific']['spec']['ids'] = ['R404']
        with self.assertRaises(ValueError):
            planning.compile_draft(self.revision, self.plan,
                writing(self.revision, self.plan, [table, invalid_figure]))
        article = planning.compile_draft(self.revision, self.plan,
            writing(self.revision, self.plan, [table, figure]))
        project, validation = self.validate_project(article)
        # Re-sign a counterfeit picture and validate the resulting article with
        # synthetic reviews. A valid checksum alone must never authorize it.
        from PIL import Image
        false_assets = self.base / 'false-assets'
        false_assets.mkdir()
        false_image = false_assets / png.name
        with Image.open(png) as original:
            wrong = original.convert('RGBA')
        old = wrong.getpixel((0, 0))
        wrong.putpixel((0, 0), (255-old[0], 255-old[1], 255-old[2], old[3]))
        wrong.save(false_image)
        false_figure = deepcopy(figure)
        false_figure['sha256'] = sha256(false_image.read_bytes()).hexdigest()
        false_article = planning.compile_draft(self.revision, self.plan,
            writing(self.revision, self.plan, [table, false_figure]))
        false_reviews = self.reviews(false_article)
        approved = json.loads((project / 'approved_references.json').read_bytes())
        false_validation = evaluation.validate(self.revision, false_article,
            {r: false_reviews[r] for r in ('metodo','estilo')}, approved,
            responses=[], baseline=false_article)
        self.assertEqual(false_validation['status'], 'pass')
        with self.assertRaisesRegex(ValueError, 'pixels differ'):
            export.export_bundle(self.revision, false_article, false_validation,
                self.base / 'counterfeit', formats=('latex',), assets_root=false_assets)
        self.assertFalse((self.base / 'counterfeit').exists())
        output = self.base / 'office'
        exported = export.export_bundle(self.revision, article, validation, output,
            formats=('latex','docx','pdf'), assets_root=assets)
        engine.begin(project, 'export')
        completed = engine.complete(project, 'export', output / 'export.json')
        self.assertTrue(all(s['status'] == 'complete' for s in completed['stages'].values()))
        self.assertEqual(engine.verify(project), completed)
        doc = Document(output / 'Articulo.docx')
        rows = [[cell.text for cell in row.cells] for t in doc.tables for row in t.rows]
        self.assertIn(table['filas'][1], rows)
        self.assertIn(table['filas'][2], rows)
        self.assertGreaterEqual(len(doc.inline_shapes), 1)
        pdf = PdfReader(output / 'Articulo.pdf')
        text = ' '.join(page.extract_text() for page in pdf.pages)
        self.assertIn('Tabla 1', text)
        self.assertIn('Figura 1', text)
        self.assertIn('7 de 10 respuestas correctas.', ' '.join(text.split()))
        self.assertIn('8 de 10 respuestas correctas.', ' '.join(text.split()))
        self.assertTrue(any(len(page.images) for page in pdf.pages))
        tex = (output / 'manuscript.tex').read_text('utf8')
        self.assertIn('7 de 10 respuestas correctas.', tex)
        self.assertIn('8 de 10 respuestas correctas.', tex)
        self.assertIn(r'\includegraphics', tex)
        target = self.base / 'latex'
        package = latex.prepare(project, target, assets)
        self.assertEqual(package['manuscript_sha256'], planning.digest(article))
        self.assertEqual(latex.verify_bundle(target), package)
        self.assertEqual((target / 'manuscript.tex').read_bytes(),
                         (output / 'manuscript.tex').read_bytes())
        tex_path = target / 'manuscript.tex'
        tex_path.write_text(tex + '\n' + r'\input{/etc/passwd}', encoding='utf8')
        with self.assertRaises(ValueError):
            latex.verify_bundle(target)


if __name__ == '__main__':
    unittest.main()
