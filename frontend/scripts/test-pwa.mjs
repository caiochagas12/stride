import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const dist = join(dirname(fileURLToPath(import.meta.url)), '../dist');
const html = readFileSync(join(dist, 'index.html'), 'utf8');
const manifest = JSON.parse(readFileSync(join(dist, 'manifest.webmanifest'), 'utf8'));
const worker = readFileSync(join(dist, 'sw.js'), 'utf8');
assert.match(html, /rel="manifest" href="\/manifest\.webmanifest"/);
assert.match(html, /rel="apple-touch-icon" sizes="180x180" href="\/apple-touch-icon\.png"/);
assert.equal(manifest.name, 'Stride');
assert.equal(manifest.short_name, 'Stride');
assert.equal(manifest.display, 'standalone');
for (const field of ['id', 'start_url', 'scope']) assert.equal(manifest[field], '/');
assert.equal(manifest.theme_color, '#111111');
assert.equal(manifest.background_color, '#111111');
function png(file, size) {
  const data = readFileSync(join(dist, file));
  assert.equal(data.subarray(0, 8).toString('hex'), '89504e470d0a1a0a');
  assert.equal(data.subarray(12, 16).toString(), 'IHDR');
  assert.equal(data.readUInt32BE(16), size);
  assert.equal(data.readUInt32BE(20), size);
  assert.ok(worker.includes(`/${file}`), `${file} must be cached for offline use`);
}
for (const size of [192, 512]) {
  assert.ok(manifest.icons.some(icon => icon.src === `/stride-${size}.png`
    && icon.sizes === `${size}x${size}` && icon.type === 'image/png' && icon.purpose === 'any'));
  png(`stride-${size}.png`, size);
}
png('apple-touch-icon.png', 180);
assert.ok(worker.includes('/manifest.webmanifest'));
console.log('PWA artifacts passed. Manifest, install icons, Apple touch icon and offline cache agree.');
