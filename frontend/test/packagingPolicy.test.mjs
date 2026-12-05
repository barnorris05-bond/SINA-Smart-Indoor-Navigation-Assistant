import assert from 'node:assert/strict';
import test from 'node:test';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';

const packagePath = fileURLToPath(new URL('../package.json', import.meta.url));
const packageJson = JSON.parse(await readFile(packagePath, 'utf8'));

const CACHE_EXCLUSIONS = ['!**/__pycache__/**', '!**/*.pyc', '!**/*.pyo'];

test('new development packages cannot overwrite preserved 0.4.3 artifacts', () => {
  assert.equal(packageJson.version, '0.4.4-dev.1');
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

test('packaged engine and runtime exclude Python cache and bytecode debris', () => {
  for (const target of ['engine', 'python']) {
    const resource = packageJson.build.extraResources.find((entry) => entry.to === target);
    assert.ok(resource, `missing extraResources entry for ${target}`);
    for (const exclusion of CACHE_EXCLUSIONS) {
      assert.ok(
        resource.filter.includes(exclusion),
        `${target} must exclude ${exclusion}`,
      );
    }
  }
});

test('packaged engine still ships its runtime entrypoints', () => {
  const engineResource = packageJson.build.extraResources.find(
    (resource) => resource.to === 'engine',
  );
  for (const required of ['main.py', 'camera/**/*', 'ipc/**/*', 'app/**/*', 'requirements.txt']) {
    assert.ok(engineResource.filter.includes(required), `engine must include ${required}`);
  }
});
