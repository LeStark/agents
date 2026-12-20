"""Scientific figure checks use fictitious data and no model or network calls."""
from copy import deepcopy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'skills/lestark-manuscript-engine/scripts/scientific_figures.py'
SPEC = importlib.util.spec_from_file_location('scientific_figures', SCRIPT)
F = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(F)


class FigureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.revision = json.loads((ROOT/'src/evidence/example.json').read_text('utf8'))
        self.spec = {'id':'fig1', 'kind':'coverage', 'title':'Cobertura de estudios',
                     'ids':['R1','R2','R3','R4'], 'group_by':'tema'}

    def comparison(self):
        for row in self.revision['resultados'][:3]:
            row.update({'valor':2.0, 'unidad':'mL/g SV', 'base_medicion':'SV añadido',
                        'condiciones_comparables':'BMP 35 C', 'desenlace':'CH4'})
        return {'id':'fig2','kind':'comparison','title':'Resultados','ids':['R1','R3']}

    def prisma(self):
        states = ['duplicado', 'excluido_titulo_resumen', 'no_recuperado',
                  'excluido_texto_completo', 'incluido']
        records = [{'id':f'X{i}', 'estado':s, 'fuente':'Biblioteca de prueba',
                    'localizador':f'expediente {i}'} for i,s in enumerate(states)]
        self.revision['registros_prisma'] = records
        self.revision['cribado'] = [dict(r) for r in records if r['estado'] != 'duplicado']
        self.revision['pendientes'] = 0
        return {'id':'flow','kind':'prisma','title':'Flujo de selección'}

    def test_coverage_counts_unique_studies_and_handles_shared_study(self):
        d = F.prepare(self.revision, self.spec)
        rows = {r['categoria']:r for r in d['rows']}
        self.assertEqual(rows['Pantalla']['estudios_unicos'], 2)
        self.assertEqual(rows['Papel']['estudios_unicos'], 1)
        self.assertEqual(rows['Pantalla']['publicaciones'], ['P1','P2','P4'])
        self.assertTrue(d['simulado'])

    def test_unknown_and_duplicate_ids_and_missing_locator_fail(self):
        self.spec['ids'] = ['R1','R1']
        with self.assertRaises(ValueError): F.prepare(self.revision,self.spec)
        self.spec['ids'] = ['R0']
        with self.assertRaises(ValueError): F.prepare(self.revision,self.spec)
        self.spec['ids'] = ['R1']
        self.revision['resultados'][0]['localizador'] = 'NV'
        with self.assertRaises(ValueError): F.prepare(self.revision,self.spec)

    def test_comparison_uses_frozen_values(self):
        s = self.comparison()
        d = F.prepare(self.revision,s)
        self.assertEqual([r['valor'] for r in d['rows']], [2.0,2.0])
        self.assertEqual(d['unit'], 'mL/g SV')
        self.assertIn('no se calcula', d['note'])
        self.assertNotIn('mean', d)

    def test_comparison_rejects_mixed_data(self):
        s = self.comparison()
        for field, value in [('unidad','L/kg VS'), ('desenlace','biogas'),
                             ('base_medicion','SV removido'), ('condiciones_comparables','BMP 55 C'),
                             ('valor','3'), ('valor', float('inf'))]:
            data = deepcopy(self.revision)
            data['resultados'][2][field] = value
            with self.subTest(field=field,value=value), self.assertRaises(ValueError):
                F.prepare(data,s)

    def test_prisma_reconciles_and_uses_complete_ledger(self):
        spec = self.prisma()
        data = F.prepare(self.revision,spec)
        counts = {x['etapa']:x['n'] for x in data['rows']}
        self.assertEqual(counts['Registros identificados'],5)
        self.assertEqual(counts['Registros cribados'],4)
        self.assertEqual(counts['Textos evaluados'],2)
        self.assertEqual(counts['Registros incluidos'],1)
        self.assertIn('no certifica',data['note'])
        for mutate in ('pending', 'state', 'ids', 'locator'):
            rev = deepcopy(self.revision)
            if mutate == 'pending': rev['pendientes'] = 1
            if mutate == 'state': rev['cribado'][-1]['estado'] = 'no_recuperado'
            if mutate == 'ids': rev['cribado'][-1]['id'] = 'not-in-log'
            if mutate == 'locator': rev['registros_prisma'][-1]['localizador'] = 'NV'
            with self.subTest(mutate=mutate), self.assertRaises(ValueError): F.prepare(rev,spec)

    @unittest.skipUnless(importlib.util.find_spec('matplotlib'), 'matplotlib optional')
    def test_create_png_pdf_data_and_article_element(self):
        self.spec['referencia']='Figura 1'
        self.spec['leyenda']='Figura 1. Cobertura. Fuente: P1; P2; P3; P4'
        out = self.base/'out'
        m = F.create(self.revision,self.spec,out)
        names = {r['path'] for r in m['files']}
        self.assertEqual(names, {'fig1.png','fig1.pdf','fig1.data.json','fig1.data.csv'})
        self.assertTrue((out/'fig1.png').read_bytes().startswith(b'\x89PNG'))
        self.assertTrue((out/'fig1.pdf').read_bytes().startswith(b'%PDF-'))
        for f in m['files']:
            self.assertEqual(hashlib.sha256((out/f['path']).read_bytes()).hexdigest(),f['sha256'])
        element = m['elemento_figura']
        self.assertEqual(element['archivo'],'fig1.png')
        self.assertEqual(element['fuente'],'P1; P2; P3; P4')
        self.assertEqual(element['sha256'],hashlib.sha256((out/'fig1.png').read_bytes()).hexdigest())
        data = json.loads((out/'fig1.data.json').read_text('utf8'))
        self.assertEqual(data, F.prepare(self.revision,self.spec))
        raw = (out/'fig1.png').read_bytes()
        self.assertTrue(F.verify_generated(self.revision,self.spec,raw))
        from PIL import Image
        import io
        img = Image.open(io.BytesIO(raw)).convert('RGBA')
        img.putpixel((0,0),(255,0,0,255))
        sink = io.BytesIO(); img.save(sink, format='PNG')
        with self.assertRaises(ValueError): F.verify_generated(self.revision,self.spec,sink.getvalue())
        with self.assertRaises(ValueError): F.create(self.revision,self.spec,out)

    @unittest.skipUnless(importlib.util.find_spec('matplotlib'), 'matplotlib optional')
    def test_prisma_png_pdf_and_csv_formula_injection(self):
        spec = self.prisma()
        F.create(self.revision,spec,self.base/'prisma')
        self.assertTrue((self.base/'prisma/flow.pdf').stat().st_size > 500)
        self.revision['resultados'][0]['tema'] = '=DANGEROUS()'
        self.spec['ids']=['R1']
        F.create(self.revision,self.spec,self.base/'csv')
        self.assertIn("'=DANGEROUS()", (self.base/'csv/fig1.data.csv').read_text('utf-8-sig'))

    @unittest.skipUnless(importlib.util.find_spec('matplotlib'), 'matplotlib optional')
    def test_invalid_paths_do_not_create_output(self):
        self.spec['id']='../../private'
        with self.assertRaises(ValueError): F.create(self.revision,self.spec,self.base/'out')
        self.assertFalse((self.base/'out').exists())
        self.spec['id']='fig1'
        self.spec['referencia']='Figura 1'
        self.spec['leyenda']='Missing source IDs'
        with self.assertRaises(ValueError): F.create(self.revision,self.spec,self.base/'out')
        self.assertFalse((self.base/'out').exists())

    @unittest.skipUnless(importlib.util.find_spec('matplotlib'), 'matplotlib optional')
    def test_prisma_article_element_retains_screening_evidence(self):
        spec = self.prisma()
        spec.update({'ids':['R1','R2'], 'referencia':'Figura 2',
                     'leyenda':'Figura 2. Flujo de selección. Fuente: Registro de cribado'})
        output = self.base/'prisma-articulo'
        manifest = F.create(self.revision, spec, output)
        element = manifest['elemento_figura']
        self.assertEqual(element['fuente'], 'Registro de cribado')
        self.assertEqual(element['ids'], ['R1','R2'])
        self.assertEqual(element['scientific']['revision_sha256'], F.digest(self.revision))
        self.assertEqual(element['scientific']['spec'], spec)
        self.assertEqual(element['sha256'], hashlib.sha256((output/'flow.png').read_bytes()).hexdigest())
        invalid = deepcopy(self.revision)
        invalid['cribado'][-1]['estado']='excluido_texto_completo'
        with self.assertRaises(ValueError): F.prepare(invalid,spec)

    def test_cli_help_isolated(self):
        result = subprocess.run([sys.executable,'-I',str(SCRIPT),'--help'], capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)

if __name__ == '__main__': unittest.main()
