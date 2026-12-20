"""Evidence-based scientific tables: no fabricated values or hidden pooling."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'skills/lestark-manuscript-engine/scripts/scientific_tables.py'
spec = importlib.util.spec_from_file_location('scientific_tables', SCRIPT)
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)


class ScientificTablesTests(unittest.TestCase):
    def setUp(self):
        self.revision = json.loads((ROOT/'src/evidence/example.json').read_text('utf-8'))
        self.spec = {'ids':['R1','R2'], 'fields':['id','publicacion','estudio','resultado',
                     'unidad','limitacion','localizador'], 'referencia':'Tabla 1', 'titulo':'Resultados'}

    def test_table_has_distinct_results_units_and_cell_provenance(self):
        result = T.build_table(self.revision, self.spec)
        v = result['elemento']
        self.assertEqual(v['fuente'], 'P1; P2')
        self.assertIn('P1; P2', v['titulo'])
        self.assertEqual(v['filas'][1][0:3], ['R1','P1','E1'])
        self.assertEqual(v['filas'][2][0:3], ['R2','P2','E1'])
        self.assertEqual(v['filas'][1][4], 'No reportado')
        self.assertEqual(v['filas'][1][3], self.revision['resultados'][0]['resultado'])
        origin = result['procedencia']['celdas'][4]
        self.assertEqual(origin['origen'], '/resultados/0/unidad')
        self.assertTrue(origin['ausente'])
        self.assertEqual(result['procedencia']['revision_sha256'], T.digest(self.revision))
        self.assertTrue(T.verify_table(self.revision, self.spec, result))

    def test_missing_states_and_zero_are_not_conflated(self):
        self.revision['resultados'][0]['unidad'] = 'NV'
        self.revision['resultados'][1]['unidad'] = 'NR'
        self.revision['resultados'][0]['resultado'] = 0
        result = T.build_table(self.revision, self.spec)['elemento']['filas']
        self.assertEqual(result[1][3:5], ['0','No verificable'])
        self.assertEqual(result[2][4], 'No reportado')

    def test_invalid_ids_fields_and_source_are_rejected(self):
        cases = [dict(self.spec, ids=['R1','R1']), dict(self.spec, ids=['R9']),
                 dict(self.spec, fields=['id','resultado']),
                 dict(self.spec, fields=self.spec['fields']+['unknown'])]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(ValueError):
                T.build_table(self.revision, case)
        rev = deepcopy(self.revision)
        rev['resultados'][0]['publicacion'] = 'P10'
        with self.assertRaisesRegex(ValueError, 'no registrada'):
            T.build_table(rev, self.spec)
        rev = deepcopy(self.revision)
        rev['resultados'].append(deepcopy(rev['resultados'][0]))
        with self.assertRaisesRegex(ValueError, 'duplicado'):
            T.build_table(rev, self.spec)

    def test_tampered_table_or_revision_is_rejected(self):
        artifact = T.build_table(self.revision, self.spec)
        artifact['elemento']['filas'][1][3] = '100%'
        with self.assertRaises(ValueError):
            T.verify_table(self.revision, self.spec, artifact)
        artifact = T.build_table(self.revision, self.spec)
        other = deepcopy(self.revision)
        other['resultados'][0]['resultado'] = 'Alterado'
        with self.assertRaises(ValueError):
            T.verify_table(other, self.spec, artifact)

    def test_embedded_table_recomputes_cell_and_provenance(self):
        embedded = T.attach_table(self.revision, self.spec)
        self.assertTrue(T.verify_embedded(self.revision, embedded))
        altered = deepcopy(embedded)
        altered['filas'][1][3] = 'Dato inventado'
        with self.assertRaises(ValueError):
            T.verify_embedded(self.revision, altered)
        altered = deepcopy(embedded)
        altered['scientific']['procedencia']['celdas'][0]['origen'] = '/resultados/99/id'
        with self.assertRaises(ValueError):
            T.verify_embedded(self.revision, altered)
        with self.assertRaises(ValueError):
            T.verify_embedded(self.revision, {'tipo': 'tabla'})

    def test_cli_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            revision, spec, output = (folder/x for x in ('r.json','s.json','out.json'))
            revision.write_text(json.dumps(self.revision), encoding='utf-8')
            spec.write_text(json.dumps(self.spec), encoding='utf-8')
            command = [sys.executable,'-I',str(SCRIPT),str(revision),str(spec),str(output)]
            first = subprocess.run(command, capture_output=True, cwd=folder)
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertEqual(json.loads(output.read_text('utf-8')),
                             T.build_table(self.revision, self.spec))
            second = subprocess.run(command, capture_output=True, cwd=folder)
            self.assertNotEqual(second.returncode, 0)


if __name__ == '__main__':
    unittest.main()
