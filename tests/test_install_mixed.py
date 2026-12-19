"""Exercise the installed V5 engine with unchanged V4 skills in the legacy root."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools.build import NAME, build
from tools.einstein import resolve

ROOT = Path(__file__).resolve().parents[1]


def digest(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, ensure_ascii=False).encode('utf-8')
    ).hexdigest()


class MixedLayoutInstallTests(unittest.TestCase):
    def test_installed_engine_resolves_legacy_prerequisites(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            home = base / 'home'
            home.mkdir()
            codex = home / '.codex'
            env = {**os.environ, 'HOME': str(home), 'USERPROFILE': str(home),
                   'CODEX_HOME': str(codex), 'PYTHONUTF8': '1'}
            # These prerequisites retain their V4 bytes. Seed them in the supported
            # legacy root before installing V5; the installer must not relocate them.
            legacy_skills = ('lestark-scientific-storytelling',
                             'lestark-review-article', 'lestark-journal-editor',
                             'lestark-scientific-report')
            for name, content in resolve().items():
                if name.split('/')[0] in legacy_skills:
                    target = codex / 'skills' / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(content)

            installer = base / NAME
            installer.write_bytes(build())

            def call(script, *args):
                p = subprocess.run([sys.executable, '-I', '-X', 'utf8', '-B', '-S', str(script),
                                    *(str(a) for a in args)],
                                   cwd=base, env=env, text=True, encoding='utf-8',
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                self.assertEqual(p.returncode, 0, p.stdout)
                return p.stdout

            call(installer, '--sin-internet')
            skills = home / '.agents' / 'skills'
            scripts = skills / 'lestark-manuscript-engine' / 'scripts'
            for skill in legacy_skills:
                self.assertTrue((codex / 'skills' / skill).is_dir())
                self.assertFalse((skills / skill).exists())
            for module in ('engine.py', 'planning.py', 'refinement.py',
                           'evaluation.py', 'export.py'):
                call(scripts / module, '--help')

            def write(name, data):
                path = base / name
                path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
                return path

            def load(path):
                return json.loads(path.read_text('utf-8'))

            revision = json.loads((ROOT / 'src/evidence/example.json').read_bytes())
            revision['pendientes'] = 0
            revision['tesis'] = 'No existe una medición equivalente de tiempo en ambos formatos.'
            revision_path = write('revision.json', revision)
            project = base / 'project'
            call(scripts / 'engine.py', 'init', project, revision_path)
            plan_path = base / 'plan.json'
            call(scripts / 'engine.py', 'begin', project, 'plan')
            call(scripts / 'planning.py', 'plan', project / 'revision.json', plan_path)
            call(scripts / 'engine.py', 'complete', project, 'plan', plan_path)
            plan = load(plan_path)
            writing = write('writing.json', {
                'revision_sha256': digest(revision), 'plan_sha256': digest(plan),
                'resumen': 'La comparación ficticia carece de medidas equivalentes.',
                'abstract': 'The fictional comparison lacks equivalent measurements.',
                'apartados': [{'section_id': s['section_id'], 'texto': s['proposed_argument'],
                               'ids': s['evidence_ids']} for s in plan['sections']],
            })
            draft = base / 'draft.json'
            call(scripts / 'engine.py', 'begin', project, 'draft')
            call(scripts / 'planning.py', 'draft', project / 'revision.json', plan_path,
                 writing, draft)
            call(scripts / 'engine.py', 'complete', project, 'draft', draft)
            manuscript = load(draft)
            domains = ('problema', 'metodo', 'resumen', 'sintesis', 'evidencia', 'consecuencia')
            reviews = {
                role: {'rol': role, 'evaluador': 'synthetic-' + role, 'modo': 'subagente',
                       'manuscrito_sha256': digest(manuscript),
                       'conclusion': 'Synthetic fixture: no actual peer review.',
                       'objeciones': [], 'puntuaciones': dict.fromkeys(domains, 2),
                       'ubicaciones': dict.fromkeys(domains, 'synthetic section')}
                for role in ('metodo', 'estilo')
            }
            reviews['decisiones'] = []
            review_path = write('reviews.json', reviews)
            call(scripts / 'engine.py', 'begin', project, 'review')
            call(scripts / 'engine.py', 'complete', project, 'review', review_path)
            history = base / 'refinement'
            call(scripts / 'refinement.py', 'init', history, revision_path, draft, review_path)
            refined = write('refined.json', json.loads(call(scripts / 'refinement.py', 'bundle', history)))
            call(scripts / 'engine.py', 'begin', project, 'refine')
            call(scripts / 'engine.py', 'complete', project, 'refine', refined)
            validation = base / 'validation.json'
            call(scripts / 'evaluation.py', 'validate', revision_path, draft, review_path,
                 project / 'approved_references.json', validation, '--baseline', draft)
            self.assertEqual(load(validation)['status'], 'pass')
            call(scripts / 'engine.py', 'begin', project, 'validate')
            call(scripts / 'engine.py', 'complete', project, 'validate', validation)
            output = base / 'output'
            call(scripts / 'export.py', revision_path, draft, validation, output, '--format', 'latex')
            call(scripts / 'engine.py', 'begin', project, 'export')
            call(scripts / 'engine.py', 'complete', project, 'export', output / 'export.json')
            state = json.loads(call(scripts / 'engine.py', 'verify', project))
            self.assertTrue(all(v['status'] == 'complete' for v in state['stages'].values()))


if __name__ == '__main__':
    unittest.main()
