import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig, loadEnv } from 'vite';

export default defineConfig(({ command, mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  // Dev only (`npm run dev` with VITE_AUTH_MODE=cognito): proxy /api server-side to the deployed
  // CloudFront origin (CLOUD_DEV_ORIGIN=https://<domain>; not VITE_-prefixed, never bundled), so the
  // browser stays same-origin and API Gateway needs no CORS. Origin is rewritten to the deployed SPA
  // origin instead of loosening the cloud allowlist. Nothing here ships in `vite build`.
  const cloudOrigin = command === 'serve' && env.VITE_AUTH_MODE === 'cognito' ? env.CLOUD_DEV_ORIGIN : '';
  if (command === 'serve' && env.VITE_AUTH_MODE === 'cognito' && !/^https:\/\/[^/]+$/.test(cloudOrigin || '')) {
    throw new Error('Set CLOUD_DEV_ORIGIN=https://<domain> to use VITE_AUTH_MODE=cognito with the dev server.');
  }
  const api = cloudOrigin
    ? { target: cloudOrigin, changeOrigin: true, secure: true,
        configure: (proxy: { on: (event: 'proxyReq', handler: (request: { setHeader: (name: string, value: string) => void; getHeader: (name: string) => unknown }) => void) => void }) => {
          proxy.on('proxyReq', request => { if (request.getHeader('origin')) request.setHeader('origin', cloudOrigin); });
        } }
    : { target: process.env.API_PROXY_TARGET || 'http://127.0.0.1:8000', changeOrigin: true };
  return {
    plugins: [react(), tailwindcss()],
    server: { host: '127.0.0.1', port: 3000, proxy: { '/api': api } },
  };
});
