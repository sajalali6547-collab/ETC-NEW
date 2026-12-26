#!/usr/bin/env node
// Fast CPU-Skia Canvas 2D renderer for Lemo-Opuscar paper-lantern films.
// Disables slow Mesa llvmpipe ANGLE GPU readbacks and streams canvas.toDataURL JPEGs directly to ffmpeg.
import fs from 'fs';
import path from 'path';
import { spawn, execFileSync } from 'child_process';
import { createRequire } from 'module';

const LEMO_ROOT = '/home/antigravity/lemo-opuscar';
const require = createRequire(import.meta.url);
const { chromium } = await import(`${LEMO_ROOT}/node_modules/playwright-core/index.mjs`);
const { serve, pageURL } = await import(`${LEMO_ROOT}/core/render/serve.mjs`);
const { EXE } = await import(`${LEMO_ROOT}/core/render/browser.mjs`);

const args = process.argv.slice(2);
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d; };
const filmDir = path.resolve(args[0] || '/home/antigravity/sajalali6547-collab/ETC-NEW/films/sparrow_story_hi');
const outFile = path.resolve(opt('--out', '/home/antigravity/sajalali6547-collab/ETC-NEW/runs/sparrow_story_hi/out/video.mp4'));
const FPS = Number(opt('--fps', 24));
const WK = Number(opt('--workers', 3));
const W = 1920, H = 1080;

const outDir = path.dirname(outFile);
fs.mkdirSync(outDir, { recursive: true });
const segDir = fs.mkdtempSync(path.join(outDir, '.fastsegs-'));

const LAUNCH_ARGS = [
  '--no-sandbox',
  '--disable-gpu',
  '--disable-gpu-compositing',
  '--disable-accelerated-2d-canvas',
  '--disable-gpu-rasterization',
];

const srv = await serve(LEMO_ROOT);
const url = pageURL(LEMO_ROOT, srv.port, filmDir);

const probeBrowser = await chromium.launch({ executablePath: EXE, args: LAUNCH_ARGS });
const probePage = await probeBrowser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
await probePage.goto(url);
await probePage.waitForFunction(() => window.READY === true, null, { timeout: 60000 });
const DUR = await probePage.evaluate(() => window.DUR);
await probeBrowser.close();

if (!(DUR > 0)) { console.error('Invalid window.DUR:', DUR); process.exit(1); }
const TOTAL = Math.round(DUR * FPS);
const per = Math.ceil(TOTAL / WK);
const t0 = Date.now();
console.log(`Rendering ${TOTAL} frames (${DUR.toFixed(2)}s @ ${FPS}fps) across ${WK} CPU-Skia workers...`);

await Promise.all([...Array(WK)].map(async (_, w) => {
  const a = w * per;
  const b = Math.min(TOTAL, a + per);
  if (a >= b) return;
  const browser = await chromium.launch({ executablePath: EXE, args: LAUNCH_ARGS });
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  await page.goto(url);
  await page.waitForFunction(() => window.READY === true, null, { timeout: 60000 });

  const ff = spawn('ffmpeg', [
    '-y', '-loglevel', 'error',
    '-f', 'image2pipe', '-framerate', String(FPS), '-c:v', 'mjpeg', '-i', '-',
    '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '16', '-pix_fmt', 'yuv420p',
    `seg_${w}.mp4`,
  ], { cwd: segDir, stdio: ['pipe', 'inherit', 'inherit'] });

  let closedCode = null;
  const closed = new Promise(res => ff.on('close', c => { closedCode = c; res(c); }));

  for (let f = a; f < b; f++) {
    const b64 = await page.evaluate(t => {
      window.render(t);
      const dataUrl = document.getElementById('c').toDataURL('image/jpeg', 0.92);
      return dataUrl.slice(dataUrl.indexOf(',') + 1);
    }, f / FPS);
    const buf = Buffer.from(b64, 'base64');
    if (!ff.stdin.write(buf)) {
      await Promise.race([new Promise(r => ff.stdin.once('drain', r)), closed]);
    }
    const done = f - a + 1;
    if (done % 240 === 0 || f === b - 1) {
      const elapsed = (Date.now() - t0) / 1000;
      console.log(`w${w} ${done}/${b - a}  (${elapsed.toFixed(0)}s)`);
    }
  }
  ff.stdin.end();
  await closed;
  await browser.close();
  if (closedCode !== 0) throw new Error(`ffmpeg failed on worker ${w}: exit ${closedCode}`);
}));

const listPath = path.join(segDir, 'segs.txt');
fs.writeFileSync(
  listPath,
  [...Array(WK)].filter((_, w) => w * per < TOTAL).map((_, w) => `file 'seg_${w}.mp4'`).join('\n')
);
execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', 'segs.txt', '-c', 'copy', 'merged.mp4'], {
  cwd: segDir,
  stdio: ['ignore', 'inherit', 'inherit'],
});
fs.renameSync(path.join(segDir, 'merged.mp4'), outFile);
fs.rmSync(segDir, { recursive: true, force: true });
srv.server.close();
console.log(`DONE ${outFile} — ${TOTAL} frames in ${((Date.now() - t0) / 1000).toFixed(1)}s`);
