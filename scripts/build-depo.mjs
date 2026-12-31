import { copyFileSync, mkdirSync, readFileSync, rmSync, statSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';

const root = fileURLToPath(new URL('../', import.meta.url));
const output = join(root, 'depo-dist');
const files = [
  ['depo-siparis.html', 'index.html'],
  ...['app-icon-180.png', 'app-icon-192.png', 'app-icon-512.png', 'app-icon.svg',
    'manifest.webmanifest', 'qrcode-generator.js', 'sw.js', 'zxing-LICENSE.txt',
    'zxing-browser.min.js', 'barcode-wasm-worker.js'].map(name => [name, name])
];

// The standalone warehouse project must never publish unrelated work-center files.
if (!readFileSync(join(root, 'depo-siparis.html'), 'utf8').includes('Depo Sipariş Girişi')) {
  throw new Error('Unexpected warehouse entry page');
}
for (const [source] of files) {
  if (!statSync(join(root, source)).isFile()) throw new Error('Missing asset: ' + source);
}
rmSync(output, { recursive: true, force: true });
mkdirSync(output, { recursive: true });
for (const [source, target] of files) copyFileSync(join(root, source), join(output, target));
console.log('Warehouse static build:', files.length, 'files in depo-dist');
