// Build all_diagrams.pdf (cover, scenario, then the diagrams) from front_pages.html.
// Usage: node build_pdf.js   (run after render.js so the PNGs exist here)
const { chromium } = require('playwright');
const path = require('path');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage();
  await p.goto('file://' + path.join(__dirname, 'front_pages.html'));
  await p.evaluate(() => document.fonts.ready);
  await p.pdf({ path: path.join(__dirname, 'all_diagrams.pdf'), format: 'A4', landscape: true, printBackground: true });
  await b.close();
})();
