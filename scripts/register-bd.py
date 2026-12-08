#!/usr/bin/env python3
"""Register a new monthly BD vintage before appending a month classified with it.

Compares every annual tab of the previous and new private BD workbooks by numeric
CODE, re-validates the reviewed propulsion rules against the new BD, and refuses
when an analytical change touches a version already present in the loaded cubes
of that year without a reviewed rule (re-run scripts/revise-bd.py-style review
first). Writes the comparison receipt and adds the BD to the manifest/snapshot.
Loaded cubes are never rewritten here.

Usage: python scripts/register-bd.py --old /private/outubro.xlsb --new /private/novembro.xlsb \
  --updated-at 2026-12-04T13:46:19.184Z --receipt revisions/2026-12-bd-november.json
"""
from pathlib import Path
import argparse, collections, datetime as dt, gzip, importlib.util, json

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('revise_bd', ROOT / 'scripts/revise-bd.py')
revise = importlib.util.module_from_spec(spec); spec.loader.exec_module(revise)
ingest = revise.ingest


def loaded_versions(root, manifest, year):
    """Cube modelo labels of a year, keyed by the label after the maker/import prefix."""
    out = collections.defaultdict(collections.Counter)
    for meta in manifest['months']:
        if int(meta['month'][:4]) != year:
            continue
        cube = json.loads(gzip.decompress((root / 'data' / meta['cubePath']).read_bytes()))
        ix = {d: i for i, d in enumerate(cube['columns'])}
        for row in cube['rows']:
            model = cube['dictionaries']['modelo'][row[ix['modelo']]]
            fuel = cube['dictionaries']['bd_combustivel'][row[ix['bd_combustivel']]]
            out[model.split('/', 1)[-1]][(meta['month'], model, fuel)] += row[ix['count']]
    return out


def register(old, new, updated_at, receipt_path, root=ROOT):
    manifest = json.loads((root / 'data/manifest.json').read_text())
    snapshot = json.loads((root / 'data/snapshot.json').read_text())
    rules_path = root / 'data/classification/propulsion-overrides.json'
    rules = json.loads(rules_path.read_text())['rules']
    bd = manifest['bdClassification']
    old_hash, new_hash = ingest.sha256(old), ingest.sha256(new)
    if old_hash not in bd['sourceHashes']:
        raise ValueError('Previous BD is not a registered vintage')
    if new_hash in bd['sourceHashes']:
        raise ValueError('New BD is already registered')
    summary, changes, blocked = [], [], []
    for year in [int(y) for y in bd['annualSheets']]:
        a, b = revise.load_records(old, year), revise.load_records(new, year)
        common = a.keys() & b.keys()
        changed = sorted(c for c in common if a[c]['classification'] != b[c]['classification'])
        summary.append({'year': year, 'oldKeys': len(a), 'newKeys': len(b), 'addedKeys': len(b.keys() - a.keys()),
                        'removedKeys': len(a.keys() - b.keys()),
                        'changedRecords': sum(a[c]['fields'] != b[c]['fields'] for c in common),
                        'changedAnalyticalClassifications': len(changed)})
        loaded = loaded_versions(root, manifest, year) if changed else {}
        for code in changed:
            version = b[code]['version']
            hits = loaded.get(version, {})
            covered = [r['id'] for r in rules if r['bdCode'] == code and year in r['years']
                       and r['expectedBdFuel'] == b[code]['classification']['bd_combustivel']
                       and all(a[code]['classification'][d] == b[code]['classification'][d] for d in ingest.BD_FIELDS if d != 'bd_combustivel')]
            item = {'year': year, 'code': code, 'version': version, 'old': a[code]['classification'],
                    'new': b[code]['classification'], 'loadedRows': sum(hits.values()), 'reviewedRules': covered}
            item['status'] = ('not in loaded light-vehicle cubes' if not hits else
                              'loaded months keep the previous BD tuple; reviewed propulsion rule covers the new month' if covered else
                              'blocked: loaded rows need a reviewed bridge')
            changes.append(item)
            if hits and not covered:
                blocked.append(item)
        print(summary[-1], flush=True)
    for rule in rules:
        for year in rule['years']:
            annual = revise.load_records(new, year)
            revise.validate_propulsion_rule(rule, annual.get(rule['bdCode']), annual)
    if blocked:
        raise ValueError('Analytical BD changes touch loaded versions without review: ' +
                         json.dumps(blocked, ensure_ascii=False))
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    receipt = {'revision': Path(receipt_path).stem, 'reviewedAt': now, 'rulesSha256': ingest.sha256(rules_path),
               'oldSource': {'name': old.name, 'sha256': old_hash}, 'newSource': {'name': new.name, 'sha256': new_hash, 'updatedAt': updated_at},
               'annualComparison': summary, 'analyticalChanges': changes,
               'newKeysPendingExactOriginalSourceReimport': sum(s['addedKeys'] for s in summary),
               'method': 'Annual numeric CODE comparison. Loaded cubes unchanged; new keys are not guessed against aggregates. '
                         'Reviewed propulsion rules re-validated against the exact new annual tabs.'}
    bd['sourceFiles'].append({'name': new.name, 'sha256': new_hash, 'updatedAt': updated_at})
    bd['sourceHashes'] = sorted({*bd['sourceHashes'], new_hash})
    bd['revisionReceiptPath'] = receipt_path
    manifest['generatedAt'] = snapshot['generatedAt'] = now
    snapshot['marketManifest'] = manifest
    revise.save(root / 'data' / receipt_path, receipt)
    revise.save(root / 'data/manifest.json', manifest)
    revise.save(root / 'data/snapshot.json', snapshot)
    print(json.dumps({'registered': new.name, 'changes': len(changes), 'receipt': receipt_path}, ensure_ascii=False))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--old', type=Path, required=True)
    p.add_argument('--new', type=Path, required=True)
    p.add_argument('--updated-at', required=True)
    p.add_argument('--receipt', required=True, help='path under data/, e.g. revisions/2026-12-bd-november.json')
    a = p.parse_args()
    register(a.old, a.new, a.updated_at, a.receipt)
