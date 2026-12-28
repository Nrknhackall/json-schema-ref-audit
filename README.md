# JSON Schema Ref Audit

Static checker for local JSON Schema `$ref` fragments in a JSON document. It resolves the empty/root fragment and RFC 6901 JSON Pointer fragments, reports missing targets and malformed pointers, and classifies URI references outside the current document as `external_not_checked`. It never fetches external resources or prints reference text/data values. Python 3.11+; standard library only.

## Usage

```powershell
python json_schema_ref_audit.py .\schema.json
python -m unittest discover -s tests -v
```

This is a reference-target checker, not full JSON Schema validation. Named anchors and external/relative resources are not resolved. Values under `default`, `examples`, `enum`, and `const` are treated as instance data, so `$ref`-shaped objects inside them are not followed as schema keywords. JSON duplicate object keys are rejected. The input is read only.

Raw spaces and ASCII control characters in a URI reference are rejected instead of being silently removed by the URL parser. Encode such data in a fragment with percent escapes.

Exit codes: `0` no invalid/missing local references (external references are reported but not fetched), `1` local findings, `2` invalid JSON or input error.

## License

MIT. See [LICENSE](LICENSE).
