import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import type { Plugin } from 'vite';

export function offlineShell(): Plugin {
  let publicDir = '';
  return {
    name: 'stride-offline-shell',
    apply: 'build',
    configResolved(config) { publicDir = config.publicDir; },
    generateBundle(_, bundle) {
      const publicFiles = ['stride-icon.svg', 'manifest.webmanifest', 'stride-192.png', 'stride-512.png',
        'apple-touch-icon.png', 'fonts/Inter.ttf', 'fonts/RobotoMono.ttf'];
      const assets = Object.keys(bundle).filter(file => file.startsWith('assets/') && !file.endsWith('.map')).sort();
      const hash = createHash('sha256').update(assets.join('\n'));
      for (const file of publicFiles) hash.update(readFileSync(resolve(publicDir, file)));
      const cache = `stride-shell-${hash.digest('hex').slice(0, 16)}`;
      const manifest = ['/', ...assets.map(file => `/${file}`), ...publicFiles.map(file => `/${file}`)];
      this.emitFile({ type: 'asset', fileName: 'sw.js', source: `
const CACHE = ${JSON.stringify(cache)};
const FILES = ${JSON.stringify(manifest)};
self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(FILES)));
});
self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    for (const name of await caches.keys()) {
      if (name.startsWith('stride-shell-') && name !== CACHE) await caches.delete(name);
    }
    await self.clients.claim();
  })());
});
self.addEventListener('fetch', event => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== 'GET' || url.origin !== self.location.origin || url.pathname.startsWith('/api/')) return;
  if (request.mode === 'navigate' && url.pathname === '/') {
    event.respondWith((async () => {
      const cache = await caches.open(CACHE);
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 5000);
      try {
        const response = await fetch(request, { signal: controller.signal, cache: 'no-store' });
        if (!response.ok) throw new Error('App unavailable');
        await cache.put('/', response.clone());
        return response;
      } catch (error) {
        const saved = await cache.match('/');
        if (saved) return saved;
        throw error;
      } finally { clearTimeout(timeout); }
    })());
  } else if (url.pathname.startsWith('/assets/') || FILES.includes(url.pathname)) {
    event.respondWith((async () => {
      const saved = await caches.match(request);
      if (saved) return saved;
      const response = await fetch(request);
      if (response.ok) {
        const cache = await caches.open(CACHE);
        await cache.put(request, response.clone());
      }
      return response;
    })());
  }
});
` });
    },
  };
}
