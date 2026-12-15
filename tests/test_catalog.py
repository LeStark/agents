import json
import unittest
from tools.catalog import ROOT, validate, catalog


class CatalogTests(unittest.TestCase):
    def test_example_and_invalid_values(self):
        schema = json.loads((ROOT / 'schemas/agent.schema.json').read_bytes())
        example = json.loads((ROOT / 'templates/agent.example.json').read_bytes())
        validate(example, schema)
        for changes in (dict(id='../x'), dict(runtime='other'), dict(version='v3'),
                        dict(profiles=['same', 'same']), dict(skills=['/abs']), dict(key='private')):
            with self.assertRaises(ValueError):
                validate({**example, **changes}, schema)

    def test_index_is_current(self):
        self.assertEqual((ROOT / 'catalog.json').read_bytes(), catalog().encode())
