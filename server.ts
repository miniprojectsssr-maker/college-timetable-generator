import 'dotenv/config';
import { spawn, type ChildProcess } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { GoogleGenAI } from '@google/genai';
import express from 'express';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const PYTHON_HOST = process.env.PYTHON_API_HOST || '127.0.0.1';
const PYTHON_PORT = Number(process.env.PYTHON_API_PORT || 8001);
const SERVER_HOST = process.env.HOST || '0.0.0.0';
const SERVER_PORT = Number(process.env.PORT || 3000);

function normalizeMountPath(raw?: string): string {
  const trimmed = (raw || '').trim();
  if (!trimmed || trimmed === '/' || trimmed === './' || trimmed === '.') return '';
  const withLeading = trimmed.startsWith('/') ? trimmed : `/${trimmed}`;
  return withLeading.endsWith('/') ? withLeading.slice(0, -1) : withLeading;
}

const BASE_MOUNT = normalizeMountPath(process.env.BASE_PATH || process.env.VITE_BASE_PATH);

function resolvePythonCandidates(): string[] {
  const isWin = process.platform === 'win32';
  const candidates: string[] = [];

  const pushIfExists = (filePath: string) => {
    if (filePath && fs.existsSync(filePath) && !candidates.includes(filePath)) {
      candidates.push(filePath);
    }
  };

  const explicit = (process.env.PYTHON_BIN || process.env.PYTHON_EXECUTABLE || '').trim();
  if (explicit) {
    candidates.push(explicit);
  }

  // Active Python virtual environments (venv / virtualenv / uv / conda)
  const envRoots = [process.env.VIRTUAL_ENV, process.env.CONDA_PREFIX].filter(
    (v): v is string => Boolean(v && v.trim())
  );
  for (const root of envRoots) {
    if (isWin) {
      pushIfExists(path.join(root, 'Scripts', 'python.exe'));
      pushIfExists(path.join(root, 'python.exe'));
    } else {
      pushIfExists(path.join(root, 'bin', 'python3'));
      pushIfExists(path.join(root, 'bin', 'python'));
    }
  }

  // Local project virtual environments (.venv, venv, env, .conda) even when shell activation wasn't sourced
  const searchDirs = Array.from(new Set([__dirname, process.cwd()]));
  const venvNames = ['.venv', 'venv', 'env', '.conda'];
  for (const dir of searchDirs) {
    for (const venvName of venvNames) {
      const venvRoot = path.join(dir, venvName);
      if (isWin) {
        pushIfExists(path.join(venvRoot, 'Scripts', 'python.exe'));
        pushIfExists(path.join(venvRoot, 'python.exe'));
      } else {
        pushIfExists(path.join(venvRoot, 'bin', 'python3'));
        pushIfExists(path.join(venvRoot, 'bin', 'python'));
      }
    }
  }

  // System Python fallbacks
  for (const sysCmd of isWin ? ['python', 'python3', 'py'] : ['python3', 'python']) {
    if (!candidates.includes(sysCmd)) {
      candidates.push(sysCmd);
    }
  }

  return candidates;
}

const ai = process.env.GEMINI_API_KEY
  ? new GoogleGenAI({
      apiKey: process.env.GEMINI_API_KEY,
      httpOptions: {
        headers: {
          'User-Agent': 'aistudio-build',
        },
      },
    })
  : null;

let pythonProc: ChildProcess | null = null;
let pythonReadyPromise: Promise<void> | null = null;

function checkPythonHealth(): Promise<boolean> {
  return new Promise((resolve) => {
    const req = http.get(`http://${PYTHON_HOST}:${PYTHON_PORT}/api/health`, (res) => {
      res.resume();
      resolve(res.statusCode === 200);
    });
    req.on('error', () => resolve(false));
    req.setTimeout(1000, () => {
      req.destroy();
      resolve(false);
    });
  });
}

async function ensurePythonBackend(): Promise<void> {
  if (await checkPythonHealth()) return;
  if (pythonReadyPromise) return pythonReadyPromise;

  pythonReadyPromise = new Promise<void>((resolve, reject) => {
    const scriptPath = path.join(__dirname, 'backend', 'main.py');
    const candidates = resolvePythonCandidates();
    let candidateIdx = 0;
    let settled = false;
    let timer: ReturnType<typeof setInterval> | null = null;

    const cleanupTimer = () => {
      if (timer) {
        clearInterval(timer);
        timer = null;
      }
    };

    const launchNext = () => {
      if (candidateIdx >= candidates.length) {
        cleanupTimer();
        pythonReadyPromise = null;
        if (!settled) {
          settled = true;
          reject(new Error('Could not find a working Python interpreter to start backend/main.py'));
        }
        return;
      }

      const pythonBin = candidates[candidateIdx++];
      console.log(`[server] Starting Python backend with: ${pythonBin}`);

      const child = spawn(
        pythonBin,
        [scriptPath, '--host', PYTHON_HOST, '--port', String(PYTHON_PORT)],
        {
          cwd: __dirname,
          stdio: 'inherit',
          env: {
            ...process.env,
            PYTHONUNBUFFERED: '1',
          },
        }
      );
      pythonProc = child;

      child.on('error', (err: NodeJS.ErrnoException) => {
        console.warn(`[server] Failed to launch Python (${pythonBin}): ${err.message}`);
        if (pythonProc === child) {
          pythonProc = null;
        }
        if (!settled) {
          launchNext();
        }
      });

      child.on('exit', (code) => {
        if (pythonProc === child) {
          pythonProc = null;
          pythonReadyPromise = null;
        }
        if (code !== 0 && code !== null) {
          console.error(`[server] Python backend (${pythonBin}) exited with code ${code}`);
        }
      });
    };

    launchNext();

    let attempts = 0;
    timer = setInterval(async () => {
      if (settled) return;
      attempts += 1;
      if (await checkPythonHealth()) {
        settled = true;
        cleanupTimer();
        resolve();
      } else if (attempts > 60) {
        settled = true;
        cleanupTimer();
        pythonReadyPromise = null;
        reject(new Error('Timed out waiting for Python backend on port ' + PYTHON_PORT));
      }
    }, 150);
  });

  return pythonReadyPromise;
}

