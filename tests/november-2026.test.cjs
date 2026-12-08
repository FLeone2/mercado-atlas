// Source totals of the November 2026 import are fixed regression facts (auto + LCV equal Fenabrave).
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), zlib = require('node:zlib');
const root = path.join(__dirname, '..');
const read = file => JSON.parse(fs.readFileSync(path.join(root, file)));
const manifest = read('data/manifest.json'), snapshot = read('data/snapshot.json');
const meta = manifest.months.find(month => month.month === '2026-11');
assert(meta, 'November 2026 source must be present');
assert.equal(meta.sha256, '7b79da7a97543232a310c2500737eae3992251ddee6738cdf6ecf6fc502c79b3');
assert.equal(meta.rows, 262876);
assert.equal(meta.eligibleRows, 262876);
assert.equal(meta.invalidDateRows, 0);
assert.equal(meta.monthMismatchRows, 0);
assert.equal(meta.dateMin, '2026-11-01');
assert.equal(meta.dateMax, '2026-11-30');
assert.notEqual(path.basename(meta.cubePath), path.basename(meta.originCubePath), 'Base and origin slice directories must not collide');
const cube = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(root, 'data', meta.cubePath))));
const ix = Object.fromEntries(cube.columns.map((column, i) => [column, i]));
const sum = (dimension, value) => cube.rows.reduce((total, row) => total +
  (cube.dictionaries[dimension][row[ix[dimension]]] === value ? row[ix.count] : 0), 0);
assert.equal(cube.rows.reduce((total, row) => total + row[ix.count], 0), 262876);
assert.equal(sum('segmento', 'Auto'), 219616);
assert.equal(sum('segmento', 'Comercial Leve'), 43260);
assert.equal(sum('tipo_venda', 'VAREJO'), 130382);
assert.equal(sum('tipo_venda', 'VD'), 132494);
assert.equal(sum('marca', 'MITSUBISHI'), 1355);
assert.deepEqual(snapshot.marketManifest, manifest);
assert.equal(manifest.totals.rows, manifest.months.reduce((total, month) => total + month.rows, 0));
assert.equal(manifest.totals.eligible_rows, manifest.months.reduce((total, month) => total + month.eligibleRows, 0));
assert.equal(manifest.originExtension.sourceRows, manifest.totals.eligible_rows);
for (const dimension of cube.dimensions) {
  assert(!/cnpj|razao|chassi|placa/i.test(dimension), 'No direct identifiers in public cubes');
}
console.log('PASS November 2026: independent source totals, scope, channel, Mitsubishi, snapshot and cumulative coverage.');
