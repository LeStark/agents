"""Audit the three self-contained Nature Skills subsets without a network."""
from hashlib import sha1
from pathlib import Path
import re
import unittest


BASE = Path(__file__).resolve().parents[1] / 'vendor'
UPSTREAM = '53cecc0d65c9a0113bd34e00e1e0567c8c38f60e'
SKILLS = ('nature-writing', 'nature-polishing', 'nature-reviewer')


class NatureSubsetTests(unittest.TestCase):
    def test_provenance_and_bytes(self):
        known = {}
        for slug in SKILLS:
            with self.subTest(slug=slug):
                folder = BASE / slug
                notice = (folder / 'NOTICE.md').read_text('utf8')
                self.assertIn(UPSTREAM, notice)
                self.assertIn('Modified by LeStark', notice)
                rows = re.findall(r'^\| `([^`]+)` \| `([^`]+)` \| `([a-f0-9]{40})` \|$',
                                  notice, re.MULTILINE)
                recorded = {local for local, _, _ in rows}
                self.assertIn('LICENSE-Apache-2.0.txt', recorded)
                self.assertIn('nature-shared/core/terminology-ledger.md', recorded)
                actual = {p.relative_to(folder).as_posix()
                          for p in folder.rglob('*') if p.is_file()}
                self.assertEqual(actual, recorded | {'SKILL.md', 'NOTICE.md'})
                for local, origin, digest in rows:
                    if local == 'LICENSE-Apache-2.0.txt':
                        self.assertEqual(origin, 'LICENSE')
                        self.assertEqual(digest, '261eeb9e9f8b2b4b0d119366dda99c6fd7d35c64')
                    else:
                        self.assertTrue(local.endswith('.md'))
                        prefix = 'skills/' if local.startswith('nature-shared/') else f'skills/{slug}/'
                        self.assertEqual(origin, prefix + local)
                    raw = (folder / local).read_bytes()
                    # SHA-1 is the upstream Git object name, not the installer integrity check.
                    header = f'blob {len(raw)}\0'.encode('ascii')
                    self.assertEqual(sha1(header + raw, usedforsecurity=False).hexdigest(),
                                     digest, local)
                    self.assertEqual(known.setdefault(origin, digest), digest)

    def test_links_are_local_and_all_guides_reachable(self):
        for slug in SKILLS:
            with self.subTest(slug=slug):
                folder = BASE / slug
                entry = folder / 'SKILL.md'
                self.assertEqual(list(folder.rglob('SKILL.md')), [entry])
                body = entry.read_text('utf8')
                self.assertIn(f'name: {slug}\n', body)
                refs = set(re.findall(r'\]\(([^)]+)\)', body))
                expected = {p.relative_to(folder).as_posix()
                            for p in folder.rglob('*.md') if p != entry}
                self.assertEqual(refs, expected)
                for rel in refs:
                    target = (folder / rel).resolve()
                    self.assertTrue(target.is_relative_to(folder.resolve()))
                    self.assertTrue(target.is_file())
                    if rel != 'NOTICE.md':
                        self.assertNotRegex(target.read_text('utf8'), r'\]\((?!#)[^)]+\)')