function proxyToPython(req: express.Request, res: express.Response): void {
  let targetPath = req.originalUrl;
  if (BASE_MOUNT && targetPath.startsWith(`${BASE_MOUNT}/api`)) {
    targetPath = targetPath.slice(BASE_MOUNT.length);
  }

  const options: http.RequestOptions = {
    hostname: PYTHON_HOST,
    port: PYTHON_PORT,
    path: targetPath,
    method: req.method,
    headers: {
      ...req.headers,
      host: `${PYTHON_HOST}:${PYTHON_PORT}`,
    },
  };

  const proxyReq = http.request(options, (proxyRes) => {
    res.writeHead(proxyRes.statusCode || 500, proxyRes.headers);
    proxyRes.pipe(res, { end: true });
  });

  proxyReq.on('error', (err) => {
    console.error('[server] Proxy error:', err.message);
    if (!res.headersSent) {
      res.status(502).json({ error: 'Python backend unavailable: ' + err.message });
    }
  });

  req.pipe(proxyReq, { end: true });
}

function createApiRouter(): express.Router {
  const apiRouter = express.Router();

  apiRouter.get('/transcribe/status', (_req, res) => {
    res.json({ configured: Boolean(process.env.GEMINI_API_KEY) });
  });

  apiRouter.post('/transcribe', express.json({ limit: '15mb' }), async (req, res) => {
    const client =
      ai ||
      (process.env.GEMINI_API_KEY
        ? new GoogleGenAI({
            apiKey: process.env.GEMINI_API_KEY,
            httpOptions: {
              headers: {
                'User-Agent': 'aistudio-build',
              },
            },
          })
        : null);

    if (!client) {
      res.status(503).json({
        error: 'Server transcription API key is not configured in Settings > Secrets.',
        fallback_speech: true,
      });
      return;
    }

    const audioBase64 = typeof req.body?.audioBase64 === 'string' ? req.body.audioBase64.trim() : '';
    if (!audioBase64) {
      res.status(400).json({ error: 'No recorded audio was received.' });
      return;
    }

    const rawMime = typeof req.body?.mimeType === 'string' ? req.body.mimeType : 'audio/webm';
    const mimeType = rawMime.split(';')[0].trim() || 'audio/webm';
    const voiceMode = typeof req.body?.voiceMode === 'string' ? req.body.voiceMode : 'text';
    const hint =
      voiceMode === 'number'
        ? 'The user is dictating a number for a form field. Output only the spoken number or text cleanly.'
        : voiceMode === 'code'
        ? 'The user is dictating a short code or section identifier (like CS301, FAC101, or A). Output only the spoken identifier.'
        : 'Transcribe the user speech verbatim into clean plain text suitable for a college timetable form input. Return only the spoken words without quotes or extra commentary.';

    try {
      const response = await client.models.generateContent({
        model: 'gemini-3.5-transcribe',
        contents: {
          parts: [
            {
              inlineData: {
                mimeType,
                data: audioBase64,
              },
            },
            { text: hint },
          ],
        },
      });
      const text = (response.text ?? '').trim();
      res.json({ text });
    } catch (err) {
      console.error('[server] Transcription error:', err);
      const message = err instanceof Error ? err.message : 'Audio transcription failed.';
      res.status(502).json({ error: message });
    }
  });

  apiRouter.use(async (req, res) => {
    try {
      await ensurePythonBackend();
      proxyToPython(req, res);
    } catch (err) {
      res.status(503).json({ error: err instanceof Error ? err.message : 'Backend starting' });
    }
  });

  return apiRouter;
}

async function startServer(): Promise<void> {
  await ensurePythonBackend();

  const app = express();
  app.set('trust proxy', 1);

  const apiRouter = createApiRouter();
  app.use('/api', apiRouter);
  if (BASE_MOUNT) {
    app.use(`${BASE_MOUNT}/api`, apiRouter);
  }

  const distDir = path.join(__dirname, 'dist');
  const isProd = process.env.NODE_ENV === 'production' && fs.existsSync(distDir);

  if (!isProd) {
    const { createServer: createViteServer } = await import('vite');
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const mountAt = BASE_MOUNT || '/';
    app.use(mountAt, express.static(distDir, { index: 'index.html' }));
    if (BASE_MOUNT) {
      app.get(BASE_MOUNT, (_req, res) => {
        res.sendFile(path.join(distDir, 'index.html'));
      });
      app.get(`${BASE_MOUNT}/*`, (_req, res) => {
        res.sendFile(path.join(distDir, 'index.html'));
      });
    } else {
      app.get('*', (_req, res) => {
        res.sendFile(path.join(distDir, 'index.html'));
      });
    }
  }

  const server = app.listen(SERVER_PORT, SERVER_HOST, () => {
    console.log(
      `[server] College Automatic Timetable Generator running at http://${SERVER_HOST}:${SERVER_PORT}${BASE_MOUNT || '/'}`
    );
  });

  const shutdown = () => {
    server.close();
    if (pythonProc) {
      pythonProc.kill('SIGTERM');
    }
    process.exit(0);
  };
  process.on('SIGINT', shutdown);
  process.on('SIGTERM', shutdown);
}

startServer().catch((err) => {
  console.error('[server] Fatal startup error:', err);
  process.exit(1);
});
