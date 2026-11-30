import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARENT = os.path.dirname(ROOT)
for _p in (PARENT, ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from c1_structure.extract_mode import extraction_mode, uses_logic_engine
from c1_structure.store.catalog.rules import _extraction_spec
from c1_structure.store.errors import BadRequest


class ExtractModeTest(unittest.TestCase):
    def test_new_modes_are_explicit(self):
        for mode in ('simple', 'complex', 'intelligent'):
            with self.subTest(mode=mode):
                spec = {'extraction_mode': mode, 'fields': []}
                self.assertEqual(mode, extraction_mode(spec))
                self.assertEqual(mode != 'intelligent', uses_logic_engine(spec))

    def test_legacy_modes_keep_engine_boundaries(self):
        cases = [
            ({'spec_version': 3}, 'intelligent', False),
            ({'spec_version': 2, 'origin': 'simple'}, 'simple', True),
            ({'spec_version': 2}, 'complex', True),
            ({'spec_version': 1, 'fields': []}, 'simple', False),
            ({}, 'simple', False),
        ]
        for spec, mode, logic in cases:
            with self.subTest(spec=spec):
                self.assertEqual(mode, extraction_mode(spec))
                self.assertEqual(logic, uses_logic_engine(spec))

    def test_new_write_removes_legacy_markers(self):
        value = {'extraction_mode': 'simple', 'spec_version': 1,
                 'origin': 'simple', 'fields': []}
        saved = json.loads(_extraction_spec(value))
        self.assertEqual({'extraction_mode': 'simple', 'fields': []}, saved)

    def test_legacy_write_is_only_allowed_for_existing_rule(self):
        legacy = {'spec_version': 1, 'fields': []}
        with self.assertRaises(BadRequest):
            _extraction_spec(legacy)
        self.assertEqual(legacy, json.loads(_extraction_spec(legacy, allow_legacy=True)))

    def test_legacy_v2_v3_updates_are_canonicalized(self):
        cases = [
            ({'spec_version': 2, 'origin': 'simple', 'fields': []},
             {'extraction_mode': 'simple', 'fields': []}),
            ({'spec_version': 2, 'fields': []},
             {'extraction_mode': 'complex', 'fields': []}),
            ({'spec_version': 3, 'fields': []},
             {'extraction_mode': 'intelligent', 'fields': []}),
        ]
        for legacy, expected in cases:
            with self.subTest(legacy=legacy):
                self.assertEqual(expected, json.loads(
                    _extraction_spec(legacy, allow_legacy=True)))

    def test_invalid_mode_and_legacy_create_are_rejected(self):
        for value in ({'extraction_mode': 'smart'}, {'fields': []}):
            with self.subTest(value=value), self.assertRaises(BadRequest):
                _extraction_spec(value)


if __name__ == '__main__':
    unittest.main()
