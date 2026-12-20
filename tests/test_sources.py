import ast
import io
import json
import tomllib
import unittest
import zipfile
from tools.einstein import AGENT, resolve


class EinsteinSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = resolve()

    def test_inventory(self):
        expected = json.loads((AGENT / 'sources.lock.json').read_bytes())['files']
        self.assertEqual(set(expected), set(self.files))
        self.assertEqual(len(self.files), len(expected))
        for name in ('scripts/articulo.py', 'references/articulo.md'):
            self.assertIn('lestark-scientific-report/' + name, self.files)
        manifest = json.loads((AGENT / 'agent.json').read_bytes())
        instructions = tomllib.loads(self.files['agent.toml'].decode())['developer_instructions']
        self.assertEqual(len(manifest['skills']), 22)
        self.assertEqual(manifest['version'], '5.1.1')
        self.assertEqual(len(manifest['profiles']), 11)
        for key in manifest['profiles']:
            self.assertIn(key, instructions)
            self.assertEqual(tomllib.loads(self.files[f'team/{key}.toml'].decode())['name'], key)
        for key in manifest['skills']:
            self.assertIn(key, instructions)
            self.assertIn(f'{key}/SKILL.md', self.files)
            if key.startswith('nature-'):
                self.assertIn(f'{key}/LICENSE-Apache-2.0.txt', self.files)
                self.assertIn(f'{key}/NOTICE.md', self.files)
            elif not key.startswith('lestark-'):
                self.assertIn(f'{key}/LICENSE-K-Dense.md', self.files)
        for key, content in self.files.items():
            if key.endswith('.py'):
                ast.parse(content, filename=key)

    def test_elsarticle_bundle(self):
        prefix = 'venue-templates/assets/'
        with zipfile.ZipFile(io.BytesIO(self.files[prefix + 'elsarticle.zip'])) as z:
            self.assertIsNone(z.testzip())
            self.assertIn('elsarticle/manifest.txt', z.namelist())
            matching = [k for k in self.files if k.startswith(prefix + 'journals/elsarticle-')]
            self.assertEqual(len(matching), 6)
            for key in matching:
                self.assertEqual(self.files[key], z.read('elsarticle/' + key.split('/')[-1]))
