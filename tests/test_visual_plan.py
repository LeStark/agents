"""Synthetic tests for editable, evidence-bound manuscript visual plans."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'skills/lestark-manuscript-engine/scripts/visual_plan.py'
SPEC = importlib.util.spec_from_file_location('visual_plan', SCRIPT)
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)


class VisualPlanTests(unittest.TestCase):
    def setUp(self):
        self.revision = json.loads((ROOT / 'src/evidence/example.json').read_bytes())
        self.revision['pendientes'] = 0
        self.plan = M.build_visual_plan(self.revision)

    def test_grounded_and_reproducible(self):
        self.assertEqual(self.plan, M.build_visual_plan(self.revision))
        self.assertEqual(self.plan['revision_sha256'], M.digest(self.revision))
        table = self.plan['entries'][0]
        self.assertEqual(table['state'], 'propuesta')
        self.assertTrue({'id','publicacion','estudio','unidad','localizador'} <= set(table['spec']['fields']))
        self.assertEqual(self.plan['prisma']['status'], 'pendiente')
        self.assertEqual(self.plan['entries'][-1]['spec']['kind'], 'coverage')

    def test_edits_remain_traceable(self):
        p = deepcopy(self.plan)
        p['entries'][0]['spec']['titulo'] = 'Resultados agrupados'
        p['entries'][0]['state'] = 'aprobada'
        self.assertEqual(M.validate_visual_plan(self.revision,p), p)
        bad = deepcopy(p)
        bad['entries'][0]['spec']['ids'].append('R100')
        with self.assertRaises(ValueError):
            M.validate_visual_plan(self.revision,bad)
        bad = deepcopy(p)
        bad['entries'][1]['spec']['ids'].append('R3')
        with self.assertRaises(ValueError):
            M.validate_visual_plan(self.revision,bad)
        bad = deepcopy(p)
        bad['entries'].append(deepcopy(bad['entries'][0]))
        with self.assertRaises(ValueError):
            M.validate_visual_plan(self.revision,bad)

    def test_rejects_unsafe_ids_duplicate_labels_and_missing_columns(self):
        plan = deepcopy(self.plan)
        plan['entries'][0]['id'] = '../invalid'
        with self.assertRaisesRegex(ValueError, 'Unsafe'):
            M.validate_visual_plan(self.revision, plan)
        plan = deepcopy(self.plan)
        plan['entries'][1]['spec']['referencia'] = plan['entries'][0]['spec']['referencia'].upper()
        with self.assertRaisesRegex(ValueError, 'Duplicate table'):
            M.validate_visual_plan(self.revision, plan)
        plan = deepcopy(self.plan)
        plan['entries'][0]['spec']['fields'].remove('unidad')
        with self.assertRaises(ValueError):
            M.validate_visual_plan(self.revision, plan)

    def test_no_made_up_prisma(self):
        p = deepcopy(self.plan)
        p['prisma']['status'] = 'completo'
        with self.assertRaises(ValueError):
            M.validate_visual_plan(self.revision,p)
        p = deepcopy(self.plan)
        p['entries'][-1]['spec']['kind'] = 'prisma'
        with self.assertRaises(ValueError):
            M.validate_visual_plan(self.revision,p)

    def test_prisma_requires_reconciled_record_level_log(self):
        rev = deepcopy(self.revision)
        for row in rev['cribado']:
            row['estado'] = 'incluido'
        rev['registros_prisma'] = [
            {'id':row['id'], 'estado':'incluido', 'fuente':'Índice ficticio',
             'localizador':'registro ficticio'} for row in rev['cribado']]
        plan = M.build_visual_plan(rev)
        self.assertEqual(plan['prisma']['status'], 'conciliado')
        prisma = next(e for e in plan['entries'] if e['spec'].get('kind') == 'prisma')
        self.assertEqual(prisma['state'], 'propuesta')
        inconsistent = deepcopy(rev)
        inconsistent['registros_prisma'][0]['estado'] = 'duplicado'
        pending = M.build_visual_plan(inconsistent)
        self.assertEqual(pending['prisma']['status'], 'pendiente')
        with self.assertRaises(ValueError):
            M.validate_visual_plan(inconsistent, plan)

    def test_unavailable_locator_keeps_table_plan_and_reports_coverage_pending(self):
        revision = deepcopy(self.revision)
        revision['resultados'][0]['localizador'] = 'NV'
        plan = M.build_visual_plan(revision)
        self.assertTrue(any(e['role'] == 'tabla' for e in plan['entries']))
        self.assertFalse(any(e['role'] == 'figura' and e['spec']['kind'] == 'coverage'
                             for e in plan['entries']))
        self.assertTrue(any('Cobertura pendiente' in x for x in plan['limitations']))

    def test_revision_mutation_detected(self):
        rev = deepcopy(self.revision)
        rev['resultados'][0]['resultado'] = 'Changed'
        with self.assertRaises(ValueError):
            M.validate_visual_plan(rev,self.plan)

    def test_isolated_cli_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            revision = d/'revision.json'
            revision.write_text(json.dumps(self.revision),encoding='utf-8')
            out = d/'visual-plan.json'
            args = [sys.executable,'-I',str(SCRIPT),'propose',str(revision),str(out)]
            one = subprocess.run(args,capture_output=True)
            self.assertEqual(one.returncode,0,one.stderr)
            self.assertNotEqual(subprocess.run(args,capture_output=True).returncode,0)
            check = subprocess.run([sys.executable,'-I',str(SCRIPT),'verify',str(revision),str(out)],capture_output=True)
            self.assertEqual(check.returncode,0,check.stderr)


if __name__ == '__main__':
    unittest.main()
