"""Static JSON Schema reference audit; external references are never fetched."""
from __future__ import annotations
import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit

BAD_PERCENT = re.compile(r"%(?![0-9a-fA-F]{2})")
INSTANCE_VALUE_KEYWORDS = {'const', 'default', 'enum', 'examples'}

@dataclass
class ReferenceResult:
    index: int
    code: str
    target_type: str = ""

@dataclass
class Report:
    document_valid: bool
    references: list[ReferenceResult]
    issue: str = ""

def _unique_pairs(pairs):
    output = {}
    for key, value in pairs:
        if key in output:
            raise ValueError('duplicate key')
        output[key] = value
    return output

def _collect_refs(value, found):
    pending = [value]
    while pending:
        current = pending.pop()
        if isinstance(current, dict):
            if '$ref' in current:
                found.append(current['$ref'])
            for key in reversed(current):
                if key not in INSTANCE_VALUE_KEYWORDS:
                    pending.append(current[key])
        elif isinstance(current, list):
            pending.extend(reversed(current))

def _pointer_tokens(pointer: str) -> list[str]:
    if pointer == '':
        return []
    if not pointer.startswith('/'):
        raise ValueError('not a JSON Pointer')
    result = []
    for part in pointer[1:].split('/'):
        if re.search(r'~(?:[^01]|$)', part):
            raise ValueError('invalid escape')
        result.append(part.replace('~1', '/').replace('~0', '~'))
    return result

def _resolve(document, tokens):
    node = document
    for token in tokens:
        if isinstance(node, dict) and token in node:
            node = node[token]
        elif isinstance(node, list) and token.isascii() and token.isdigit() and (token == '0' or not token.startswith('0')):
            if not node:
                raise KeyError
            maximum = str(len(node) - 1)
            if len(token) > len(maximum) or (len(token) == len(maximum) and token > maximum):
                raise KeyError
            node = node[int(token)]
        else:
            raise KeyError
    if node is None: return 'null'
    if isinstance(node, bool): return 'boolean'
    if isinstance(node, dict): return 'object'
    if isinstance(node, list): return 'array'
    if isinstance(node, str): return 'string'
    if isinstance(node, (int, float)): return 'number'
    return 'unknown'

def audit_text(text: str) -> Report:
    try:
        document = json.loads(text, object_pairs_hook=_unique_pairs,
                              parse_constant=lambda _v: (_ for _ in ()).throw(ValueError('invalid constant')))
    except (json.JSONDecodeError, ValueError, RecursionError):
        return Report(False, [], 'invalid_json')
    found = []
    _collect_refs(document, found)
    results = []
    for index, raw in enumerate(found, 1):
        if not isinstance(raw, str):
            results.append(ReferenceResult(index, 'invalid_ref_type'))
            continue
        if any(ord(char) <= 0x20 or ord(char) == 0x7f for char in raw):
            results.append(ReferenceResult(index, 'invalid_reference'))
            continue
        try:
            parts = urlsplit(raw)
        except ValueError:
            results.append(ReferenceResult(index, 'invalid_reference'))
            continue
        if parts.scheme or parts.netloc or parts.path or parts.query or not raw.startswith('#'):
            results.append(ReferenceResult(index, 'external_not_checked'))
            continue
        if BAD_PERCENT.search(parts.fragment):
            results.append(ReferenceResult(index, 'invalid_fragment_encoding'))
            continue
        try:
            fragment = unquote(parts.fragment, errors='strict')
        except UnicodeDecodeError:
            results.append(ReferenceResult(index, 'invalid_local_pointer'))
            continue
        if fragment and not fragment.startswith('/'):
            results.append(ReferenceResult(index, 'named_anchor_not_checked'))
            continue
        try:
            tokens = _pointer_tokens(fragment)
        except ValueError:
            results.append(ReferenceResult(index, 'invalid_local_pointer'))
            continue
        try:
            target_type = _resolve(document, tokens)
        except KeyError:
            results.append(ReferenceResult(index, 'missing_local_target'))
            continue
        results.append(ReferenceResult(index, 'resolved', target_type))
    return Report(True, results)

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Check local JSON Schema $ref pointers; never fetch remote references.')
    parser.add_argument('file', type=Path)
    args = parser.parse_args(argv)
    try:
        text = args.file.read_text(encoding='utf-8-sig', errors='strict')
    except UnicodeError:
        print(json.dumps(asdict(Report(False, [], 'invalid_utf8'))))
        return 2
    except OSError as exc:
        print(f'error: cannot read input ({exc.__class__.__name__})', file=sys.stderr)
        return 2
    report = audit_text(text)
    print(json.dumps(asdict(report), ensure_ascii=False, indent=2))
    if not report.document_valid:
        return 2
    return 1 if any(item.code not in {'resolved', 'external_not_checked', 'named_anchor_not_checked'} for item in report.references) else 0

if __name__ == '__main__':
    raise SystemExit(main())
