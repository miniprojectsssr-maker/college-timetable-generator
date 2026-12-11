import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import {defineConfig, loadEnv} from 'vite';

function normalizeBasePath(rawBase?: string): string {
  const trimmed = (rawBase || '/').trim();
  if (!trimmed || trimmed === '/') return '/';
  if (trimmed === './' || trimmed === '.') return './';
  const withLeading = trimmed.startsWith('/') ? trimmed : `/${trimmed}`;
  return withLeading.endsWith('/') ? withLeading : `${withLeading}/`;
}

function parseAllowedHosts(raw?: string): true | string[] {
  const trimmed = (raw || '').trim();
  if (!trimmed || trimmed === '*' || trimmed.toLowerCase() === 'all' || trimmed.toLowerCase() === 'true') {
    return true;
  }
  return trimmed
    .split(',')
    .map((host) => host.trim())
    .filter(Boolean);
}

export default defineConfig(({mode}) => {
  const env = loadEnv(mode, process.cwd(), '');
  const base = normalizeBasePath(env.VITE_BASE_PATH);
  const host = env.VITE_HOST || env.HOST || '0.0.0.0';
  const port = Number(env.VITE_PORT || env.PORT || 3000);
  const previewPort = Number(env.VITE_PREVIEW_PORT || env.PORT || 4173);
  const pythonPort = Number(env.PYTHON_API_PORT || 8001);
  const pythonHost = env.PYTHON_API_HOST || '127.0.0.1';
  const apiTarget = env.VITE_API_TARGET || `http://${pythonHost}:${pythonPort}`;
  const allowedHosts = parseAllowedHosts(env.VITE_ALLOWED_HOSTS);

  return {
    base,
    plugins: [react(), tailwindcss()],
    resolve: {
      alias: {
        '@': import.meta.dirname || process.cwd(),
      },
    },
    server: {
      host,
      port,
      strictPort: env.VITE_STRICT_PORT === 'true',
      allowedHosts,
      proxy: {
        '/api': {
          target: apiTarget,
          changeOrigin: true,
        },
      },
      // HMR is disabled in AI Studio via DISABLE_HMR env var.
      // Do not modify—file watching is disabled to prevent flickering during agent edits.
      hmr: process.env.DISABLE_HMR !== 'true',
      // Disable file watching when DISABLE_HMR is true to save CPU during agent edits.
      watch: process.env.DISABLE_HMR === 'true' ? null : {},
    },
    preview: {
      host,
      port: previewPort,
      strictPort: env.VITE_STRICT_PORT === 'true',
      allowedHosts,
      proxy: {
        '/api': {
          target: apiTarget,
          changeOrigin: true,
        },
      },
    },
    build: {
      outDir: 'dist',
      emptyOutDir: true,
      sourcemap: env.VITE_SOURCEMAP === 'true',
      rollupOptions: {
        output: {
          manualChunks(id: string) {
            if (/[\\/]node_modules[\\/](react|react-dom)[\\/]/.test(id)) {
              return 'react-vendor';
            }
            if (/[\\/]node_modules[\\/]motion[\\/]/.test(id)) {
              return 'motion-vendor';
            }
            if (/[\\/]node_modules[\\/]lucide-react[\\/]/.test(id)) {
              return 'lucide-vendor';
            }
            return undefined;
          },
        },
      },
    },
  };
});
