import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import path from 'path';

/** Прокси dev-сервера: на хосте Django = localhost:8000; в Docker Node → хост: host.docker.internal:8000 */
const devProxyTarget =
  process.env.VITE_DEV_PROXY_TARGET ?? 'http://localhost:8000';

const devProxyPaths = [
  '/api',
  '/auth',
  '/healthz',
  '/readyz',
  '/worker-healthz',
  '/admin',
  '/favicon.svg',
  '/static',
] as const;

export default defineConfig(({ command }) => ({
  base: command === 'build' ? '/static/' : '/',
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, 'src'),
    },
  },
  build: {
    sourcemap: false,
    chunkSizeWarningLimit: 500,
    rollupOptions: {
      output: {
        manualChunks: {
          'vendor-react': ['react', 'react-dom', 'react-router-dom'],
          'vendor-charts': ['recharts'],
          'vendor-sentry': ['@sentry/react'],
          'vendor-misc': ['axios', 'react-hot-toast'],
        },
      },
    },
  },
  server: {
    host: '0.0.0.0',
    port: 5173,
    strictPort: true,
    allowedHosts: true,
    watch: {
      usePolling: true,
      interval: 1000,
    },
    proxy: Object.fromEntries(
      devProxyPaths.map((p) => [
        p,
        { target: devProxyTarget, changeOrigin: true },
      ]),
    ),
  },
}));
