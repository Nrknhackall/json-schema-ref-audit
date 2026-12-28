import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from json_schema_ref_audit import audit_text

ROOT = Path(__file__).resolve().parents[1]

class SchemaRefTests(unittest.TestCase):
    def test_local_root_and_pointer_refs_resolve(self):
        doc = {'$defs': {'pet/type': {'type': 'string'}}, 'properties': {'pet': {'$ref': '#/$defs/pet~1type'}}}
        r = audit_text(json.dumps(doc))
        self.assertEqual([(x.code, x.target_type) for x in r.references], [('resolved', 'object')])

    def test_ref_shaped_instance_values_are_not_schema_references(self):
        doc = {
            '$defs': {'target': {'type': 'string'}},
            'properties': {
                'value': {
                    '$ref': '#/$defs/target',
                    'default': {'$ref': '#/missing-default'},
                    'examples': [{'$ref': '#/missing-example'}],
                    'enum': [{'$ref': '#/missing-enum'}],
                    'const': {'$ref': '#/missing-const'},
                },
            },
        }

        report = audit_text(json.dumps(doc))

        self.assertEqual([item.code for item in report.references], ['resolved'])

    def test_root_ref_and_array_pointer(self):
        doc = [{'$ref': '#'}, {'$ref': '#/0'}]
        self.assertEqual([x.code for x in audit_text(json.dumps(doc)).references], ['resolved', 'resolved'])

    def test_very_long_array_index_is_reported_as_missing(self):
        index = '9' * 5000
        text = '[{"$ref":"#/1/' + index + '"},[]]'
        report = audit_text(text)
        self.assertTrue(report.document_valid)
        self.assertEqual([item.code for item in report.references], ['missing_local_target'])

    def test_missing_pointer_target(self):
        r = audit_text('{"properties":{"x":{"$ref":"#/missing"}}}')
        self.assertEqual(r.references[0].code, 'missing_local_target')

    def test_invalid_tilde_and_fragment_encoding(self):
        doc = {'a': {'$ref': '#/bad~2'}, 'b': {'$ref': '#/%ZZ'}}
        self.assertEqual([x.code for x in audit_text(json.dumps(doc)).references], ['invalid_local_pointer', 'invalid_fragment_encoding'])

    def test_external_and_relative_refs_not_fetched(self):
        doc = {'a': {'$ref': 'https://example.invalid/schema.json'}, 'b': {'$ref': 'other.json#/x'}}
        self.assertEqual([x.code for x in audit_text(json.dumps(doc)).references], ['external_not_checked', 'external_not_checked'])

    def test_named_anchor_reported_as_unchecked(self):
        self.assertEqual(audit_text('{"$ref":"#thing"}').references[0].code, 'named_anchor_not_checked')

    def test_raw_uri_controls_are_rejected_but_percent_encoded_controls_resolve(self):
        raw = audit_text(json.dumps({'ab': 1, '$ref': '#/a\nb'}))
        self.assertEqual(raw.references[0].code, 'invalid_reference')

        encoded = audit_text(json.dumps({'a\nb': 1, '$ref': '#/a%0Ab'}))
        self.assertEqual(encoded.references[0].code, 'resolved')

    def test_non_string_ref_and_invalid_document(self):
        self.assertEqual(audit_text('{"$ref":3}').references[0].code, 'invalid_ref_type')
        self.assertFalse(audit_text('{bad').document_valid)

    def test_duplicate_json_keys_rejected(self):
        self.assertFalse(audit_text('{"$ref":"#","$ref":"#/x"}').document_valid)

    def test_deep_valid_json_does_not_escape_recursion_error(self):
        text = '[' * 997 + '{"$ref":"#"}' + ']' * 997
        try:
            json.loads(text)
        except RecursionError:
            self.skipTest('this Python JSON decoder rejects the nesting depth first')
        report = audit_text(text)
        self.assertTrue(report.document_valid)
        self.assertEqual([item.code for item in report.references], ['resolved'])

    def test_no_ref_or_document_values_in_report(self):
        doc = {'password': 'PRIVATE-VALUE', 'properties': {'x': {'$ref': '#/missing-secret-path'}}}
        out = json.dumps(audit_text(json.dumps(doc)).__dict__, default=lambda x: x.__dict__)
        self.assertNotIn('PRIVATE-VALUE', out)
        self.assertNotIn('missing-secret-path', out)

    def test_cli_exit_codes_and_no_network(self):
        with tempfile.TemporaryDirectory() as td:
            good = Path(td) / 'good.json'; bad = Path(td) / 'bad.json'
            good.write_text('{"$ref":"#"}', encoding='utf-8')
            bad.write_text('{"$ref":"#/missing"}', encoding='utf-8')
            g = subprocess.run([sys.executable, str(ROOT / 'json_schema_ref_audit.py'), str(good)], capture_output=True, text=True, errors='replace')
            b = subprocess.run([sys.executable, str(ROOT / 'json_schema_ref_audit.py'), str(bad)], capture_output=True, text=True, errors='replace')
            self.assertEqual((g.returncode, b.returncode), (0, 1))

if __name__ == '__main__':
    unittest.main()
