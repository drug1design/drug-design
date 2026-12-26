// Render every SVG in <dir> to a PNG next to it (2x), with the bundled Merriweather font.
// Usage: node render.js <dir>
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

(async () => {
  const dir = path.resolve(process.argv[2]);
  const fontDir = path.join(__dirname, 'fonts');
  const face = [400, 700, 900].map(w =>
    `@font-face{font-family:Merriweather;font-weight:${w};src:url(file://${fontDir}/merriweather-latin-${w}-normal.woff2)}`).join('');
  const browser = await chromium.launch();
  const page = await browser.newPage({ deviceScaleFactor: 2 });
  for (const f of fs.readdirSync(dir).filter(f => f.endsWith('.svg'))) {
    const svg = fs.readFileSync(path.join(dir, f), 'utf8');
    const m = svg.match(/width="(\d+)" height="(\d+)"/);
    const [w, h] = [+m[1], +m[2]];
    await page.setViewportSize({ width: w, height: h });
    const html = `<html><head><style>${face}html,body{margin:0}</style></head><body>${svg}</body></html>`;
    const tmp = path.join(dir, '.render.html');
    fs.writeFileSync(tmp, html);
    await page.goto('file://' + tmp);
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({ path: path.join(dir, f.replace('.svg', '.png')), clip: { x: 0, y: 0, width: w, height: h } });
    fs.unlinkSync(tmp);
    console.log('rendered', f);
  }
  await browser.close();
})();
