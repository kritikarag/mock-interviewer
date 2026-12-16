// Bundles the page into ../server/mockweb/static, which the Python server serves.
import { build } from 'esbuild';
import { cpSync, mkdirSync } from 'node:fs';

const out = new URL('../server/mockweb/static/', import.meta.url).pathname;
mkdirSync(out + 'assets', { recursive: true });
await build({
  entryPoints: ['src/main.js'], bundle: true, minify: true, format: 'esm', target: 'es2020',
  outfile: out + 'assets/app.js', sourcemap: false, logLevel: 'info',
});
cpSync('src/index.html', out + 'index.html');
cpSync('src/style.css', out + 'assets/style.css');
