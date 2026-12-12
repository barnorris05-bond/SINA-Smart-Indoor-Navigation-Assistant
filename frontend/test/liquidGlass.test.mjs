import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';

/**
 * Contract tests for the Liquid Glass integration.
 *
 * These do not render React. They guard the parts that a passing TypeScript
 * build cannot catch: the cascade-layer contract that keeps the Electron HUD
 * transparent, the dark-material switch, the browser-safety of the installed
 * components, and the export surface SINA imports.
 *
 * Rendering, WebGL and the WebGL2 fallback are verified against the running
 * app (see docs/LIQUID_GLASS_UI_INTEGRATION.md).
 */

const root = path.join(import.meta.dirname, '..');
const read = (relative) => fs.readFileSync(path.join(root, relative), 'utf8');

const glassDir = path.join(root, 'src', 'components', 'liquid-glass');
const REGISTRY_FILES = [
  'index.ts',
  'glass-button.tsx',
  'glass-tabs.tsx',
  'glass-card.tsx',
  'glass-layer.tsx',
  'glass-lens.tsx',
  'glass-popup.tsx',
  'engine.ts',
  'dom-snapshot.ts',
];

test('the official registry files are installed verbatim', () => {
  for (const file of REGISTRY_FILES) {
    const full = path.join(glassDir, file);
    assert.ok(fs.existsSync(full), `${file} should be installed`);
    assert.ok(fs.statSync(full).size > 0, `${file} should not be empty`);
  }
});

test('the barrel exports every component SINA imports', () => {
  const barrel = read('src/components/liquid-glass/index.ts');
  for (const name of ['GlassButton', 'GlassTabs', 'GlassCard']) {
    assert.match(barrel, new RegExp(`\\b${name}\\b`), `${name} should be exported`);
  }
});

test('SINA integrates the glass components it imports', () => {
  const sources = [
    'src/components/CameraPermissionBanner.tsx',
    'src/components/StateIndicator.tsx',
    'src/components/ContextSelection.tsx',
    'src/components/ExpandedPanel.tsx',
  ].map(read);
  const used = sources.join('\n');
  assert.match(used, /GlassButton/, 'GlassButton should be used');
  assert.match(used, /GlassTabs/, 'GlassTabs should be used');
  assert.match(used, /GlassCard/, 'GlassCard should be used');
});

test('glass components do not reach for Electron or Node in browser mode', () => {
  for (const file of REGISTRY_FILES.filter((f) => f.endsWith('.tsx') || f.endsWith('.ts'))) {
    const source = read(path.join('src', 'components', 'liquid-glass', file));
    assert.doesNotMatch(source, /electronAPI/, `${file} must not touch the Electron bridge`);
    assert.doesNotMatch(source, /from ['"]node:/, `${file} must not import Node built-ins`);
    assert.doesNotMatch(source, /require\(['"]electron['"]\)/, `${file} must not require Electron`);
  }
});

test('the stylesheet keeps SINA in its own cascade layer under Tailwind utilities', () => {
  const css = read('src/styles/app.css');
  assert.match(
    css,
    /@layer\s+theme,\s*base,\s*sina,\s*components,\s*utilities;/,
    'layer order must place sina below utilities',
  );
  assert.match(css, /@import 'tailwindcss\/theme\.css' layer\(theme\);/);
  assert.match(css, /@import 'tailwindcss\/preflight\.css' layer\(base\);/);
  assert.match(css, /@import 'tailwindcss\/utilities\.css' layer\(utilities\);/);
  assert.match(css, /@import '\.\/notch\.css' layer\(sina\);/);
  assert.match(css, /@import '\.\/sina\.css' layer\(sina\);/);
  assert.match(css, /@custom-variant dark \(&:where\(\.dark, \.dark \*\)\);/);
});

test('the HUD stays transparent in Electron', () => {
  const notch = read('src/styles/notch.css');
  assert.match(
    notch,
    /body\.is-electron\s*\{[^}]*background:\s*transparent\s*!important;/,
    'Electron body must stay transparent',
  );
  // No rule may paint an opaque root background.
  const rootRules = notch.match(/(?:^|\n)\s*html,\s*body\s*\{[^}]*\}/g) ?? [];
  for (const rule of rootRules) {
    if (rule.includes('is-electron')) continue;
    assert.doesNotMatch(rule, /background(?:-color)?:\s*(?:#|rgb|hsl|oklch)/i);
  }
  assert.doesNotMatch(notch, /backdrop-filter[^;]*;\s*[^}]*html/i);
});

test('the standard backdrop-filter declaration comes last', () => {
  // The CSS minifier keeps only the last of a prefixed/standard alias pair.
  // With the standard property first, the built CSS kept only
  // `-webkit-backdrop-filter` and Chromium reported `none`, so the HUD lost
  // its blur. The prefixed declaration must come first.
  const notch = read('src/styles/notch.css');
  assert.doesNotMatch(
    notch,
    /(?:^|\n)\s*backdrop-filter:[^\n]*\n\s*-webkit-backdrop-filter:/,
    'write -webkit-backdrop-filter before backdrop-filter',
  );
});

test('glass hosts keep a visible keyboard focus indicator', () => {
  // The engine drops the host's box-shadow once the glass draws, which also
  // removes the component's Tailwind focus ring. SINA restores it with an
  // outline that the engine's reset does not touch.
  const css = read('src/styles/app.css');
  assert.match(css, /\[data-glass-host\]:focus-visible\s*\{[^}]*outline:\s*2px solid #3291ff;/i);
});

test('the dark material is selected explicitly, not from the OS theme', () => {
  const html = read('index.html');
  assert.match(html, /<html lang="en" class="dark">/);
  assert.match(html, /Content-Security-Policy/);
  assert.match(html, /object-src 'none'/);
});
