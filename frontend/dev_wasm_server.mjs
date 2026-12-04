/**
 * Pure-JS/WASM Local Dev Server for AutoBench AI Frontend.
 * Uses esbuild-wasm + Tailwind CSS (PostCSS) with zero native .node/.exe addons,
 * enabling smooth local execution even under strict Windows Application Control policies.
 */
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import * as esbuild from 'esbuild-wasm';
import postcss from 'postcss';
import tailwindcss from 'tailwindcss';
import autoprefixer from 'autoprefixer';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PORT = Number(process.env.PORT || 5173);
const BACKEND_URL = new URL(process.env.BACKEND_URL || 'http://127.0.0.1:8001');
const OUT_DIR = path.join(__dirname, 'dist-local');

fs.mkdirSync(OUT_DIR, { recursive: true });

async function buildCss() {
  const cssIn = fs.readFileSync(path.join(__dirname, 'src', 'index.css'), 'utf-8');
  const result = await postcss([
    tailwindcss(path.join(__dirname, 'tailwind.config.js')),
    autoprefixer(),
  ]).process(cssIn, {
    from: path.join(__dirname, 'src', 'index.css'),
    to: path.join(OUT_DIR, 'app.css'),
  });
  fs.writeFileSync(path.join(OUT_DIR, 'app.css'), result.css, 'utf-8');
}

async function buildJs() {
  await esbuild.build({
    entryPoints: [path.join(__dirname, 'src', 'main.tsx')],
    bundle: true,
    format: 'esm',
    jsx: 'automatic',
    sourcemap: true,
    outfile: path.join(OUT_DIR, 'app.js'),
    define: {
      'process.env.NODE_ENV': '"development"',
    },
    loader: {
      '.css': 'empty',
    },
  });
}

function buildHtml() {
  const raw = fs.readFileSync(path.join(__dirname, 'index.html'), 'utf-8');
  const rewritten = raw
    .replace('</head>', '    <link rel="stylesheet" href="/app.css" />\n  </head>')
    .replace('<script type="module" src="/src/main.tsx"></script>', '<script type="module" src="/app.js"></script>');
  fs.writeFileSync(path.join(OUT_DIR, 'index.html'), rewritten, 'utf-8');
}

console.log('[AutoBench UI] Building TypeScript/React bundle (esbuild-wasm) and Tailwind CSS...');
await Promise.all([buildJs(), buildCss()]);
buildHtml();
console.log('[AutoBench UI] Build complete.');

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.map': 'application/json; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.json': 'application/json',
};

const PROXY_PREFIXES = ['/api/', '/health', '/docs', '/openapi.json', '/redoc'];

const server = http.createServer((req, res) => {
  const reqUrl = req.url || '/';

  if (PROXY_PREFIXES.some((p) => reqUrl.startsWith(p))) {
    const proxyReq = http.request(
      {
        hostname: BACKEND_URL.hostname,
        port: BACKEND_URL.port,
        path: reqUrl,
        method: req.method,
        headers: {
          ...req.headers,
          host: `${BACKEND_URL.hostname}:${BACKEND_URL.port}`,
        },
      },
      (proxyRes) => {
        res.writeHead(proxyRes.statusCode || 502, proxyRes.headers);
        proxyRes.pipe(res, { end: true });
      },
    );
    proxyReq.on('error', (err) => {
      res.writeHead(502, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: { code: 'PROXY_ERROR', message: err.message } }));
    });
    req.pipe(proxyReq, { end: true });
    return;
  }

  const cleanPath = reqUrl.split('?')[0];
  let filePath = path.join(OUT_DIR, cleanPath === '/' ? 'index.html' : cleanPath);
  if (!fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
    filePath = path.join(OUT_DIR, 'index.html');
  }
  const ext = path.extname(filePath);
  res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' });
  fs.createReadStream(filePath).pipe(res);
});

server.listen(PORT, '127.0.0.1', () => {
  console.log(`[AutoBench UI] Dashboard live at http://127.0.0.1:${PORT} -> proxying API to ${BACKEND_URL.origin}`);
});
