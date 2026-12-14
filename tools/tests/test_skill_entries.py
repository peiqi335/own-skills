"""Check discovery metadata and references as seen in a standalone install."""
from pathlib import Path
import re
import sys
import unittest

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools import distribute


class SkillEntries(unittest.TestCase):
    def test_installed_entries(self):
        root = distribute.ROOT
        matrix = (root / 'docs/client-checks.md').read_text(encoding='utf-8')
        for name in distribute.SKILLS:
            with self.subTest(skill=name):
                files = distribute.inputs(name)
                entry = files['SKILL.md'].decode()
                _, front, body = entry.split('---', 2)
                meta = yaml.safe_load(front)
                self.assertEqual(meta['name'], name)
                self.assertTrue(meta['description'].strip())
                manual = name in {'blastn', 'gdv', 'primer-blast'}
                self.assertIs(meta.get('disable-model-invocation', False), manual)
                config = yaml.safe_load(files.get('agents/openai.yaml', b'{}'))
                self.assertIs(config.get('policy', {}).get('allow_implicit_invocation', True),
                              not manual)
                if manual:
                    self.assertIn('$' + name, config['interface']['default_prompt'])
                for target in re.findall(r'\]\(([^)#\s]+)', body):
                    if '://' not in target:
                        self.assertIn(target.removeprefix('./'), files)
                rows = [line for line in matrix.splitlines() if line.startswith(f'| {name} |')]
                self.assertEqual(len(rows), 1)
                self.assertEqual(len(rows[0].strip('|').split('|')), 5)
