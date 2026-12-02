import assert from 'node:assert/strict';
import test from 'node:test';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const packagePath = fileURLToPath(new URL('../package.json', import.meta.url));
const packageJson = JSON.parse(await readFile(packagePath, 'utf8'));

test('new development packages cannot overwrite preserved 0.4.3 artifacts', () => {
  assert.equal(packageJson.version, '0.4.4-dev.0');
  assert.equal(packageJson.build.directories.output, 'release/development');
  assert.notEqual(packageJson.build.directories.output, 'release/0.4.3');
});

test('desktop resources do not bundle model weights', () => {
  const engineResource = packageJson.build.extraResources.find(
    (resource) => resource.to === 'engine',
  );
  assert.ok(engineResource);
  assert.ok(engineResource.filter.includes('models/README.md'));
  assert.ok(!engineResource.filter.some((pattern) => pattern === 'models/**/*' || pattern === 'models/*'));
  assert.ok(!engineResource.filter.includes('yolo11n.pt'));
});
