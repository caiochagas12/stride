import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const source = readFileSync('dist/sw.js', 'utf8');
const handlers = new Map(), stored = new Map(), requested = [];
let offline = false, claimed = false;
const key = request => typeof request === 'string' ? request : new URL(request.url).pathname;
const cache = {
  async addAll(files) {
    for (const file of files) stored.set(file, new Response(file === '/' ? 'cached Stride shell' : file));
  },
  async put(request, response) { stored.set(key(request), response); },
  async match(request) { return stored.get(key(request))?.clone(); },
};
vm.runInNewContext(source, {
  URL, AbortController, setTimeout, clearTimeout,
  self: { location: { origin: 'https://stride.test' }, clients: { async claim() { claimed = true; } }, addEventListener(name, fn) { handlers.set(name, fn); } },
  caches: { async open() { return cache; }, async match(request) { return cache.match(request); }, async keys() { return []; }, async delete() {} },
  async fetch(request) { requested.push(request.url); if (offline) throw new TypeError('offline'); return new Response('fresh Stride shell'); },
});
let installed;
handlers.get('install')({ waitUntil(promise) { installed = promise; } });
await installed;
assert(stored.has('/') && stored.has('/fonts/Inter.ttf'));
assert([...stored.keys()].some(file => /ProgressDashboard.*\.js$/.test(file)));
let activation;
handlers.get('activate')({ waitUntil(promise) { activation = promise; } });
await activation;
assert(claimed);
async function request(path, method = 'GET', mode = 'navigate') {
  let result;
  handlers.get('fetch')({ request: { url: `https://stride.test${path}`, method, mode }, respondWith(promise) { result = promise; } });
  return result;
}
assert.equal(await (await request('/')).text(), 'fresh Stride shell');
offline = true;
assert.equal(await (await request('/?resume=1')).text(), 'fresh Stride shell');
const asset = [...stored.keys()].find(file => file.startsWith('/assets/'));
const count = requested.length;
assert.equal(await (await request(asset, 'GET', 'cors')).text(), asset);
assert.equal(requested.length, count);
assert.equal(await request('/api/state'), undefined);
assert.equal(await request('/api/state', 'POST'), undefined);
assert.equal(await request('/sw.js', 'GET', 'cors'), undefined);
console.log('Offline shell passed. Installation includes lazy chunks, navigation falls back, assets work offline, API and writes bypass cache.');
