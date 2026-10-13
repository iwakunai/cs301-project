import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig, type Plugin } from 'vite';
import { readFileSync, readdirSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';

const artwork = fileURLToPath(new URL('./.local-mascot', import.meta.url));
function demoArtwork(): Plugin {
  const allowed = /^(?:icon\.svg|money-[0-5]\.webp|vault\.webp|portfolio\.webp|celebration\.webp)$/;
  return {
    name: 'local-demo-artwork',
    configureServer(server) {
      server.middlewares.use('/demo-mascot', (request, response, next) => {
        const name = (request.url || '').replace(/^\//, '').split('?')[0];
        if (!allowed.test(name)) { next(); return; }
        const file = join(artwork, name);
        if (!existsSync(file)) { response.statusCode = 404; response.end(); return; }
        response.setHeader('Content-Type', name.endsWith('.svg') ? 'image/svg+xml' : 'image/webp');
        response.setHeader('Cache-Control', 'public, max-age=3600');
        response.setHeader('X-Content-Type-Options', 'nosniff');
        response.end(readFileSync(file));
      });
    },
    generateBundle() {
      if (!existsSync(artwork)) throw new Error('Demo artwork is missing. Run scripts/prepare-mascot.py with your authorized source folder.');
      for (const name of readdirSync(artwork).filter(name => allowed.test(name))) {
        this.emitFile({ type: 'asset', fileName: `demo-mascot/${name}`, source: readFileSync(join(artwork, name)) });
      }
    },
  };
}
export default defineConfig(({ mode }) => ({
  plugins: [react(), tailwindcss(), ...(mode === 'demo' ? [demoArtwork()] : [])],
  define: { __DEMO_MASCOT__: mode === 'demo' },
  server: {
    host: '127.0.0.1', port: 3000,
    proxy: { '/api': { target: process.env.API_PROXY_TARGET || 'http://127.0.0.1:8000', changeOrigin: true } },
  },
}));
