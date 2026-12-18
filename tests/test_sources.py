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
        self.assertEqual(len(self.files), 333)
        for name in ('scripts/articulo.py', 'references/articulo.md'):
            self.assertIn('lestark-scientific-report/' + name, self.files)
        manifest = json.loads((AGENT / 'agent.json').read_bytes())
        instructions = tomllib.loads(self.files['agent.toml'].decode())['developer_instructions']
        self.assertEqual(len(manifest['skills']), 15)
        self.assertEqual(len(manifest['profiles']), 8)
        for key in manifest['profiles']:
            self.assertIn(key, instructions)
            self.assertEqual(tomllib.loads(self.files[f'team/{key}.toml'].decode())['name'], key)
        for key in manifest['skills']:
            self.assertIn(key, instructions)
            self.assertIn(f'{key}/SKILL.md', self.files)
            if not key.startswith('lestark-'):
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
